from __future__ import annotations
from typing import Any, Literal, TypedDict

class AgentState(TypedDict, total=False):
    question: str
    project_id: str
    db_dialect: str
    input_safe: bool
    input_redacted: str
    guardrail_flags: list[dict[str, Any]]
    route: Literal['sql', 'rag', 'hybrid', 'blocked']
    relevant_schema: list[dict[str, Any]]
    schema_text: str
    generated_sql: str
    sql_validation: dict[str, Any]
    sql_result: dict[str, Any]
    sql_retry_count: int
    sql_error: str
    retrieved_chunks: list[dict[str, Any]]
    rag_answer: str
    groundedness_score: float
    groundedness_issues: list[str]
    final_answer: str
    citations: list[dict[str, Any]]
    sql_provenance: dict[str, Any]
    output_safe: bool
    output_redacted: str
    trace_id: str
    agent_hops: list[dict[str, Any]]
    total_tokens: int
    total_cost: float
    error: str