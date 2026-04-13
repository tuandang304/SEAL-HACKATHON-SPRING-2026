from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


ChatRole = Literal["system", "user", "assistant"]
ServiceMode = Literal["mock", "proxy"]
HealthStatus = Literal["healthy", "degraded", "offline"]


class ChatMessage(BaseModel):
    id: str
    role: ChatRole
    content: str = Field(min_length=1)
    created_at: str = Field(alias="createdAt")

    model_config = {
        "populate_by_name": True,
    }


class ChatRequest(BaseModel):
    messages: list[ChatMessage]


class RetrievalChunk(BaseModel):
    id: str
    title: str
    snippet: str
    source: str
    score: float


class ChatTelemetry(BaseModel):
    mode: ServiceMode
    model: str
    latency_ms: int = Field(alias="latencyMs")
    retrieval_count: int = Field(alias="retrievalCount")

    model_config = {
        "populate_by_name": True,
    }


class TokenUsage(BaseModel):
    prompt_tokens: int = Field(alias="promptTokens")
    completion_tokens: int = Field(alias="completionTokens")
    total_tokens: int = Field(alias="totalTokens")

    model_config = {
        "populate_by_name": True,
    }


class ChatResponse(BaseModel):
    conversation_id: str = Field(alias="conversationId")
    message: ChatMessage
    retrievals: list[RetrievalChunk]
    telemetry: ChatTelemetry
    usage: TokenUsage

    model_config = {
        "populate_by_name": True,
    }


class HealthStats(BaseModel):
    active_conversations: int = Field(alias="activeConversations")
    total_messages: int = Field(alias="totalMessages")
    average_latency_ms: int = Field(alias="averageLatencyMs")
    retrieval_hit_rate: int = Field(alias="retrievalHitRate")

    model_config = {
        "populate_by_name": True,
    }


class HealthSnapshot(BaseModel):
    status: HealthStatus
    mode: ServiceMode
    checked_at: str = Field(alias="checkedAt")
    latency_ms: int = Field(alias="latencyMs")
    service: str
    details: list[str]
    stats: HealthStats

    model_config = {
        "populate_by_name": True,
    }

