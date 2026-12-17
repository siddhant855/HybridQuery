"""Groq transport with bounded retries and opt-in benchmark pacing."""

import math
import time
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass

import httpx
from pydantic import ValidationError


@dataclass
class Pacer:
    interval: float
    next_start: float = 0
    waited: float = 0
    attempts: int = 0
    throttles: int = 0

    def before_call(self):
        delay = self.next_start - time.monotonic()
        if delay > 0:
            start = time.monotonic()
            time.sleep(delay)
            self.waited += time.monotonic() - start
        self.next_start = time.monotonic() + self.interval
        self.attempts += 1


_pacer: ContextVar[Pacer | None] = ContextVar("evaluation_pacer", default=None)


@contextmanager
def pace_calls(interval: float):
    pacer = Pacer(interval)
    token = _pacer.set(pacer)
    try:
        yield pacer
    finally:
        _pacer.reset(token)


class ModelError(Exception):
    def __init__(self, code: str, usage: dict):
        super().__init__(code)
        self.code = code
        self.usage = usage


def diagnostic(exc: Exception) -> str:
    # No provider payloads, URLs, prompts, credentials or exception text.
    if isinstance(exc, ModelError):
        return exc.code
    if isinstance(exc, httpx.HTTPStatusError):
        return f"http_{exc.response.status_code}"
    if isinstance(exc, httpx.TimeoutException):
        return "timeout"
    if isinstance(exc, httpx.TransportError):
        return "transport_error"
    if isinstance(exc, ValidationError):
        return "schema_mismatch"
    return type(exc).__name__


def response_format(model: str, field: str) -> dict:
    if model not in {"openai/gpt-oss-120b", "openai/gpt-oss-20b"}:
        return {"type": "json_object"}
    value = {"sql": {"type": "string"}, "index": {"type": ["integer", "null"]}}[field]
    return {
        "type": "json_schema",
        "json_schema": {
            "name": "hq_" + field,
            "strict": True,
            "schema": {
                "type": "object",
                "properties": {field: value},
                "required": [field],
                "additionalProperties": False,
            },
        },
    }


def parse_response(body: dict) -> tuple[str, dict[str, int]]:
    usage = body.get("usage") or {}
    tokens = {
        key: value
        for key, value in usage.items()
        if key in {"prompt_tokens", "completion_tokens"} and type(value) is int and value >= 0
    }
    choices = body.get("choices")
    if not choices:
        raise ModelError("missing_choice", tokens)
    choice = choices[0]
    if choice.get("finish_reason") == "length":
        raise ModelError("completion_truncated", tokens)
    message = choice.get("message") or {}
    if message.get("refusal"):
        raise ModelError("model_refusal", tokens)
    content = message.get("content")
    if not isinstance(content, str) or not content.strip():
        raise ModelError("empty_content", tokens)
    return content, tokens


def complete(cfg, prompt: str, q: str, field: str = "sql") -> tuple[str, dict[str, int]]:
    fmt = response_format(cfg.sql_model, field)
    payload = {
        "model": cfg.sql_model,
        "temperature": 0,
        "max_completion_tokens": 1024,
        "response_format": fmt,
        "messages": [{"role": "system", "content": prompt}, {"role": "user", "content": q}],
    }
    if fmt["type"] == "json_schema":
        payload["reasoning_effort"] = "low"
    pacer = _pacer.get()
    for attempt in range(2):
        if pacer:
            pacer.before_call()
        try:
            res = httpx.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": "Bearer " + cfg.groq_api_key.get_secret_value()},
                json=payload,
                timeout=cfg.timeout,
            )
        except httpx.ConnectError:
            if attempt:
                raise
            time.sleep(0.5)
            continue
        if res.status_code == 429 and pacer:
            pacer.throttles += 1
        if res.status_code in (429, 502, 503, 504) and not attempt:
            default = "7" if res.status_code == 429 else "1"
            try:
                delay = float(res.headers.get("retry-after", default))
            except ValueError:
                delay = float(default)
            if math.isfinite(delay) and 0 <= delay <= (65 if pacer else min(cfg.timeout, 8)):
                time.sleep(max(0.5, delay))
                continue
        res.raise_for_status()
        return parse_response(res.json())
    raise RuntimeError("Model unavailable")
