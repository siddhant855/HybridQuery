from typing import Literal, TypedDict


class AgentState(TypedDict, total=False):
    question: str
    request_id: str
    owner: str
    route: Literal["sql", "rag", "hybrid", "clarify", "blocked"]
    schema_info: dict
    generated_sql: str
    rows: list
    excerpt: str
    hits: list[dict]
    sources: list[dict]
    answer: str
    warnings: list[str]
    error: str
    trace: list[dict]
    token_usage: dict
    estimated_cost: float | None
    execution_time_ms: float
