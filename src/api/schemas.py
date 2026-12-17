from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Question(Input):
    question: str = Field(min_length=1, max_length=1500)


class Connect(Input):
    source: Literal["demo", "configured"]


class Feedback(Input):
    request_id: str = Field(pattern="^[a-f0-9]{32}$")
    vote: Literal["up", "down"]


class Result(BaseModel):
    request_id: str
    answer: str
    route: str
    sources: list[dict]
    generated_sql: str | None = None
    execution_time_ms: float
    token_usage: dict
    estimated_cost: float | None
    warnings: list[str]
    trace: list[dict]


class Document(BaseModel):
    id: str
    name: str
