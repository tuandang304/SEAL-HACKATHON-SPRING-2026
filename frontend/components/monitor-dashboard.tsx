"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import type { HealthSnapshot } from "@/lib/types";

export function MonitorDashboard() {
  const [health, setHealth] = useState<HealthSnapshot | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let isMounted = true;

    async function loadHealth() {
      try {
        const response = await fetch("/api/health", { cache: "no-store" });
        if (!response.ok) throw new Error(`Status ${response.status}`);
        const data = (await response.json()) as HealthSnapshot;
        if (isMounted) { setHealth(data); setError(null); }
      } catch (err) {
        if (isMounted) {
          setError(err instanceof Error ? err.message : "Health check thất bại.");
        }
      }
    }

    void loadHealth();
    const timer = window.setInterval(() => void loadHealth(), 15000);
    return () => { isMounted = false; window.clearInterval(timer); };
  }, []);

  const statusColor =
    health?.status === "healthy"
      ? "var(--accent)"
      : health?.status === "degraded"
        ? "var(--accent-warm)"
        : "var(--danger)";

  return (
    <section className="monitor-page">
      <div className="hero-card">
        <div>
          <p className="eyebrow">MuaHo Logistics — Operations</p>
          <h1>System Monitor</h1>
          <p className="lede">
            Trạng thái backend AI Agent, kết nối database và các thông số vận hành.
            Tự động cập nhật mỗi 15 giây.
          </p>
        </div>
      </div>

      {error && <p className="error-text">{error}</p>}

      <div className="workspace-grid single-column">

        {/* Service health */}
        <div className="panel">
          <div className="panel-header">
            <div>
              <p className="eyebrow">Health</p>
              <h2>Trạng thái dịch vụ</h2>
            </div>
            <span className="status-pill" style={{ color: statusColor, borderColor: statusColor }}>
              {health?.status ?? "Đang kiểm tra"}
            </span>
          </div>

          <div className="stats-grid wide">
            {[
              { label: "Service",   value: health?.service ?? "—" },
              { label: "Mode",      value: health?.mode ?? "—" },
              { label: "Latency",   value: health ? `${health.latencyMs} ms` : "—" },
              { label: "Checked at", value: health ? new Date(health.checkedAt).toLocaleTimeString("vi-VN") : "—" },
            ].map((item) => (
              <article className="stat-card" key={item.label}>
                <p className="stat-label">{item.label}</p>
                <p className="stat-value small">{item.value}</p>
              </article>
            ))}
          </div>
        </div>

        {/* Operational stats */}
        <div className="panel">
          <div className="panel-header">
            <div>
              <p className="eyebrow">Metrics</p>
              <h2>Số liệu vận hành</h2>
            </div>
          </div>

          <div className="stats-grid wide">
            {[
              { label: "Active sessions (1h)", value: String(health?.stats.activeConversations ?? "—") },
              { label: "Total messages",       value: String(health?.stats.totalMessages ?? "—") },
              { label: "Avg latency",          value: health ? `${health.stats.averageLatencyMs} ms` : "—" },
              { label: "Retrieval hit rate",   value: health ? `${health.stats.retrievalHitRate}%` : "—" },
            ].map((item) => (
              <article className="stat-card" key={item.label}>
                <p className="stat-label">{item.label}</p>
                <p className="stat-value small">{item.value}</p>
              </article>
            ))}
          </div>
        </div>

        {/* Stack info */}
        <div className="panel">
          <div className="panel-header">
            <div>
              <p className="eyebrow">Stack</p>
              <h2>Thông tin hệ thống</h2>
            </div>
            <Link className="inline-link" href="/">← Về chat</Link>
          </div>

          <div className="detail-list">
            {(health?.details ?? ["Đang tải..."]).map((detail) => (
              <article className="detail-card" key={detail}>
                <p>{detail}</p>
              </article>
            ))}
          </div>
        </div>

      </div>
    </section>
  );
}
