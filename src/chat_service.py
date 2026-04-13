from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from datetime import UTC, datetime
from threading import Lock
from time import monotonic
from uuid import uuid4

from src.models import (
    ChatMessage,
    ChatRequest,
    ChatResponse,
    ChatTelemetry,
    HealthSnapshot,
    HealthStats,
    RetrievalChunk,
    TokenUsage,
)


ACTIVE_WINDOW_SECONDS = 300


@dataclass(frozen=True)
class KnowledgeCard:
    id: str
    title: str
    source: str
    snippet: str
    keywords: tuple[str, ...]


@dataclass
class ServiceMetrics:
    total_requests: int = 0
    total_messages: int = 0
    total_latency_ms: int = 0
    retrieval_hit_requests: int = 0
    recent_activity: deque[float] = field(default_factory=deque)
    lock: Lock = field(default_factory=Lock, repr=False)

    def record(self, message_count: int, latency_ms: int, retrieval_count: int) -> None:
        now = monotonic()
        with self.lock:
            self.total_requests += 1
            self.total_messages += message_count
            self.total_latency_ms += latency_ms
            if retrieval_count > 0:
                self.retrieval_hit_requests += 1

            self.recent_activity.append(now)
            self._prune(now)

    def snapshot(self) -> HealthStats:
        now = monotonic()
        with self.lock:
            self._prune(now)
            average_latency = (
                round(self.total_latency_ms / self.total_requests)
                if self.total_requests
                else 0
            )
            retrieval_hit_rate = (
                round((self.retrieval_hit_requests / self.total_requests) * 100)
                if self.total_requests
                else 100
            )
            return HealthStats(
                activeConversations=len(self.recent_activity),
                totalMessages=self.total_messages,
                averageLatencyMs=average_latency,
                retrievalHitRate=retrieval_hit_rate,
            )

    def _prune(self, now: float) -> None:
        while self.recent_activity and now - self.recent_activity[0] > ACTIVE_WINDOW_SECONDS:
            self.recent_activity.popleft()


KNOWLEDGE_BASE: tuple[KnowledgeCard, ...] = (
    KnowledgeCard(
        id="repo-structure",
        title="Repo scaffolding status",
        source="CLAUDE.md",
        snippet=(
            "The Python repository is still a scaffold with uv, a tiny main.py entry "
            "point, and empty src/tests packages."
        ),
        keywords=("repo", "structure", "python", "main", "src", "tests", "status"),
    ),
    KnowledgeCard(
        id="rag-direction",
        title="RAG direction",
        source=".agents/skills/langchain-rag/SKILL.md",
        snippet=(
            "The workspace already carries RAG guidance around chunking, embeddings, "
            "retrieval, and a classic index-retrieve-generate loop."
        ),
        keywords=("rag", "retrieval", "embedding", "chunking", "vector", "langchain"),
    ),
    KnowledgeCard(
        id="mcp-server",
        title="Local RAG MCP entry",
        source=".mcp.json",
        snippet=(
            "A local MCP server named local-rag is configured via npx, which hints "
            "that the workspace expects document-grounded assistance."
        ),
        keywords=("mcp", "local-rag", "docs", "server", "npx"),
    ),
    KnowledgeCard(
        id="frontend-plan",
        title="Frontend recommendation",
        source="frontend/README.md",
        snippet=(
            "Next.js is the better fit here because the current backend is missing "
            "and the frontend benefits from API routes, monitoring pages, and "
            "future streaming."
        ),
        keywords=("frontend", "next", "react", "monitor", "api", "ui", "chatbot"),
    ),
)


metrics = ServiceMetrics()


def iso_now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def tokenize(value: str) -> list[str]:
    cleaned = "".join(character if character.isalnum() or character.isspace() else " " for character in value.lower())
    return [part for part in cleaned.split() if part]


def score_card(query: str, card: KnowledgeCard) -> float:
    query_terms = tokenize(query)
    haystack = tokenize(" ".join((card.title, card.snippet, *card.keywords)))

    if not query_terms:
        return 0.0

    matches = sum(1 for term in query_terms if term in haystack)
    return matches / len(query_terms)


def select_retrievals(query: str) -> list[RetrievalChunk]:
    ranked = [
        (card, score_card(query, card))
        for card in KNOWLEDGE_BASE
    ]
    ranked = [item for item in ranked if item[1] > 0]
    ranked.sort(key=lambda item: item[1], reverse=True)

    return [
        RetrievalChunk(
            id=card.id,
            title=card.title,
            source=card.source,
            snippet=card.snippet,
            score=score,
        )
        for card, score in ranked[:3]
    ]


def estimate_tokens(messages: list[ChatMessage], answer: str) -> TokenUsage:
    prompt_characters = sum(len(message.content) for message in messages)
    completion_characters = len(answer)
    prompt_tokens = max(32, round(prompt_characters / 4))
    completion_tokens = max(48, round(completion_characters / 4))

    return TokenUsage(
        promptTokens=prompt_tokens,
        completionTokens=completion_tokens,
        totalTokens=prompt_tokens + completion_tokens,
    )


def build_answer(query: str, retrievals: list[RetrievalChunk]) -> str:
    if not retrievals:
        return " ".join(
            [
                "The backend is running, but there is no real retrieval pipeline yet.",
                "I would keep the contract focused on assistant text, retrieval metadata, and health telemetry.",
                "That lets us replace this starter logic with a true RAG chain later without changing the frontend shape.",
            ]
        )

    source_summary = ", ".join(
        f"{retrieval.title} ({retrieval.source})" for retrieval in retrievals
    )
    return " ".join(
        [
            f'For "{query}", the strongest signals in this repo point to {source_summary}.',
            "Right now the service is a FastAPI starter backend that mirrors the frontend contract.",
            "It is ready for a real retriever and model call when you want to add LangChain or another RAG stack.",
        ]
    )


def build_chat_response(request: ChatRequest) -> ChatResponse:
    latest_user_message = next(
        (message for message in reversed(request.messages) if message.role == "user"),
        None,
    )
    query = latest_user_message.content if latest_user_message else "Tell me about this repository."
    retrievals = select_retrievals(query)
    answer = build_answer(query, retrievals)
    usage = estimate_tokens(request.messages, answer)
    latency_ms = 140 + len(query) * 5 + len(retrievals) * 30

    non_system_messages = sum(1 for message in request.messages if message.role != "system")
    metrics.record(
        message_count=non_system_messages,
        latency_ms=latency_ms,
        retrieval_count=len(retrievals),
    )

    return ChatResponse(
        conversationId=str(uuid4()),
        message=ChatMessage(
            id=str(uuid4()),
            role="assistant",
            content=answer,
            createdAt=iso_now(),
        ),
        retrievals=retrievals,
        telemetry=ChatTelemetry(
            mode="proxy",
            model="fastapi-rag-starter",
            latencyMs=latency_ms,
            retrievalCount=len(retrievals),
        ),
        usage=usage,
    )


def build_health_snapshot() -> HealthSnapshot:
    stats = metrics.snapshot()
    status = "healthy" if stats.average_latency_ms < 1200 else "degraded"

    return HealthSnapshot(
        status=status,
        mode="proxy",
        checkedAt=iso_now(),
        latencyMs=max(stats.average_latency_ms, 85),
        service="fastapi-chat-service",
        details=[
            "FastAPI service is responding.",
            "POST /chat currently uses starter retrieval logic backed by local knowledge cards.",
            "GET /health exposes in-memory session metrics that the frontend monitor can render.",
        ],
        stats=stats,
    )

