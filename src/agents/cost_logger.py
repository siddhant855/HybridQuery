import time
from typing import Any
from src.agents.state import AgentState

def cost_logger_node(state: AgentState) -> dict[str, Any]:
    start_time = time.perf_counter()
    hops = state.get('agent_hops', [])
    total_tokens = sum((hop.get('tokens', 0) for hop in hops))
    cost_usd = total_tokens * 1e-05
    end_time = time.perf_counter()
    duration_ms = int((end_time - start_time) * 1000)
    return {'total_tokens': total_tokens, 'total_cost': cost_usd, 'agent_hops': [{'agent': 'cost_logger', 'start_time': start_time, 'end_time': end_time, 'duration_ms': duration_ms, 'tokens': 0, 'status': 'success'}]}