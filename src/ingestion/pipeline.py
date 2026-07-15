from __future__ import annotations
import logging
from dataclasses import dataclass
from typing import Any, Optional
from src.ingestion.chunker import DocumentChunk, TextChunker
from src.ingestion.embedder import Embedder
from src.ingestion.file_parser import FileParser
logger = logging.getLogger(__name__)

@dataclass
class IngestionResult:
    filename: str
    success: bool
    chunks_created: int
    error: str | None = None

class IngestionPipeline:

    def __init__(self, embedder: Embedder, vector_store: Any, session: Any) -> None:
        self._embedder = embedder
        self._vector_store = vector_store
        self._session = session
        self._parser = FileParser()
        self._chunker = TextChunker()

    def ingest_file(self, project_id: str, file_bytes: bytes, filename: str) -> IngestionResult:
        logger.info("Starting ingestion for '%s' (project=%s).", filename, project_id)
        try:
            if self._check_duplicate(project_id, filename, self._session):
                msg = f"File '{filename}' has already been ingested for project '{project_id}'."
                logger.warning(msg)
                return IngestionResult(filename=filename, success=False, chunks_created=0, error=msg)
        except Exception as exc:
            logger.warning("Duplicate check failed for '%s' — proceeding anyway: %s", filename, exc)
        try:
            sections = self._parser.parse(file_bytes, filename)
        except Exception as exc:
            logger.error("Parse failed for '%s': %s", filename, exc)
            return IngestionResult(filename=filename, success=False, chunks_created=0, error=f'Parse error: {exc}')
        if not sections:
            msg = f"No content extracted from '{filename}'."
            logger.warning(msg)
            return IngestionResult(filename=filename, success=False, chunks_created=0, error=msg)
        try:
            chunks: list[DocumentChunk] = self._chunker.chunk(sections)
        except Exception as exc:
            logger.error("Chunking failed for '%s': %s", filename, exc)
            return IngestionResult(filename=filename, success=False, chunks_created=0, error=f'Chunking error: {exc}')
        if not chunks:
            msg = f"No chunks produced from '{filename}'."
            logger.warning(msg)
            return IngestionResult(filename=filename, success=False, chunks_created=0, error=msg)
        logger.info("Produced %d chunks from '%s'.", len(chunks), filename)
        try:
            texts = [c.content for c in chunks]
            embeddings = self._embedder.embed(texts)
        except Exception as exc:
            logger.error("Embedding failed for '%s': %s", filename, exc)
            return IngestionResult(filename=filename, success=False, chunks_created=0, error=f'Embedding error: {exc}')
        try:
            chunks_dicts = [{'source_file': filename, 'chunk_index': c.chunk_index, 'content': c.content, 'metadata': c.metadata} for c in chunks]
            self._vector_store.store_document_chunks(project_id=project_id, chunks=chunks_dicts, embeddings=embeddings, session=self._session)
        except Exception as exc:
            logger.error("Storage failed for '%s': %s", filename, exc)
            return IngestionResult(filename=filename, success=False, chunks_created=0, error=f'Storage error: {exc}')
        logger.info("Successfully ingested '%s': %d chunks stored.", filename, len(chunks))
        return IngestionResult(filename=filename, success=True, chunks_created=len(chunks))

    def ingest_files(self, project_id: str, files: list[tuple[bytes, str]]) -> list[IngestionResult]:
        results: list[IngestionResult] = []
        for file_bytes, filename in files:
            result = self.ingest_file(project_id, file_bytes, filename)
            results.append(result)
        return results

    def _check_duplicate(self, project_id: str, filename: str, session: Any) -> bool:
        if hasattr(self._vector_store, 'has_document'):
            return self._vector_store.has_document(project_id=project_id, filename=filename, session=session)
        return False