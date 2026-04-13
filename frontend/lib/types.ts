export type ChatRole = "system" | "user" | "assistant";

// Legacy types kept for notebook.ts / mock-rag.ts compatibility
export type DocumentKind = "pdf" | "csv" | "image" | "text";
export interface TableSlice { headers: string[]; rows: string[][]; }
export interface WorkspaceSource {
  id: string; documentId: string; title: string; text: string;
  type: DocumentKind; source: string; table?: TableSlice;
}
export interface WorkspaceDocument {
  id: string; fileName: string; mimeType: string; size: number;
  typeLabel: DocumentKind; status: string; summary: string;
  preview: { type: string; src?: string; text?: string; headers?: string[]; rows?: string[][] };
  raw: { text?: string; headers?: string[]; rows?: string[][]; dimensions?: { width: number; height: number } };
}
export type Intent = "sql" | "policy" | "complaint" | "mixed";

export interface ChatMessage {
  id: string;
  role: ChatRole;
  content: string;
  createdAt: string;
  intent?: Intent;
}

export interface StepInfo {
  tool: string;
  input: string;
  output: string;
}

export interface RetrievalChunk {
  id: string;
  title: string;
  snippet: string;
  source: string;
  score: number;
}

export interface ChatTelemetry {
  mode: "mock" | "proxy";
  model: string;
  latencyMs: number;
  retrievalCount: number;
  provider?: "backend" | "mock";
  route?: "backend" | "local-mock";
  intent?: Intent;
}

export interface TokenUsage {
  promptTokens: number;
  completionTokens: number;
  totalTokens: number;
}

export interface ChatApiResponse {
  conversationId: string;
  message: ChatMessage;
  retrievals: RetrievalChunk[];
  telemetry: ChatTelemetry;
  usage: TokenUsage;
  steps?: StepInfo[];
  intent?: Intent;
}

export interface ChatRequest {
  messages: ChatMessage[];
  sessionId?: string;
  customerCode?: string;
}

export interface HealthSnapshot {
  status: "healthy" | "degraded" | "offline";
  mode: "mock" | "proxy";
  checkedAt: string;
  latencyMs: number;
  service: string;
  details: string[];
  stats: {
    activeConversations: number;
    totalMessages: number;
    averageLatencyMs: number;
    retrievalHitRate: number;
  };
}
