import time
from typing import Any
from langfuse import observe
from src.agents.state import AgentState
from src.config import settings
from langchain_groq import ChatGroq
from langchain_core.prompts import PromptTemplate
_llm = None

def get_llm():
    global _llm
    if _llm is None:
        _llm = ChatGroq(model=settings.llm.synthesis_model, temperature=settings.llm.temperature)
    return _llm

@observe(name='synthesis-node', as_type='span')
def synthesis_node(state: AgentState) -> dict[str, Any]:
    start_time = time.perf_counter()
    sql_result = state.get('sql_result', {})
    rag_answer = state.get('rag_answer', '')
    question = state['question']
    final_answer = ''
    error = None
    try:
        if state.get('route') == 'hybrid':
            llm = get_llm()
            prompt = PromptTemplate.from_template('You are an intelligent assistant. Combine the structured SQL result and unstructured text RAG answer into a cohesive final answer.\n\nQuestion: {question}\n\nSQL Results: {sql}\n\nRAG Insights: {rag}\n\nFinal Answer:')
            chain = prompt | llm
            res = chain.invoke({'question': question, 'sql': str(sql_result), 'rag': rag_answer})
            final_answer = res.content
        elif state.get('route') == 'sql':
            final_answer = f"SQL Result: {sql_result.get('rows', [])}"
        elif state.get('route') == 'rag':
            final_answer = rag_answer
    except Exception as e:
        error = str(e)
        final_answer = 'Error during synthesis.'
    end_time = time.perf_counter()
    duration_ms = int((end_time - start_time) * 1000)
    return {'final_answer': final_answer, 'agent_hops': [{'agent': 'synthesis', 'start_time': start_time, 'end_time': end_time, 'duration_ms': duration_ms, 'tokens': 0, 'status': 'error' if error else 'success'}]}