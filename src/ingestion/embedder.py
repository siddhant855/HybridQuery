import math
import re
from collections import Counter

import httpx

STOP = set(
    [
        "a",
        "an",
        "is",
        "the",
        "how",
        "what",
        "are",
        "of",
        "for",
        "does",
        "our",
        "in",
        "on",
        "tell",
        "me",
        "was",
        "do",
        "to",
        "about",
        "and",
        "give",
        "show",
        "summarize",
        "policy",
        "document",
        "explain",
        "with",
        "from",
        "can",
        "i",
        "according",
        "by",
        "please",
        "total",
        "revenue",
        "sales",
        "units",
        "count",
        "average",
        "when",
        "who",
        "which",
        "why",
        "often",
        "describe",
        "where",
        "long",
        "used",
    ]
)


def terms(s: str) -> set[str]:
    return {w.removesuffix("s") for w in re.findall("[a-z0-9]+", s.lower()) if w not in STOP}


class Embedder:
    def __init__(self, cfg):
        self.cfg = cfg
        self.version = cfg.embedding_model if cfg.embedding_url else "lexical-2"
        self.client = httpx.Client(timeout=180) if cfg.embedding_url else None

    def encode(self, texts: list[str]) -> list[dict]:
        if self.client:
            vectors = []
            for start in range(0, len(texts), 32):
                data = (
                    self.client.post(
                        self.cfg.embedding_url.rstrip("/") + "/api/embed",
                        json={"model": self.version, "input": texts[start : start + 32]},
                    )
                    .raise_for_status()
                    .json()
                )
                vectors.extend(
                    [{str(i): float(x) for i, x in enumerate(row)} for row in data["embeddings"]]
                )
            if len(vectors) != len(texts):
                raise ValueError("Embedding mismatch")
            return vectors
        return [dict(Counter(terms(t))) for t in texts]

    def close(self):
        if self.client:
            self.client.close()


def cosine(a, b):
    def norm(v):
        return math.sqrt(sum(x * x for x in v.values()))

    if not a or not b:
        return 0.0
    return sum(v * b.get(k, 0) for k, v in a.items()) / (norm(a) * norm(b) or 1)
