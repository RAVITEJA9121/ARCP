from typing import Any, Literal

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    user_id: str = Field(min_length=1, max_length=128)
    tenant_id: str = Field(min_length=1, max_length=128)
    department: str = Field(min_length=1, max_length=128)
    prompt: str = Field(min_length=1)
    project_id: str | None = Field(default=None, max_length=128)
    metadata: dict[str, Any] = Field(default_factory=dict)


class ChatResponse(BaseModel):
    source: Literal["cache", "llm"]
    answer: str
    cache_entry_id: str
    similarity: float | None = None
    request_id: str


class CacheInvalidationRequest(BaseModel):
    cache_entry_id: str | None = None
    tenant_id: str | None = None
    department: str | None = None
    project_id: str | None = None


class CacheInvalidationResponse(BaseModel):
    invalidated_count: int


class AnalyticsSummary(BaseModel):
    request_count: int
    cache_hit_count: int
    llm_invocation_count: int
    cache_hit_rate: float
    tokens_saved_estimate: int
    cost_saved_estimate: float
    repeated_prompt_count: int


class HealthResponse(BaseModel):
    status: Literal["ok"]

