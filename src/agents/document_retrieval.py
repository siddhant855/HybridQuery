from __future__ import annotations
import logging
import time
from datetime import datetime, timezone
from typing import Any
from langfuse import observe
from src.agents.state import AgentState
from src.config import settings
logger = logging.getLogger(__name__)
_vector_store = None
_llm = None

def _get_vector_store():
    global _vector_store
    if _vector_store is None:
        from src.db.vector_store import VectorStore
        from sqlalchemy import create_engine
        from src.config import settings
        
        engine = create_engine(settings.internal_db_url)
        _vector_store = VectorStore(engine)
    return _vector_store

def _get_llm():
    global _llm
    if _llm is None:
        from langchain_groq import ChatGroq
        _llm = ChatGroq(model=settings.llm.rag_model, api_key=settings.groq_api_key, temperature=settings.llm.temperature, max_tokens=settings.llm.max_tokens)
    return _llm
_RAG_SYSTEM = """You are a helpful, knowledgeable assistant. Answer the user's question based ONLY on the provided document excerpts.

Rules:
- Give a clear, natural, human-readable answer as if you are explaining to a person in conversation.
- Synthesize information from ALL relevant excerpts into a coherent, well-structured response.
- Use proper formatting: bullet points, bold text, and paragraphs to make the answer easy to read.
- Include specific details like names, dates, numbers, company names, skills, etc. from the excerpts.
- Do NOT reference chunk numbers or say things like "[Chunk 1]" — just present the information naturally.
- If the excerpts don't contain enough information, say so honestly but still share whatever relevant details you found.
- Do not hallucinate or invent information not present in the excerpts.
"""
_RAG_USER = '## Document Context\n\n{chunks_text}\n\n## User Question\n{question}\n'

def _format_chunks(chunks: list[dict[str, Any]]) -> str:
    if not chunks:
        return '(No relevant document excerpts found.)'
    lines: list[str] = []
    for i, chunk in enumerate(chunks, 1):
        source = chunk.get('source', chunk.get('metadata', {}).get('source', 'unknown'))
        text = chunk.get('text', chunk.get('content', chunk.get('page_content', '')))
        lines.append(f'### Chunk {i} (Source: {source})')
        lines.append(text.strip())
        lines.append('')
    return '\n'.join(lines)

@observe(name='document-retrieval-node', as_type='span')
def document_retrieval_node(state: AgentState) -> dict[str, Any]:
    start = time.perf_counter()
    start_ts = datetime.now(timezone.utc).isoformat()
    question: str = state.get('input_redacted', state.get('question', ''))
    project_id: str = state.get('project_id', '')
    route: str = state.get('route', 'rag')
    hops: list[dict[str, Any]] = list(state.get('agent_hops', []))
    tokens_used = 0
    status = 'success'
    try:
        vs = _get_vector_store()
        top_k = settings.retrieval.top_k_documents
        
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
            chunks: list[dict[str, Any]] = vs.similarity_search(query_embedding=query_embedding, project_id=p_id, session=session, search_type='documents', top_k=top_k)
        finally:
            session.close()
            
        logger.info("Document retrieval returned %d chunks for question='%s'", len(chunks), question[:80])
        chunks_text = _format_chunks(chunks)
        llm = _get_llm()
        messages = [{'role': 'system', 'content': _RAG_SYSTEM}, {'role': 'user', 'content': _RAG_USER.format(chunks_text=chunks_text, question=question)}]
        response = llm.invoke(messages)
        tokens_used = response.usage_metadata.get('total_tokens', 0) if hasattr(response, 'usage_metadata') and response.usage_metadata else 0
        rag_answer = response.content.strip()
        result: dict[str, Any] = {'retrieved_chunks': chunks, 'rag_answer': rag_answer}
        if route != 'hybrid':
            result['final_answer'] = rag_answer
    except Exception as exc:
        logger.exception('Error in document_retrieval_node')
        status = 'error'
        result = {'retrieved_chunks': [], 'rag_answer': '', 'error': f'Document retrieval error: {exc}'}
        if route != 'hybrid':
            result['final_answer'] = f'I was unable to retrieve relevant documents. Error: {exc}'
    end = time.perf_counter()
    hops.append({'agent': 'document_retrieval', 'start_time': start_ts, 'end_time': datetime.now(timezone.utc).isoformat(), 'duration_ms': int((end - start) * 1000), 'tokens': tokens_used, 'status': status})
    result['agent_hops'] = hops
    return result