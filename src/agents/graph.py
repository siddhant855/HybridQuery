from typing import Any
from langgraph.graph import StateGraph, START, END
from langfuse import get_client, observe, propagate_attributes
from src.agents.state import AgentState
from src.agents.input_guardrail import input_guardrail_node
from src.agents.router import router_node
from src.agents.schema_retrieval import schema_retrieval_node
from src.agents.sql_agent import sql_agent_node
from src.agents.sql_validator import sql_validator_node
from src.agents.document_retrieval import document_retrieval_node
from src.agents.groundedness_critic import groundedness_critic_node
from src.agents.synthesis import synthesis_node
from src.agents.output_guardrail import output_guardrail_node
from src.agents.cost_logger import cost_logger_node
from src.config import settings
import time

def sql_executor_node(state: AgentState) -> dict[str, Any]:
    start_time = time.perf_counter()
    from src.db.query_executor import QueryExecutor
    from src.db.connection_manager import ConnectionManager
    manager = ConnectionManager()
    executor = QueryExecutor(manager)
    try:
        res = executor.execute(state['project_id'], state['sql_validation']['sanitized_sql'])
        sql_result = {'rows': res.get('rows', []), 'columns': res.get('columns', [])}
        sql_error = None
    except Exception as e:
        sql_result = {}
        sql_error = str(e)
    end_time = time.perf_counter()
    return {'sql_result': sql_result, 'sql_error': sql_error, 'agent_hops': [{'agent': 'sql_executor', 'start_time': start_time, 'end_time': end_time, 'duration_ms': int((end_time - start_time) * 1000), 'tokens': 0, 'status': 'error' if sql_error else 'success'}]}

def build_graph():
    builder = StateGraph(AgentState)
    builder.add_node('input_guardrail', input_guardrail_node)
    builder.add_node('router', router_node)
    builder.add_node('schema_retrieval', schema_retrieval_node)
    builder.add_node('sql_agent', sql_agent_node)
    builder.add_node('sql_validator', sql_validator_node)
    builder.add_node('sql_executor', sql_executor_node)
    builder.add_node('document_retrieval', document_retrieval_node)
    builder.add_node('groundedness_critic', groundedness_critic_node)
    builder.add_node('synthesis', synthesis_node)
    builder.add_node('output_guardrail', output_guardrail_node)
    builder.add_node('cost_logger', cost_logger_node)

    def route_after_guardrail(state: AgentState) -> str:
        if state.get('route') == 'blocked':
            return 'cost_logger'
        return 'router'

    def route_after_router(state: AgentState) -> str:
        r = state.get('route')
        if r == 'sql':
            return 'schema_retrieval'
        elif r == 'rag':
            return 'document_retrieval'
        return 'schema_retrieval'

    def route_after_validation(state: AgentState) -> str:
        val = state.get('sql_validation', {})
        if val.get('valid'):
            return 'sql_executor'
        if state.get('sql_retry_count', 0) < 3:
            return 'sql_agent'
        return 'output_guardrail'

    def route_after_critic(state: AgentState) -> str:
        if state.get('route') == 'hybrid':
            return 'synthesis'
        return 'output_guardrail'
    builder.add_edge(START, 'input_guardrail')
    builder.add_conditional_edges('input_guardrail', route_after_guardrail)
    builder.add_conditional_edges('router', route_after_router)
    builder.add_edge('schema_retrieval', 'sql_agent')
    builder.add_edge('sql_agent', 'sql_validator')
    builder.add_conditional_edges('sql_validator', route_after_validation)
    builder.add_edge('sql_executor', 'document_retrieval')
    builder.add_edge('document_retrieval', 'groundedness_critic')
    builder.add_conditional_edges('groundedness_critic', route_after_critic)
    builder.add_edge('synthesis', 'output_guardrail')
    builder.add_edge('output_guardrail', 'cost_logger')
    builder.add_edge('cost_logger', END)
    return builder.compile()

@observe(name='hybridquery-request')
def run_query(question: str, project_id: str, db_dialect: str='postgresql', session_id: str | None = None) -> AgentState:
    graph = build_graph()
    initial_state = {'question': question, 'project_id': project_id, 'db_dialect': db_dialect, 'guardrail_flags': [], 'agent_hops': [], 'sql_retry_count': 0, 'total_tokens': 0, 'total_cost': 0.0}
    trace_session_id = session_id or project_id
    with propagate_attributes(session_id=trace_session_id, trace_name='hybridquery-request', tags=['hybridquery', db_dialect.lower()], metadata={'project_id': project_id, 'db_dialect': db_dialect}):
        result = graph.invoke(initial_state)
    if settings.observability.enable_langfuse and settings.langfuse_public_key and settings.langfuse_secret_key:
        get_client().flush()
    return result