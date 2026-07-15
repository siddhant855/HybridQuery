from __future__ import annotations
import logging
import time
from datetime import datetime, timezone
from typing import Any
from src.agents.state import AgentState
from src.config import settings
logger = logging.getLogger(__name__)
_vector_store = None

def _get_vector_store():
    global _vector_store
    if _vector_store is None:
        from src.db.vector_store import VectorStore
        from sqlalchemy import create_engine
        from src.config import settings
        
        engine = create_engine(settings.internal_db_url)
        _vector_store = VectorStore(engine)
    return _vector_store

def _format_schema(schema_items: list[dict[str, Any]]) -> str:
    if not schema_items:
        return '-- No relevant schema found.'
    lines: list[str] = []
    seen_tables: set[str] = set()
    for item in schema_items:
        table = item.get('table_name', item.get('name', 'unknown_table'))
        if table in seen_tables:
            continue
        seen_tables.add(table)
        columns = item.get('columns', [])
        description = item.get('description', '')
        lines.append(f'-- Table: {table}')
        if description:
            lines.append(f'-- Description: {description}')
        if columns:
            col_defs = []
            for col in columns:
                col_name = col.get('name', '?')
                col_type = col.get('type', 'TEXT')
                col_desc = col.get('description', '')
                col_str = f'  {col_name} {col_type}'
                if col_desc:
                    col_str += f'  -- {col_desc}'
                col_defs.append(col_str)
            lines.append(f'CREATE TABLE {table} (')
            lines.append(',\n'.join(col_defs))
            lines.append(');')
        else:
            lines.append(f'-- (columns not available for {table})')
        lines.append('')
    return '\n'.join(lines)

def schema_retrieval_node(state: AgentState) -> dict[str, Any]:
    start = time.perf_counter()
    start_ts = datetime.now(timezone.utc).isoformat()
    question: str = state.get('input_redacted', state.get('question', ''))
    project_id: str = state.get('project_id', '')
    hops: list[dict[str, Any]] = list(state.get('agent_hops', []))
    status = 'success'
    try:
        vs = _get_vector_store()
        top_k = settings.retrieval.top_k_schema
        
        from src.ingestion.embedder import Embedder
        import uuid
        from sqlalchemy.orm import sessionmaker
        
        embedder = Embedder()
        query_embedding = embedder.embed_single(question)
        
        try:
            p_id = uuid.UUID(str(project_id))
        except ValueError:
            p_id = uuid.UUID('00000000-0000-0000-0000-000000000000')
            
        SessionLocal = sessionmaker(bind=vs._engine)
        session = SessionLocal()
        
        try:
            results: list[dict[str, Any]] = vs.similarity_search(query_embedding=query_embedding, project_id=p_id, session=session, search_type='schema', top_k=top_k)
        finally:
            session.close()
            
        schema_text = _format_schema(results)
        logger.info("Schema retrieval returned %d items for question='%s'", len(results), question[:80])
        result: dict[str, Any] = {'relevant_schema': results, 'schema_text': schema_text}
    except Exception as exc:
        logger.exception('Error in schema_retrieval_node')
        status = 'error'
        result = {'relevant_schema': [], 'schema_text': '-- Schema retrieval failed. No context available.', 'error': f'Schema retrieval error: {exc}'}
    end = time.perf_counter()
    hops.append({'agent': 'schema_retrieval', 'start_time': start_ts, 'end_time': datetime.now(timezone.utc).isoformat(), 'duration_ms': int((end - start) * 1000), 'tokens': 0, 'status': status})
    result['agent_hops'] = hops
    return result