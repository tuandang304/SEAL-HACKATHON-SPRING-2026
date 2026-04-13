"use client";

import Link from "next/link";
import {
  type FormEvent,
  type KeyboardEvent,
  startTransition,
  useEffect,
  useRef,
  useState,
} from "react";
import { createId } from "@/lib/id";
import type { ChatApiResponse, ChatMessage, Intent, StepInfo } from "@/lib/types";

// ── Constants ─────────────────────────────────────────────────────────────────

const STARTER_PROMPTS = [
  "Trạng thái đơn hàng ORD0002216?",
  "Chính sách bồi thường hàng hỏng?",
  "Danh sách khách hàng VIP",
  "Phí vận chuyển tuyến HN - Seoul?",
  "Đơn hàng nào đang bị trễ hạn?",
];

const INTENT_CONFIG: Record<Intent, { label: string; color: string; border: string }> = {
  sql:       { label: "Truy vấn DB",  color: "rgba(93, 228, 199, 0.15)",  border: "rgba(93, 228, 199, 0.5)"  },
  policy:    { label: "Chính sách",   color: "rgba(138, 180, 248, 0.15)", border: "rgba(138, 180, 248, 0.5)" },
  complaint: { label: "Khiếu nại",    color: "rgba(255, 143, 112, 0.15)", border: "rgba(255, 143, 112, 0.5)" },
  mixed:     { label: "Hỗn hợp",      color: "rgba(196, 181, 253, 0.15)", border: "rgba(196, 181, 253, 0.5)" },
};

const TOOL_LABELS: Record<string, string> = {
  sql_query_tool:          "Truy vấn cơ sở dữ liệu",
  policy_search_tool:      "Tìm kiếm chính sách",
  complaint_escalate_tool: "Phân tích khiếu nại",
};

// ── Helpers ───────────────────────────────────────────────────────────────────

function createWelcomeMessage(): ChatMessage {
  return {
    id: "assistant-welcome",
    role: "assistant",
    content:
      "Xin chào! Tôi là trợ lý AI của MuaHo Logistics.\n\n" +
      "Tôi có thể giúp bạn:\n" +
      "• Tra cứu trạng thái đơn hàng, thông tin khách hàng\n" +
      "• Giải đáp chính sách vận chuyển, bồi thường, bảo hiểm\n" +
      "• Xử lý và phân loại khiếu nại theo SLA\n\n" +
      "Bạn cần hỗ trợ gì?",
    createdAt: new Date().toISOString(),
  };
}

function formatTime(value: string) {
  return new Intl.DateTimeFormat([], { hour: "2-digit", minute: "2-digit" }).format(
    new Date(value),
  );
}

// ── Intent Badge ─────────────────────────────────────────────────────────────

function IntentBadge({ intent }: { intent: Intent }) {
  const cfg = INTENT_CONFIG[intent];
  return (
    <span
      style={{
        display: "inline-block",
        padding: "2px 10px",
        borderRadius: "999px",
        border: `1px solid ${cfg.border}`,
        background: cfg.color,
        fontSize: "0.7rem",
        letterSpacing: "0.1em",
        textTransform: "uppercase",
        color: "var(--text)",
      }}
    >
      {cfg.label}
    </span>
  );
}

// ── Tool Step Card ────────────────────────────────────────────────────────────

function ToolStepCard({ step, index }: { step: StepInfo; index: number }) {
  const [open, setOpen] = useState(false);
  const label = TOOL_LABELS[step.tool] ?? step.tool;

  return (
    <div
      style={{
        border: "1px solid rgba(255,255,255,0.08)",
        borderRadius: "var(--radius-sm)",
        background: "var(--bg-soft)",
        overflow: "hidden",
      }}
    >
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        style={{
          width: "100%",
          padding: "12px 14px",
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          gap: "10px",
          background: "transparent",
          border: 0,
          color: "var(--text)",
          cursor: "pointer",
          textAlign: "left",
        }}
      >
        <span style={{ fontWeight: 700, fontSize: "0.85rem" }}>
          {index + 1}. {label}
        </span>
        <span style={{ color: "var(--text-muted)", fontSize: "0.8rem" }}>
          {open ? "▲" : "▼"}
        </span>
      </button>

      {open && (
        <div style={{ padding: "0 14px 14px", display: "grid", gap: "10px" }}>
          {step.input && (
            <div>
              <p
                style={{
                  margin: "0 0 4px",
                  fontSize: "0.72rem",
                  textTransform: "uppercase",
                  letterSpacing: "0.12em",
                  color: "var(--text-muted)",
                }}
              >
                Input
              </p>
              <pre
                style={{
                  margin: 0,
                  padding: "10px",
                  borderRadius: "var(--radius-sm)",
                  background: "rgba(0,0,0,0.28)",
                  fontSize: "0.8rem",
                  whiteSpace: "pre-wrap",
                  wordBreak: "break-all",
                  color: "var(--text-muted)",
                }}
              >
                {typeof step.input === "string"
                  ? step.input
                  : JSON.stringify(step.input, null, 2)}
              </pre>
            </div>
          )}

          {step.output && (
            <div>
              <p
                style={{
                  margin: "0 0 4px",
                  fontSize: "0.72rem",
                  textTransform: "uppercase",
                  letterSpacing: "0.12em",
                  color: "var(--text-muted)",
                }}
              >
                Output
              </p>
              <pre
                style={{
                  margin: 0,
                  padding: "10px",
                  borderRadius: "var(--radius-sm)",
                  background: "rgba(0,0,0,0.28)",
                  fontSize: "0.8rem",
                  whiteSpace: "pre-wrap",
                  wordBreak: "break-all",
                  color: "var(--text)",
                  maxHeight: "200px",
                  overflowY: "auto",
                }}
              >
                {step.output}
              </pre>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

// ── Main Component ────────────────────────────────────────────────────────────

export function ChatShell() {
  const [messages, setMessages] = useState<ChatMessage[]>(() => [createWelcomeMessage()]);
  const [input, setInput] = useState("");
  const [customerCode, setCustomerCode] = useState("");
  const [isSending, setIsSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [lastResponse, setLastResponse] = useState<ChatApiResponse | null>(null);
  const sessionId = useRef<string>(createId("session"));
  const messageListRef = useRef<HTMLDivElement>(null);

  // Auto-scroll to bottom when new messages arrive
  useEffect(() => {
    const el = messageListRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [messages]);

  async function sendMessage(content: string) {
    const trimmed = content.trim();
    if (!trimmed || isSending) return;

    const userMessage: ChatMessage = {
      id: createId("message"),
      role: "user",
      content: trimmed,
      createdAt: new Date().toISOString(),
    };

    const nextMessages = [...messages, userMessage];
    setMessages(nextMessages);
    setInput("");
    setError(null);
    setIsSending(true);

    try {
      const response = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          messages: nextMessages,
          sessionId: sessionId.current,
          customerCode: customerCode.trim() || undefined,
        }),
      });

      if (!response.ok) {
        throw new Error(`Lỗi ${response.status}`);
      }

      const data = (await response.json()) as ChatApiResponse;

      startTransition(() => {
        setMessages((current) => [...current, data.message]);
        setLastResponse(data);
      });
    } catch (err) {
      setError(
        err instanceof Error
          ? `Không thể kết nối backend: ${err.message}`
          : "Lỗi không xác định.",
      );
    } finally {
      setIsSending(false);
    }
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void sendMessage(input);
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      void sendMessage(input);
    }
  }

  function clearChat() {
    setMessages([createWelcomeMessage()]);
    setLastResponse(null);
    setError(null);
    sessionId.current = createId("session");
  }

  const currentSteps = lastResponse?.steps ?? [];
  const currentIntent = lastResponse?.intent;

  return (
    <section className="chat-page">
      {/* Hero */}
      <div className="hero-card">
        <div>
          <p className="eyebrow">MuaHo Logistics — AI Support</p>
          <h1>Trợ lý hỗ trợ khách hàng</h1>
          <p className="lede">
            Tra cứu đơn hàng, giải đáp chính sách và xử lý khiếu nại tự động với AI.
            Router tự động phân loại câu hỏi và chọn đúng công cụ cần thiết.
          </p>
        </div>

        <div className="hero-actions">
          {STARTER_PROMPTS.map((prompt) => (
            <button
              key={prompt}
              className="ghost-chip"
              type="button"
              onClick={() => void sendMessage(prompt)}
              disabled={isSending}
            >
              {prompt}
            </button>
          ))}
        </div>
      </div>

      {/* Main layout */}
      <div className="workspace-grid">
        {/* Left — chat */}
        <section className="panel chat-panel">
          <div className="panel-header">
            <div>
              <p className="eyebrow">Hội thoại</p>
              <h2>Chat với AI Agent</h2>
            </div>

            <div className="panel-actions">
              {currentIntent && <IntentBadge intent={currentIntent} />}
              <span className="status-pill">{isSending ? "Đang xử lý..." : "Sẵn sàng"}</span>
              <button className="ghost-chip" type="button" onClick={clearChat}>
                Xoá chat
              </button>
            </div>
          </div>

          {/* Customer code field */}
          <div
            style={{
              display: "flex",
              gap: "10px",
              alignItems: "center",
              marginBottom: "16px",
              padding: "12px 16px",
              border: "1px solid rgba(255,255,255,0.08)",
              borderRadius: "var(--radius-sm)",
              background: "var(--bg-soft)",
            }}
          >
            <label
              htmlFor="customer-code"
              style={{
                fontSize: "0.8rem",
                color: "var(--text-muted)",
                whiteSpace: "nowrap",
                textTransform: "uppercase",
                letterSpacing: "0.1em",
              }}
            >
              Mã KH (tùy chọn):
            </label>
            <input
              id="customer-code"
              type="text"
              placeholder="VD: KH00199"
              value={customerCode}
              onChange={(e) => setCustomerCode(e.target.value)}
              style={{
                flex: 1,
                padding: "8px 12px",
                border: "1px solid rgba(255,255,255,0.1)",
                borderRadius: "var(--radius-sm)",
                background: "rgba(3,8,16,0.44)",
                color: "var(--text)",
                fontSize: "0.9rem",
              }}
            />
          </div>

          {/* Messages */}
          <div className="message-list" ref={messageListRef}>
            {messages.map((message) => (
              <article className={`message-card ${message.role}`} key={message.id}>
                <div className="message-card-header">
                  <div style={{ display: "flex", gap: "8px", alignItems: "center" }}>
                    <p className="message-role">
                      {message.role === "user" ? "Bạn" : "AI Agent"}
                    </p>
                    {message.intent && <IntentBadge intent={message.intent} />}
                  </div>
                  <span className="message-time" suppressHydrationWarning>
                    {formatTime(message.createdAt)}
                  </span>
                </div>
                <p className="message-content">{message.content}</p>
              </article>
            ))}

            {isSending && (
              <article className="message-card assistant">
                <div className="message-card-header">
                  <p className="message-role">AI Agent</p>
                </div>
                <p className="message-content" style={{ color: "var(--text-muted)" }}>
                  Đang suy luận và truy vấn dữ liệu...
                </p>
              </article>
            )}
          </div>

          {/* Composer */}
          <form className="composer" onSubmit={handleSubmit}>
            <label className="sr-only" htmlFor="chat-input">
              Câu hỏi
            </label>
            <textarea
              id="chat-input"
              name="prompt"
              placeholder="Nhập câu hỏi... (Enter để gửi, Shift+Enter để xuống dòng)"
              rows={3}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={handleKeyDown}
            />
            <div className="composer-row">
              <p className="hint">
                Session: <code style={{ fontSize: "0.78rem" }}>{sessionId.current.slice(-8)}</code>
                {" · "}
                {messages.filter((m) => m.role !== "system").length} tin nhắn
              </p>
              <button className="primary-button" disabled={isSending} type="submit">
                {isSending ? "Đang gửi..." : "Gửi"}
              </button>
            </div>
          </form>

          {error && <p className="error-text" style={{ marginTop: "12px" }}>{error}</p>}
        </section>

        {/* Right — tool traces + telemetry */}
        <div className="workspace-stack">
          <aside className="panel insights-panel">
            <div className="panel-header">
              <div>
                <p className="eyebrow">Agent Traces</p>
                <h2>Công cụ đã dùng</h2>
              </div>
              <Link className="inline-link" href="/monitor">
                Monitor →
              </Link>
            </div>

            {currentSteps.length > 0 ? (
              <div style={{ display: "grid", gap: "10px" }}>
                {currentSteps.map((step, i) => (
                  <ToolStepCard key={i} step={step} index={i} />
                ))}
              </div>
            ) : (
              <p className="empty-state">
                Tool traces sẽ hiển thị ở đây sau khi AI Agent trả lời.
              </p>
            )}
          </aside>

          {/* Telemetry stats */}
          <aside className="panel">
            <div className="panel-header compact">
              <div>
                <p className="eyebrow">Telemetry</p>
                <h2>Thông tin phản hồi</h2>
              </div>
            </div>

            <div className="stats-grid">
              {[
                { label: "Intent",    value: currentIntent ? INTENT_CONFIG[currentIntent].label : "—" },
                { label: "Tools",     value: String(currentSteps.length) },
                { label: "Latency",   value: lastResponse ? `${lastResponse.telemetry.latencyMs}ms` : "—" },
                { label: "Provider",  value: lastResponse?.telemetry.provider ?? "—" },
              ].map((item) => (
                <article className="stat-card" key={item.label}>
                  <p className="stat-label">{item.label}</p>
                  <p className="stat-value small">{item.value}</p>
                </article>
              ))}
            </div>
          </aside>
        </div>
      </div>
    </section>
  );
}
