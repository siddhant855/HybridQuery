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
_llm = None

def _get_llm():
    global _llm
    if _llm is None:
        from langchain_groq import ChatGroq
        _llm = ChatGroq(model=settings.llm.critic_model, api_key=settings.groq_api_key, temperature=settings.llm.temperature, max_tokens=1024)
    return _llm
_CRITIC_SYSTEM = 'You are a groundedness evaluator. Your job is to check whether an answer is\nfully supported by the provided evidence.\n\nEvaluate the answer and respond with a JSON object:\n{{\n  "score": <float 0.0 to 1.0>,\n  "issues": [<list of strings describing unsupported claims, empty if fully grounded>]\n}}\n\nScoring guide:\n- 1.0  = every claim in the answer is directly supported by the evidence\n- 0.7+ = mostly supported, minor extrapolations\n- 0.4–0.7 = partially supported, some unsupported claims\n- <0.4 = largely unsupported or hallucinated\n\nRespond with ONLY the JSON object. No other text.\n'
_CRITIC_SQL_USER = '## Evidence (SQL Query Result)\nQuery: {sql}\nColumns: {columns}\nSample rows (up to 10):\n{rows_text}\n\n## Answer to Evaluate\n{answer}\n'
_CRITIC_RAG_USER = '## Evidence (Document Excerpts)\n{chunks_text}\n\n## Answer to Evaluate\n{answer}\n'

def _format_rows(sql_result: dict[str, Any], max_rows: int=10) -> str:
    rows = sql_result.get('rows', [])[:max_rows]
    if not rows:
        return '(no rows)'
    lines: list[str] = []
    for i, row in enumerate(rows, 1):
        if isinstance(row, dict):
            lines.append(f'  Row {i}: {row}')
        elif isinstance(row, (list, tuple)):
            lines.append(f'  Row {i}: {list(row)}')
        else:
            lines.append(f'  Row {i}: {row}')
    return '\n'.join(lines)

def _format_chunks_for_critic(chunks: list[dict[str, Any]]) -> str:
    if not chunks:
        return '(no document excerpts)'
    lines: list[str] = []
    for i, chunk in enumerate(chunks, 1):
        text = chunk.get('text', chunk.get('content', chunk.get('page_content', '')))
        lines.append(f'Chunk {i}: {text[:500]}')
    return '\n'.join(lines)

@observe(name='groundedness-critic-node', as_type='span')
def groundedness_critic_node(state: AgentState) -> dict[str, Any]:
    start = time.perf_counter()
    start_ts = datetime.now(timezone.utc).isoformat()
    route: str = state.get('route', 'rag')
    hops: list[dict[str, Any]] = list(state.get('agent_hops', []))
    tokens_used = 0
    status = 'success'
    answer = state.get('final_answer', '')
    if not answer:
        if route == 'sql':
            answer = state.get('final_answer', '')
        elif route == 'rag':
            answer = state.get('rag_answer', '')
    if not answer:
        end = time.perf_counter()
        hops.append({'agent': 'groundedness_critic', 'start_time': start_ts, 'end_time': datetime.now(timezone.utc).isoformat(), 'duration_ms': int((end - start) * 1000), 'tokens': 0, 'status': 'skipped'})
        return {'groundedness_score': 0.0, 'groundedness_issues': ['No answer to evaluate.'], 'agent_hops': hops}
    try:
        llm = _get_llm()
        if route in ('sql', 'hybrid') and state.get('sql_result'):
            sql_result = state['sql_result']
            user_prompt = _CRITIC_SQL_USER.format(sql=state.get('generated_sql', 'N/A'), columns=sql_result.get('columns', []), rows_text=_format_rows(sql_result), answer=answer)
        elif state.get('retrieved_chunks'):
            user_prompt = _CRITIC_RAG_USER.format(chunks_text=_format_chunks_for_critic(state['retrieved_chunks']), answer=answer)
        else:
            user_prompt = f'## No evidence available\n\n## Answer to Evaluate\n{answer}'
        messages = [{'role': 'system', 'content': _CRITIC_SYSTEM}, {'role': 'user', 'content': user_prompt}]
        response = llm.invoke(messages)
        tokens_used = response.usage_metadata.get('total_tokens', 0) if hasattr(response, 'usage_metadata') and response.usage_metadata else 0
        content = response.content.strip()
        json_match = re.search('\\{[^}]*"score"[^}]*\\}', content, re.DOTALL)
        if json_match:
            parsed = json.loads(json_match.group())
            score = float(parsed.get('score', 0.5))
            issues = parsed.get('issues', [])
        else:
            logger.warning('Could not parse critic JSON response: %s', content[:200])
            score = 0.5
            issues = ['Could not parse critic evaluation.']
        score = max(0.0, min(1.0, score))
        logger.info('Groundedness critic score=%.2f, issues=%d for route=%s', score, len(issues), route)
        result: dict[str, Any] = {'groundedness_score': score, 'groundedness_issues': issues}
        threshold = settings.guardrails.groundedness_threshold
        if score < threshold:
            logger.warning('Groundedness score %.2f below threshold %.2f — answer may not be reliable.', score, threshold)
    except Exception as exc:
        logger.exception('Error in groundedness_critic_node')
        status = 'error'
        result = {'groundedness_score': 0.0, 'groundedness_issues': [f'Critic error: {exc}'], 'error': f'Groundedness critic error: {exc}'}
    end = time.perf_counter()
    hops.append({'agent': 'groundedness_critic', 'start_time': start_ts, 'end_time': datetime.now(timezone.utc).isoformat(), 'duration_ms': int((end - start) * 1000), 'tokens': tokens_used, 'status': status})
    result['agent_hops'] = hops
    return result