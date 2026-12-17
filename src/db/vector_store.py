import json
import sqlite3
from contextlib import closing, contextmanager

from src.ingestion.embedder import Embedder, cosine, terms


class VectorStore:
    def __init__(self, cfg):
        self.cfg = cfg
        cfg.data_dir.mkdir(parents=True, exist_ok=True)
        self.embedder = Embedder(cfg)
        with self.connection() as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS docs(owner TEXT,id TEXT,name TEXT,model TEXT,chunks TEXT,PRIMARY KEY(owner,id))"
            )

    @contextmanager
    def connection(self):
        with closing(sqlite3.connect(self.cfg.data_dir / "index.sqlite")) as db, db:
            yield db

    def documents(self, owner):
        with self.connection() as db:
            return [
                dict(id=i, name=n)
                for i, n in db.execute(
                    "SELECT id,name FROM docs WHERE owner=? AND model=?",
                    (owner, self.embedder.version),
                )
            ]

    def delete(self, owner, doc):
        with self.connection() as db:
            return db.execute("DELETE FROM docs WHERE owner=? AND id=?", (owner, doc)).rowcount

    def search(self, owner, q, k=None):
        vector = self.embedder.encode([q])[0]
        tokens = terms(q)
        hits = []
        with self.connection() as db:
            for i, n, raw in db.execute(
                "SELECT id,name,chunks FROM docs WHERE owner=? AND model=?",
                (owner, self.embedder.version),
            ):
                for chunk in json.loads(raw):
                    score = cosine(vector, chunk.pop("vector"))
                    if not self.embedder.client:
                        if not tokens or not tokens.issubset(terms(chunk["text"])):
                            continue
                    if tokens and tokens == terms(n.rsplit(".", 1)[0]):
                        score = min(1.0, score + 0.15)
                    if score >= self.cfg.min_score:
                        hits.append(dict(id=i, name=n, score=round(score, 5), **chunk))
        return sorted(hits, key=lambda h: -h["score"])[: k or self.cfg.top_k]
