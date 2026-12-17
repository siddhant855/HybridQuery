import hashlib
import hmac
import json
import logging
import os
import secrets
import threading
import time
import uuid
from collections import defaultdict, deque
from datetime import UTC, datetime
from pathlib import Path

import httpx

from scripts.seed_db import seed
from src.agents.graph import build_graph, run_query
from src.db.connection_manager import ConnectionManager
from src.db.vector_store import VectorStore
from src.guardrails.pii_detector import redact
from src.ingestion.pipeline import ingest


def policies():
    return json.loads(Path("examples/policies.json").read_text(encoding="utf-8"))


def demo_key(cfg):
    path = cfg.data_dir / "demo.key"
    cfg.data_dir.mkdir(parents=True, exist_ok=True)
    try:
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
            f.write(secrets.token_urlsafe(32))
    except FileExistsError:
        pass
    key = path.read_text().strip()
    if len(key) < 24:
        raise ValueError("Invalid local token")
    return key


def telemetry(cfg, record):
    if not (
        cfg.langfuse_host.startswith("https://")
        and cfg.langfuse_secret_key
        and cfg.langfuse_public_key
    ):
        return
    now = datetime.now(UTC).isoformat()
    try:
        httpx.post(
            cfg.langfuse_host.rstrip("/") + "/api/public/ingestion",
            auth=(
                cfg.langfuse_public_key.get_secret_value(),
                cfg.langfuse_secret_key.get_secret_value(),
            ),
            json={
                "batch": [
                    {
                        "id": uuid.uuid4().hex,
                        "timestamp": now,
                        "type": "trace-create",
                        "body": {
                            "id": record["id"],
                            "name": "hybridquery",
                            "timestamp": now,
                            "metadata": record,
                        },
                    }
                ]
            },
            timeout=3,
        ).raise_for_status()
    except httpx.HTTPError:
        logging.warning("Telemetry unavailable")


class Workspace:
    def __init__(self, cfg):
        self.cfg = cfg
        self.keys = cfg.keys or [demo_key(cfg)]
        if not cfg.keys and (
            cfg.database_url.get_secret_value() or cfg.groq_api_key.get_secret_value()
        ):
            raise ValueError("Set explicit API_KEYS when using external data or inference")
        self.store = VectorStore(cfg)
        self.sources = {}
        self.selection = {}
        self.lock = threading.RLock()
        self.usage: dict[str, deque] = defaultdict(lambda: deque(maxlen=500))
        self.calls: dict[str, deque] = defaultdict(deque)
        if cfg.demo:
            seed(cfg)
            self.sources["demo"] = ConnectionManager(cfg)
        self.graphs = {name: build_graph(self.store, db) for name, db in self.sources.items()}
        self.graphs["none"] = build_graph(self.store, None)

    def identify(self, key, session):
        for i, token in enumerate(self.keys):
            if hmac.compare_digest(token.encode(), key.encode()):
                return hashlib.sha256((token + ":" + session).encode()).hexdigest(), i == 0
        return None

    def allowed(self, key):
        with self.lock:
            now = time.monotonic()
            queue = self.calls[key]
            while queue and now - queue[0] > 60:
                queue.popleft()
            if len(queue) >= self.cfg.rate:
                return False
            queue.append(now)
            return True

    def connect(self, owner, name):
        with self.lock:
            if name == "configured" and name not in self.sources:
                db = ConnectionManager(self.cfg, True)
                self.sources[name] = db
                self.graphs[name] = build_graph(self.store, db)
            if name not in self.sources:
                raise ValueError("Unavailable")
            if name == "demo":
                for topic, body in policies().items():
                    ingest(self.store, owner, topic + ".txt", body.encode())
            self.selection[owner] = name
            return {"source": name, "tables": list(self.sources[name].schema)}

    def query(self, owner, q, rid, admin):
        graph = self.graphs[self.selection.get(owner, "none")]
        result = run_query(graph, q, owner, rid)
        if not admin or result.get("error"):
            result.pop("generated_sql", None)
        elif result.get("generated_sql"):
            result["generated_sql"] = redact(result["generated_sql"])
        record = dict(
            id=rid,
            route=result["route"],
            latency_ms=result["execution_time_ms"],
            error=result.get("error"),
            cost=result["estimated_cost"],
            tokens=result["token_usage"],
            scores=[h["score"] for h in result.get("hits", [])],
            nodes=result["trace"],
        )
        with self.lock:
            self.usage[owner].append(record)
        logging.getLogger("uvicorn.error").info(json.dumps(record))
        return result, record

    def close(self):
        for db in self.sources.values():
            db.close()
        self.store.embedder.close()
