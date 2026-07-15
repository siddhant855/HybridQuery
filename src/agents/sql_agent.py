from __future__ import annotations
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
        _llm = ChatGroq(model=settings.llm.sql_model, api_key=settings.groq_api_key, temperature=settings.llm.temperature, max_tokens=settings.llm.max_tokens)
    return _llm

def _extract_sql(text: str) -> str:
    pattern = '```(?:sql)?\\s*\\n?(.*?)```'
    match = re.search(pattern, text, re.DOTALL | re.IGNORECASE)
    if match:
        return match.group(1).strip()
    select_match = re.search('(SELECT\\s.+?)(?:;|\\Z)', text, re.DOTALL | re.IGNORECASE)
    if select_match:
        return select_match.group(1).strip().rstrip(';') + ';'
    return text.strip()
_SQL_SYSTEM = "You are an expert SQL query writer. Given a database schema and a natural\nlanguage question, generate a single, correct {dialect} SQL query.\n\nRules:\n- Write ONLY a single SELECT query.\n- Do NOT use DDL/DML statements (no INSERT, UPDATE, DELETE, DROP, etc.).\n- Use only the tables and columns provided in the schema.\n- Include appropriate JOINs when data spans multiple tables.\n- Use aliases for readability.\n- Always add a LIMIT clause if the question doesn't specify one (default LIMIT {max_rows}).\n- Wrap column names with spaces or reserved words in double quotes.\n- Return ONLY the SQL query inside a ```sql code block.\n"
_SQL_USER = '## Database Schema\n{schema_text}\n\n## Question\n{question}\n'
_SQL_RETRY = '\n## Previous Attempt Failed\nThe previous SQL query produced an error. Please fix it.\n\nPrevious SQL:\n```sql\n{previous_sql}\n```\n\nError:\n{error}\n'

@observe(name='sql-agent-node', as_type='span')
def sql_agent_node(state: AgentState) -> dict[str, Any]:
    start = time.perf_counter()
    start_ts = datetime.now(timezone.utc).isoformat()
    question: str = state.get('input_redacted', state.get('question', ''))
    schema_text: str = state.get('schema_text', '')
    dialect: str = state.get('db_dialect', 'postgresql')
    retry_count: int = state.get('sql_retry_count', 0)
    previous_sql: str = state.get('generated_sql', '')
    sql_error: str = state.get('sql_error', '')
    hops: list[dict[str, Any]] = list(state.get('agent_hops', []))
    tokens_used = 0
    status = 'success'
    try:
        llm = _get_llm()
        system_prompt = _SQL_SYSTEM.format(dialect=dialect, max_rows=settings.sql.max_rows)
        user_prompt = _SQL_USER.format(schema_text=schema_text, question=question)
        if retry_count > 0 and sql_error:
            user_prompt += _SQL_RETRY.format(previous_sql=previous_sql, error=sql_error)
        messages = [{'role': 'system', 'content': system_prompt}, {'role': 'user', 'content': user_prompt}]
        response = llm.invoke(messages)
        tokens_used = response.usage_metadata.get('total_tokens', 0) if hasattr(response, 'usage_metadata') and response.usage_metadata else 0
        generated_sql = _extract_sql(response.content)
        logger.info('SQL Agent generated query (retry=%d): %s', retry_count, generated_sql[:200])
        result: dict[str, Any] = {'generated_sql': generated_sql}
    except Exception as exc:
        logger.exception('Error in sql_agent_node')
        status = 'error'
        result = {'generated_sql': '', 'sql_error': f'SQL generation error: {exc}', 'error': f'SQL agent error: {exc}'}
    end = time.perf_counter()
    hops.append({'agent': 'sql_agent', 'start_time': start_ts, 'end_time': datetime.now(timezone.utc).isoformat(), 'duration_ms': int((end - start) * 1000), 'tokens': tokens_used, 'status': status})
    result['agent_hops'] = hops
    return result
_query_executor = None

def _get_query_executor():
    global _query_executor
    if _query_executor is None:
        from src.db.query_executor import QueryExecutor
        _query_executor = QueryExecutor()
    return _query_executor

@observe(name='sql-executor-node', as_type='span')
def sql_executor_node(state: AgentState) -> dict[str, Any]:
    start = time.perf_counter()
    start_ts = datetime.now(timezone.utc).isoformat()
    hops: list[dict[str, Any]] = list(state.get('agent_hops', []))
    status = 'success'
    validation = state.get('sql_validation', {})
    sql = validation.get('sanitized_sql', state.get('generated_sql', ''))
    project_id: str = state.get('project_id', '')
    route: str = state.get('route', 'sql')
    try:
        executor = _get_query_executor()
        exec_result = executor.execute(sql=sql, project_id=project_id, timeout_seconds=settings.sql.query_timeout_seconds)
        sql_result: dict[str, Any] = {'columns': exec_result.get('columns', []), 'rows': exec_result.get('rows', []), 'row_count': exec_result.get('row_count', 0), 'truncated': exec_result.get('truncated', False)}
        sql_provenance: dict[str, Any] = {'sql': sql, 'dialect': state.get('db_dialect', 'postgresql'), 'row_count': sql_result['row_count'], 'truncated': sql_result['truncated']}
        result: dict[str, Any] = {'sql_result': sql_result, 'sql_provenance': sql_provenance}
        if route != 'hybrid':
            result['final_answer'] = _format_sql_answer(state.get('question', ''), sql_result, sql)
        logger.info('SQL execution returned %d rows (truncated=%s)', sql_result['row_count'], sql_result['truncated'])
    except Exception as exc:
        logger.exception('Error in sql_executor_node')
        status = 'error'
        result = {'sql_result': {'columns': [], 'rows': [], 'row_count': 0, 'error': str(exc)}, 'sql_provenance': {'sql': sql, 'error': str(exc)}, 'error': f'SQL execution error: {exc}'}
        if route != 'hybrid':
            result['final_answer'] = f'I was unable to execute the database query. Error: {exc}'
    end = time.perf_counter()
    hops.append({'agent': 'sql_executor', 'start_time': start_ts, 'end_time': datetime.now(timezone.utc).isoformat(), 'duration_ms': int((end - start) * 1000), 'tokens': 0, 'status': status})
    result['agent_hops'] = hops
    return result

def _format_sql_answer(question: str, sql_result: dict[str, Any], sql: str) -> str:
    rows = sql_result.get('rows', [])
    columns = sql_result.get('columns', [])
    if not rows:
        return 'The query returned no results.'
    if len(rows) == 1 and len(columns) == 1:
        return f'The answer is: **{(rows[0][0] if isinstance(rows[0], (list, tuple)) else list(rows[0].values())[0])}**'
    lines = [f'Query returned **{len(rows)}** row(s).\n']
    display_rows = rows[:20]
    if columns:
        header = '| ' + ' | '.join((str(c) for c in columns)) + ' |'
        sep = '| ' + ' | '.join(('---' for _ in columns)) + ' |'
        lines.append(header)
        lines.append(sep)
        for row in display_rows:
            if isinstance(row, dict):
                vals = [str(row.get(c, '')) for c in columns]
            elif isinstance(row, (list, tuple)):
                vals = [str(v) for v in row]
            else:
                vals = [str(row)]
            lines.append('| ' + ' | '.join(vals) + ' |')
    if len(rows) > 20:
        lines.append(f'\n*...and {len(rows) - 20} more rows.*')
    return '\n'.join(lines)