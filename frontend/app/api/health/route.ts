import { NextResponse } from "next/server";
import type { HealthSnapshot } from "@/lib/types";

export const runtime = "nodejs";

function offlineSnapshot(): HealthSnapshot {
  return {
    status: "offline",
    mode: "mock",
    checkedAt: new Date().toISOString(),
    latencyMs: 0,
    service: "MuaHo AI Agent",
    details: ["Backend không phản hồi. Đảm bảo backend đang chạy tại localhost:8000."],
    stats: { activeConversations: 0, totalMessages: 0, averageLatencyMs: 0, retrievalHitRate: 0 },
  };
}

export async function GET() {
  const healthUrl = process.env.CHAT_HEALTH_URL;

  if (!healthUrl) {
    return NextResponse.json(offlineSnapshot());
  }

  const startedAt = Date.now();

  try {
    const upstream = await fetch(healthUrl, { method: "GET", cache: "no-store" });

    if (!upstream.ok) {
      return NextResponse.json(offlineSnapshot());
    }

    const data = (await upstream.json()) as {
      status: string;
      db: string;
      timestamp: string;
      service?: string;
      stats?: {
        totalMessages?: number;
        activeConversations?: number;
        averageLatencyMs?: number;
      };
    };

    const latencyMs = Date.now() - startedAt;
    const isOk = data.status === "ok";

    const snapshot: HealthSnapshot = {
      status: isOk ? "healthy" : "degraded",
      mode: "proxy",
      checkedAt: data.timestamp ?? new Date().toISOString(),
      latencyMs,
      service: data.service ?? "MuaHo AI Agent",
      details: [
        `Database: ${data.db ?? "unknown"}`,
        `Backend latency: ${latencyMs}ms`,
        `Router: gemma-4-26B-A4B-it`,
        `Agent: Qwen3-32B`,
        `Embedding: Vietnamese_Embedding (1024 dims)`,
        `Reranker: bge-reranker-v2-m3`,
      ],
      stats: {
        activeConversations: data.stats?.activeConversations ?? 0,
        totalMessages: data.stats?.totalMessages ?? 0,
        averageLatencyMs: data.stats?.averageLatencyMs ?? latencyMs,
        retrievalHitRate: 0,
      },
    };

    return NextResponse.json(snapshot);
  } catch {
    return NextResponse.json(offlineSnapshot());
  }
}
