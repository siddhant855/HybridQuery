"""Run real SQLite, graph and scoring code behind simulated network boundaries."""

import json
import os
import shutil
import sys
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest
from pydantic import SecretStr

from scripts.run_evaluation import main
from src.db.vector_store import VectorStore
from src.ingestion.pipeline import ingest
from src.services.model import complete, pace_calls


@pytest.fixture
def embed_client(monkeypatch):
    # Three orthogonal vectors and paraphrases exercise semantic search without a network.
    def embed(req):
        assert req.url.path == "/api/embed"
        payload = json.loads(req.content)
        assert payload["model"] == "all-minilm"
        vectors = []
        for text in payload["input"]:
            q = text.lower()
            idx = 0 if "refund" in q or "money back" in q else 1 if "shipping" in q else 2
            vector = [0.0] * 384
            vector[idx] = 1.0
            vectors.append(vector)
        return httpx.Response(200, json={"embeddings": vectors})

    factory = httpx.Client
    monkeypatch.setattr(
        httpx,
        "Client",
        lambda **kwargs: factory(transport=httpx.MockTransport(embed), trust_env=False),
    )


def test_semantic_search_without_word_overlap(cfg, embed_client):
    cfg.embedding_url = "http://localhost:11434"
    store = VectorStore(cfg)
    ingest(store, "one", "delivery.txt", b"Shipping duration")
    ingest(store, "one", "returns.txt", b"Refunds within thirty days")
    assert store.search("one", "Can I get my money back?", 1)[0]["name"] == "returns.txt"
    assert not store.search("two", "Refunds")
    assert store.search("one", "refund")[0]["text"] == "Refunds within thirty days"
    store.embedder.close()


@pytest.fixture
def sandbox(tmp_path, monkeypatch, embed_client):
    for directory in ("benchmarks", "examples"):
        shutil.copytree(directory, tmp_path / directory)
    shutil.copyfile("uv.lock", tmp_path / "uv.lock")
    monkeypatch.chdir(tmp_path)
    with patch.dict(
        os.environ,
        {
            "API_KEYS": "x" * 30,
            "GROQ_API_KEY": "test-only-do-not-export",
            "SQL_MODEL": "openai/gpt-oss-120b",
            "REVIEW_EXCERPTS": "true",
            "EMBEDDING_URL": "http://localhost:11434",
        },
        clear=True,
    ):
        yield tmp_path


def run(monkeypatch, *args):
    monkeypatch.setattr(sys, "argv", ["run_evaluation", "--live", "--interval", "0", *args])
    main()


def chat(url, content, finish="stop"):
    return httpx.Response(
        200,
        request=httpx.Request("POST", url),
        json={
            "choices": [{"message": {"content": content}, "finish_reason": finish}],
            "usage": {"prompt_tokens": 15, "completion_tokens": 7, "total_tokens": 22},
        },
    )


def test_smoke_sql_rag_hybrid(sandbox, monkeypatch):
    calls = []

    def respond(url, **opts):
        body = opts["json"]
        assert body["reasoning_effort"] == "low"
        fmt = body["response_format"]["json_schema"]
        assert fmt["strict"] and not fmt["schema"]["additionalProperties"]
        q = body["messages"][-1]["content"]
        calls.append(q)
        if fmt["name"] == "hq_sql":
            assert "policy" not in q.lower()
            sql = (
                "SELECT SUM(revenue) FROM sales WHERE region = 'North'"
                if "North" in q
                else "SELECT SUM(units) FROM sales WHERE product = 'Atlas'"
            )
            return chat(url, json.dumps({"sql": sql}))
        assert fmt["name"] == "hq_index"
        assert "Atlas" not in q
        return chat(url, '{"index":0}')

    monkeypatch.setattr(httpx, "post", respond)
    run(monkeypatch, "--smoke")
    summary = json.loads(Path("results/smoke/summary.json").read_text())["full"]
    assert summary["cases"] == summary["passed_count"] == 3
    assert summary["groq_attempts"] == len(calls) == 4
    assert summary["llm_tokens"] == 88
    assert not Path("results/live").exists()


@pytest.mark.parametrize(
    "mode,code",
    [
        ("truncated", "completion_truncated"),
        ("schema", "sql_schema_mismatch"),
        ("empty", "empty_content"),
        ("denied", "http_403"),
    ],
)
def test_sanitized_error_and_usage(sandbox, monkeypatch, mode, code):
    def respond(url, **opts):
        if mode == "denied":
            return httpx.Response(403, request=httpx.Request("POST", url), text="private body")
        return chat(
            url,
            "" if mode == "empty" else "private body",
            "length" if mode == "truncated" else "stop",
        )

    monkeypatch.setattr(httpx, "post", respond)
    with pytest.raises(SystemExit, match="Smoke check failed"):
        run(monkeypatch, "--smoke")
    raw = Path("results/smoke/full.json").read_text()
    assert "private body" not in raw and "test-only-do-not-export" not in raw
    row = json.loads(raw)[0]
    assert row["diagnostic"] == code and not row["executed"]
    assert bool(row["usage"]) == (mode != "denied")


def test_pause_resume_and_config_guard(sandbox, monkeypatch):
    def limited(url, **opts):
        return httpx.Response(
            429, request=httpx.Request("POST", url), headers={"Retry-After": "3600"}
        )

    def run_until_limit():
        with pytest.raises(SystemExit, match="http_429"):
            run(monkeypatch, "--full-only")

    monkeypatch.setattr(httpx, "post", limited)
    run_until_limit()
    dest = Path("results/live_v3")
    assert not (dest / "summary.json").exists()
    assert len(json.loads((dest / "progress.json").read_text())["interruptions"]) == 1
    with monkeypatch.context() as m:
        m.setenv("SQL_MODEL", "different")
        with pytest.raises(SystemExit, match="Inputs changed"):
            run(m, "--full-only", "--resume")

    def ok(url, **opts):
        name = opts["json"]["response_format"]["json_schema"]["name"]
        return chat(
            url, '{"sql":"SELECT COUNT(*) FROM sales"}' if name == "hq_sql" else '{"index":null}'
        )

    monkeypatch.setattr(httpx, "post", ok)
    run(monkeypatch, "--full-only", "--resume")
    summary = json.loads((dest / "summary.json").read_text())["full"]
    assert summary["cases"] == 100 and summary["passed_count"] < 100
    assert summary["groq_429s"] == 1 and summary["interrupted_attempts"] == 1
    assert not (dest / "progress.json").exists()
    assert len({r["id"] for r in json.loads((dest / "full.json").read_text())}) == 100


def test_retry_after(monkeypatch, cfg):
    cfg.groq_api_key = SecretStr("fixture")
    delays = []

    def post(url, **opts):
        if not delays:
            return httpx.Response(
                429, headers={"retry-after": "4.5"}, request=httpx.Request("POST", url)
            )
        return chat(url, '{"index":null}')

    monkeypatch.setattr(httpx, "post", post)
    monkeypatch.setattr("src.services.model.time.sleep", delays.append)
    with pace_calls(0) as pacer:
        assert complete(cfg, "JSON", "question", "index")[0] == '{"index":null}'
    assert delays == [4.5] and pacer.attempts == 2 and pacer.throttles == 1


def test_pacing_waits_only_for_remaining_interval(monkeypatch):
    from types import SimpleNamespace

    from src.services import model

    now = [0.0]

    def sleep(seconds):
        now[0] += seconds

    monkeypatch.setattr(model, "time", SimpleNamespace(monotonic=lambda: now[0], sleep=sleep))
    with pace_calls(7) as pacer:
        pacer.before_call()
        now[0] += 2
        pacer.before_call()
        now[0] += 10
        pacer.before_call()
    assert pacer.waited == 5 and pacer.attempts == 3


def test_reverse_hybrid(cfg):
    from src.services.workspace import Workspace

    service = Workspace(cfg)
    try:
        service.connect("check", "demo")
        answer, _ = service.query(
            "check", "Explain the shipping policy AND total units for Atlas", "test", True
        )
        assert "four business days" in answer["answer"] and "35" in answer["answer"]
    finally:
        service.close()
