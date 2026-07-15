from __future__ import annotations
import logging
import uuid
from typing import Any, Literal
from sqlalchemy import delete, func, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session
from src.db.models import DocumentChunk, SchemaMetadata
logger = logging.getLogger(__name__)

class VectorStore:

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def store_document_chunks(self, project_id: uuid.UUID, chunks: list[dict[str, Any]], embeddings: list[list[float]], session: Session) -> int:
        if len(chunks) != len(embeddings):
            raise ValueError(f'chunks ({len(chunks)}) and embeddings ({len(embeddings)}) must have the same length.')
        records = [DocumentChunk(project_id=project_id, source_file=chunk['source_file'], chunk_index=chunk['chunk_index'], content=chunk['content'], embedding=emb, metadata_=chunk.get('metadata')) for chunk, emb in zip(chunks, embeddings)]
        session.bulk_save_objects(records)
        session.commit()
        logger.info('Inserted %d document chunks for project %s.', len(records), project_id)
        return len(records)

    def store_schema_embeddings(self, project_id: uuid.UUID, schema_info: list[dict[str, Any]], embeddings: list[list[float]], session: Session) -> int:
        if len(schema_info) != len(embeddings):
            raise ValueError(f'schema_info ({len(schema_info)}) and embeddings ({len(embeddings)}) must have the same length.')
        records = [SchemaMetadata(project_id=project_id, table_name=info['table_name'], column_name=info['column_name'], data_type=info['data_type'], is_nullable=info.get('is_nullable', True), is_primary_key=info.get('is_primary_key', False), description=info.get('description'), embedding=emb) for info, emb in zip(schema_info, embeddings)]
        session.bulk_save_objects(records)
        session.commit()
        logger.info('Inserted %d schema metadata records for project %s.', len(records), project_id)
        return len(records)

    def similarity_search(self, query_embedding: list[float], project_id: uuid.UUID, top_k: int, session: Session, search_type: Literal['documents', 'schema']='documents') -> list[dict[str, Any]]:
        if search_type == 'documents':
            return self._search_documents(query_embedding, project_id, top_k, session)
        elif search_type == 'schema':
            return self._search_schema(query_embedding, project_id, top_k, session)
        else:
            raise ValueError(f"Invalid search_type '{search_type}'. Expected 'documents' or 'schema'.")

    def delete_project_data(self, project_id: uuid.UUID, session: Session) -> dict[str, int]:
        chunks_deleted = session.execute(delete(DocumentChunk).where(DocumentChunk.project_id == project_id)).rowcount
        schema_deleted = session.execute(delete(SchemaMetadata).where(SchemaMetadata.project_id == project_id)).rowcount
        session.commit()
        logger.info('Deleted %d chunks and %d schema records for project %s.', chunks_deleted, schema_deleted, project_id)
        return {'chunks_deleted': chunks_deleted, 'schema_deleted': schema_deleted}

    def _search_documents(self, query_embedding: list[float], project_id: uuid.UUID, top_k: int, session: Session) -> list[dict[str, Any]]:
        distance = DocumentChunk.embedding.cosine_distance(query_embedding)
        stmt = select(DocumentChunk.id, DocumentChunk.content, DocumentChunk.source_file, DocumentChunk.chunk_index, DocumentChunk.metadata_, distance.label('distance')).where(DocumentChunk.project_id == project_id, DocumentChunk.embedding.isnot(None)).order_by(distance).limit(top_k)
        rows = session.execute(stmt).all()
        return [{'id': str(row.id), 'content': row.content, 'score': round(1.0 - row.distance, 4), 'metadata': {'source_file': row.source_file, 'chunk_index': row.chunk_index, **(row.metadata_ or {})}} for row in rows]

    def _search_schema(self, query_embedding: list[float], project_id: uuid.UUID, top_k: int, session: Session) -> list[dict[str, Any]]:
        distance = SchemaMetadata.embedding.cosine_distance(query_embedding)
        stmt = select(SchemaMetadata.id, SchemaMetadata.table_name, SchemaMetadata.column_name, SchemaMetadata.data_type, SchemaMetadata.description, SchemaMetadata.is_primary_key, SchemaMetadata.is_nullable, distance.label('distance')).where(SchemaMetadata.project_id == project_id, SchemaMetadata.embedding.isnot(None)).order_by(distance).limit(top_k)
        rows = session.execute(stmt).all()
        return [{'id': str(row.id), 'content': f"{row.table_name}.{row.column_name} ({row.data_type}): {row.description or ''}", 'score': round(1.0 - row.distance, 4), 'metadata': {'table_name': row.table_name, 'column_name': row.column_name, 'data_type': row.data_type, 'is_primary_key': row.is_primary_key, 'is_nullable': row.is_nullable}} for row in rows]