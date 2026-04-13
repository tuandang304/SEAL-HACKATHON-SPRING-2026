import type {
  ChatApiResponse,
  ChatMessage,
  ChatRequest,
  HealthSnapshot,
  RetrievalChunk,
} from "@/lib/types";
import { createId } from "@/lib/id";
import { buildRetrievalsFromSources, buildUploadedAnswer } from "@/lib/notebook";
import {
  buildCostSnapshot,
  estimateExternalCost,
  estimateInternalCost,
  type CostConfig,
} from "@/lib/cost";

type ResponseMode = "mock" | "proxy";

type ResponseOptions = {
  mode?: ResponseMode;
  model?: string;
  costConfig?: CostConfig;
};

type KnowledgeCard = {
  id: string;
  title: string;
  source: string;
  snippet: string;
  keywords: string[];
};

const knowledgeBase: KnowledgeCard[] = [
  {
    id: "repo-structure",
    title: "Repo scaffolding status",
    source: "CLAUDE.md",
    snippet:
      "The Python repository is still a scaffold with uv, a tiny main.py entry point, and empty src/tests packages.",
    keywords: ["repo", "structure", "python", "main", "src", "tests", "status"],
  },
  {
    id: "rag-direction",
    title: "RAG direction",
    source: ".agents/skills/langchain-rag/SKILL.md",
    snippet:
      "The workspace already carries RAG guidance around chunking, embeddings, retrieval, and a classic index-retrieve-generate loop.",
    keywords: ["rag", "retrieval", "embedding", "chunking", "vector", "langchain"],
  },
  {
    id: "mcp-server",
    title: "Local RAG MCP entry",
    source: ".mcp.json",
    snippet:
      "A local MCP server named local-rag is configured via npx, which hints that the workspace expects document-grounded assistance.",
    keywords: ["mcp", "local-rag", "docs", "server", "npx"],
  },
  {
    id: "frontend-plan",
    title: "Frontend recommendation",
    source: "frontend/README.md",
    snippet:
      "Next.js is the better fit here because the current backend is missing and the frontend benefits from API routes, monitoring pages, and future streaming.",
    keywords: ["frontend", "next", "react", "monitor", "api", "ui", "chatbot"],
  },
];

function tokenize(value: string) {
  return value
    .toLowerCase()
    .replace(/[^a-z0-9\s]/g, " ")
    .split(/\s+/)
    .filter(Boolean);
}

function scoreCard(query: string, card: KnowledgeCard) {
  const queryTerms = tokenize(query);
  const haystack = tokenize([card.title, card.snippet, ...card.keywords].join(" "));

  const matches = queryTerms.reduce((count, term) => {
    return count + (haystack.includes(term) ? 1 : 0);
  }, 0);

  if (!queryTerms.length) {
    return 0;
  }

  return matches / queryTerms.length;
}

function selectRetrievals(query: string): RetrievalChunk[] {
  const ranked = knowledgeBase
    .map((card) => ({
      card,
      score: scoreCard(query, card),
    }))
    .filter((item) => item.score > 0)
    .sort((left, right) => right.score - left.score)
    .slice(0, 3);

  return ranked.map(({ card, score }) => ({
    id: card.id,
    title: card.title,
    source: card.source,
    snippet: card.snippet,
    score,
  }));
}

function estimateTokens(messages: ChatMessage[], answer: string) {
  const promptCharacters = messages.reduce(
    (count, message) => count + message.content.length,
    0,
  );
  const completionCharacters = answer.length;

  const promptTokens = Math.max(32, Math.round(promptCharacters / 4));
  const completionTokens = Math.max(48, Math.round(completionCharacters / 4));

  return {
    promptTokens,
    completionTokens,
    totalTokens: promptTokens + completionTokens,
  };
}

function buildAnswer(query: string, retrievals: RetrievalChunk[]) {
  if (!retrievals.length) {
    return [
      "The repo is still in a starter state, so there is not much live application logic to cite yet.",
      "I would keep the frontend focused on three stable seams: chat messages, retrieval metadata, and service health.",
      "Once the backend exists, we can swap the mock layer for a real endpoint without changing the UI contract.",
    ].join(" ");
  }

  const sourceSummary = retrievals
    .map((item) => `${item.title} (${item.source})`)
    .join(", ");

  return [
    `For "${query}", the strongest signals in this repo point to ${sourceSummary}.`,
    "Right now the application code is mostly scaffolding, so the frontend should establish the chat experience and a stable API contract first.",
    "That is why this starter UI returns an answer, exposes retrieval cards, and keeps a monitor surface ready for a future RAG backend.",
  ].join(" ");
}

export function buildChatResponse(
  payload: ChatRequest,
  options: ResponseOptions = {},
): ChatApiResponse {
  const { messages } = payload;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const documents: any[] = [];
  const selectedSourceId = null;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const sources: any[] = [];
  const latestUserMessage = [...messages]
    .reverse()
    .find((message) => message.role === "user");
  const query = latestUserMessage?.content ?? "Tell me about this repository.";
  const retrievals = sources.length
    ? buildRetrievalsFromSources(query, sources, selectedSourceId)
    : selectRetrievals(query);
  const answer = sources.length
    ? buildUploadedAnswer(query, retrievals, documents)
    : buildAnswer(query, retrievals);
  const usage = estimateTokens(messages, answer);
  const latencyMs = 180 + query.length * 6 + retrievals.length * 35;
  const mode = options.mode ?? "mock";
  const model =
    options.model ?? (mode === "proxy" ? "external-backend" : "mock-rag-simulator");
  const costConfig = options.costConfig;
  const costSnapshot = buildCostSnapshot(costConfig);
  const estimatedInternalCostUsd = estimateInternalCost(usage, costConfig);
  const estimatedExternalCostUsd = estimateExternalCost(
    usage,
    costConfig?.preferredExternalModel ?? "gpt-5.2",
    costConfig,
  );

  return {
    conversationId: createId("conversation"),
    message: {
      id: createId("message"),
      role: "assistant",
      content: answer,
      createdAt: new Date().toISOString(),
    },
    retrievals,
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    telemetry: {
      mode,
      model,
      latencyMs,
      retrievalCount: retrievals.length,
      provider: mode === "proxy" ? "backend" as const : "mock" as const,
      route: mode === "proxy" ? "backend" as const : "local-mock" as const,
    },
    usage,
  };
}

export function buildHealthSnapshot(_costConfig?: CostConfig): HealthSnapshot {
  const proxyEnabled = Boolean(
    process.env.CHAT_BACKEND_URL || process.env.CHAT_HEALTH_URL,
  );

  return {
    status: proxyEnabled ? "degraded" : "healthy",
    mode: proxyEnabled ? "proxy" : "mock",
    checkedAt: new Date().toISOString(),
    latencyMs: proxyEnabled ? 240 : 92,
    service: "MuaHo AI Agent",
    details: [
      "MuaHo AI Agent is operational.",
      proxyEnabled
        ? "Backend endpoint configured."
        : "Running in mock mode.",
    ],
    stats: {
      activeConversations: 0,
      totalMessages: 0,
      averageLatencyMs: proxyEnabled ? 256 : 108,
      retrievalHitRate: 0,
    },
  };
}
