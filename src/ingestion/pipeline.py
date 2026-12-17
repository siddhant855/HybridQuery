import hashlib
import json
import re

from src.guardrails.injection_detector import unsafe
from src.guardrails.pii_detector import redact
from src.ingestion.chunker import TextChunker
from src.ingestion.file_parser import FileParser


def ingest(store, owner, name, data):
    if not re.fullmatch(r"[\w -][\w .-]{0,117}\.\w{3,4}", name) or len(data) > store.cfg.max_bytes:
        raise ValueError("Invalid upload")
    key = hashlib.sha256(data).hexdigest()
    existing = store.documents(owner)
    for doc in existing:
        if doc["id"] == key:
            return doc
    if len(existing) >= 100:
        raise ValueError("Document quota")
    sections = FileParser().parse(data, name)
    for sec in sections:
        sec.text = redact(" ".join(sec.text.split()))
        if unsafe(sec.text):
            raise ValueError("Unsafe document")
    if sum(len(x.text) for x in sections) > 500000:
        raise ValueError("Text limit")
    parts = TextChunker(store.cfg.chunk_size, store.cfg.chunk_overlap).chunk(sections)
    if not parts or len(parts) > 1500:
        raise ValueError("No usable text or too many chunks")
    vectors = store.embedder.encode([p.content for p in parts])
    chunks = [
        dict(text=p.content, vector=v, **p.metadata) for p, v in zip(parts, vectors, strict=True)
    ]
    with store.connection() as db:
        db.execute(
            "INSERT OR REPLACE INTO docs VALUES(?,?,?,?,?)",
            (owner, key, redact(name), store.embedder.version, json.dumps(chunks)),
        )
    return {"id": key, "name": redact(name)}
