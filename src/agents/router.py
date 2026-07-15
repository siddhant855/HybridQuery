from __future__ import annotations
import json
import logging
import re
import time
from datetime import datetime, timezone
from typing import Any
from langfuse import observe
from src.agents.state import AgentState
from src.config import settings
logger = logging.getLogger(__name__)
_SQL_KEYWORDS = {'count', 'sum', 'average', 'avg', 'total', 'how many', 'group by', 'maximum', 'minimum', 'max', 'min', 'revenue', 'sales', 'profit', 'quantity', 'price', 'top', 'bottom', 'rank', 'order by', 'filter', 'between', 'greater than', 'less than', 'where', 'table', 'column', 'row', 'record', 'database', 'aggregate', 'distinct', 'join'}
_RAG_KEYWORDS = {'explain', 'describe', 'what is', 'how does', 'policy', 'guideline', 'document', 'report', 'summarize', 'summary', 'overview', 'definition', 'procedure', 'process', 'regulation', 'standard', 'compare', 'contrast', 'difference between'}

def _keyword_score(question: str, keywords: set[str]) -> float:
    q = question.lower()
    hits = sum((1 for kw in keywords if kw in q))
    return hits / max(len(keywords), 1)
_ROUTER_SYSTEM = 'You are a query router for a hybrid database + document system.\n\nGiven a user question, classify it as ONE of:\n- "sql"    — answerable by querying structured data in a relational database\n- "rag"    — answerable from unstructured documents (PDFs, reports, policies)\n- "hybrid" — needs BOTH structured data AND document context\n\nRespond with ONLY a JSON object: {{"route": "<sql|rag|hybrid>"}}\nDo NOT include any other text.\n'
_ROUTER_USER = 'Question: {question}\n\nAvailable resources:\n- Database tables: {has_db}\n- Uploaded documents: {has_docs}\n'
_llm = None

def _get_llm():
    global _llm
    if _llm is None:
        from langchain_groq import ChatGroq
        _llm = ChatGroq(model=settings.llm.router_model, api_key=settings.groq_api_key, temperature=settings.llm.temperature, max_tokens=128)
    return _llm

def _has_database(state: dict[str, Any]) -> bool:
    cm = state.get('connection_manager')
    return cm is not None

def _has_documents(state: dict[str, Any]) -> bool:
    # First check if there are documents in session state
    if state.get('docs_uploaded'):
        return True
        
    project_id = state.get('project_id', '')
    try:
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker
        from src.config import settings
        from src.db.models import DocumentChunk
        import uuid
        
        engine = create_engine(settings.internal_db_url)
        SessionLocal = sessionmaker(bind=engine)
        session = SessionLocal()
        
        try:
            p_id = uuid.UUID(str(project_id))
        except ValueError:
            p_id = uuid.UUID('00000000-0000-0000-0000-000000000000')
            
        count = session.query(DocumentChunk).filter_by(project_id=p_id).limit(1).count()
        session.close()
        return count > 0
    except Exception as exc:
        logger.error(f"Error checking for documents: {exc}")
        return False

@observe(name='router-node', as_type='span')
def router_node(state: AgentState) -> dict[str, Any]:
    start = time.perf_counter()
    start_ts = datetime.now(timezone.utc).isoformat()
    question: str = state.get('input_redacted', state.get('question', ''))
    project_id: str = state.get('project_id', '')
    hops: list[dict[str, Any]] = list(state.get('agent_hops', []))
    tokens_used = 0
    status = 'success'
    try:
        has_db = _has_database(state)
        has_docs = _has_documents(state)
        if not has_db and (not has_docs):
            route = 'blocked'
            end = time.perf_counter()
            hops.append({'agent': 'router', 'start_time': start_ts, 'end_time': datetime.now(timezone.utc).isoformat(), 'duration_ms': int((end - start) * 1000), 'tokens': 0, 'status': status})
            return {'route': route, 'final_answer': 'No database or documents are available for this project. Please connect a database or upload documents first.', 'agent_hops': hops}
        if not has_db:
            forced_route = 'rag'
        elif not has_docs:
            forced_route = 'sql'
        else:
            forced_route = None
        if forced_route:
            route = forced_route
        else:
            try:
                llm = _get_llm()
                messages = [{'role': 'system', 'content': _ROUTER_SYSTEM}, {'role': 'user', 'content': _ROUTER_USER.format(question=question, has_db='yes' if has_db else 'no', has_docs='yes' if has_docs else 'no')}]
                response = llm.invoke(messages)
                tokens_used = getattr(response, 'usage_metadata', {}).get('total_tokens', 0) if hasattr(response, 'usage_metadata') else 0
                content = response.content.strip()
                json_match = re.search('\\{[^}]+\\}', content)
                if json_match:
                    parsed = json.loads(json_match.group())
                    route = parsed.get('route', 'rag')
                else:
                    content_lower = content.lower()
                    if 'hybrid' in content_lower:
                        route = 'hybrid'
                    elif 'sql' in content_lower:
                        route = 'sql'
                    else:
                        route = 'rag'
            except Exception as llm_exc:
                logger.warning('LLM router failed, falling back to heuristics: %s', llm_exc)
                sql_score = _keyword_score(question, _SQL_KEYWORDS)
                rag_score = _keyword_score(question, _RAG_KEYWORDS)
                if sql_score > 0 and rag_score > 0:
                    route = 'hybrid'
                elif sql_score > rag_score:
                    route = 'sql'
                else:
                    route = 'rag'
        if route not in ('sql', 'rag', 'hybrid', 'blocked'):
            route = 'rag'
        logger.info("Router decision: route=%s for question='%s'", route, question[:80])
    except Exception as exc:
        logger.exception('Unexpected error in router_node')
        status = 'error'
        route = 'rag'
    end = time.perf_counter()
    hops.append({'agent': 'router', 'start_time': start_ts, 'end_time': datetime.now(timezone.utc).isoformat(), 'duration_ms': int((end - start) * 1000), 'tokens': tokens_used, 'status': status})
    return {'route': route, 'agent_hops': hops}