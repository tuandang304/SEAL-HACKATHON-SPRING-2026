import { NextRequest, NextResponse } from "next/server";
import { createId } from "@/lib/id";
import type { ChatRequest, ChatApiResponse, StepInfo } from "@/lib/types";

export const runtime = "nodejs";

function isChatRequest(value: unknown): value is ChatRequest {
  if (!value || typeof value !== "object") return false;
  return Array.isArray((value as Partial<ChatRequest>).messages);
}

function getLastUserMessage(payload: ChatRequest): string {
  return (
    [...payload.messages].reverse().find((m) => m.role === "user")?.content ?? ""
  );
}

function buildMockFallback(question: string): ChatApiResponse {
  return {
    conversationId: createId("conversation"),
    message: {
      id: createId("message"),
      role: "assistant",
      content:
        "Xin lỗi, không thể kết nối đến hệ thống AI. Vui lòng đảm bảo backend đang chạy tại localhost:8000 và thử lại.",
      createdAt: new Date().toISOString(),
    },
    retrievals: [],
    telemetry: {
      mode: "mock",
      model: "mock-fallback",
      latencyMs: 0,
      retrievalCount: 0,
      provider: "mock",
      route: "local-mock",
    },
    usage: { promptTokens: 0, completionTokens: 0, totalTokens: 0 },
    steps: [],
    intent: "mixed",
  };
}

export async function POST(request: NextRequest) {
  const payload = await request.json().catch(() => null);

  if (!isChatRequest(payload)) {
    return NextResponse.json(
      { error: "Request body must contain a messages array." },
      { status: 400 },
    );
  }

  const backendUrl = process.env.CHAT_BACKEND_URL;
  if (!backendUrl) {
    return NextResponse.json(buildMockFallback(""));
  }

  const startedAt = Date.now();
  const message = getLastUserMessage(payload);

  try {
    const upstream = await fetch(backendUrl, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        message,
        session_id: payload.sessionId ?? undefined,
        customer_code: payload.customerCode ?? undefined,
      }),
      cache: "no-store",
    });

    if (!upstream.ok) {
      return NextResponse.json(buildMockFallback(message));
    }

    const data = (await upstream.json()) as {
      session_id: string;
      answer: string;
      intent: "sql" | "policy" | "complaint" | "mixed";
      steps: StepInfo[];
      created_at: string;
      error?: string | null;
    };

    // Map steps → retrievals so the grounding panel populates
    const retrievals = (data.steps ?? []).map((step) => ({
      id: createId("retrieval"),
      title: step.tool,
      snippet: step.output.slice(0, 280),
      source: typeof step.input === "string"
        ? step.input.slice(0, 120)
        : JSON.stringify(step.input).slice(0, 120),
      score: 1.0,
    }));

    const response: ChatApiResponse = {
      conversationId: data.session_id,
      message: {
        id: createId("message"),
        role: "assistant",
        content: data.answer,
        createdAt: data.created_at ?? new Date().toISOString(),
        intent: data.intent,
      },
      retrievals,
      telemetry: {
        mode: "proxy",
        model: "Qwen3-32B",
        latencyMs: Date.now() - startedAt,
        retrievalCount: retrievals.length,
        provider: "backend",
        route: "backend",
        intent: data.intent,
      },
      usage: { promptTokens: 0, completionTokens: 0, totalTokens: 0 },
      steps: data.steps ?? [],
      intent: data.intent,
    };

    return NextResponse.json(response);
  } catch {
    return NextResponse.json(buildMockFallback(message));
  }
}
