"""
FastAPI chat endpoints cho AI Agent.

Endpoints:
  POST /chat          — gửi câu hỏi, nhận trả lời
  GET  /chat/history  — lịch sử hội thoại theo session
  GET  /health        — kiểm tra trạng thái
"""

import uuid
import logging
from datetime import datetime
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .agent import run_agent
from ..ingestion.db import get_connection

log = logging.getLogger(__name__)

router = APIRouter(prefix="/chat", tags=["chat"])


# ── Schemas ───────────────────────────────────────────────────────────────────

class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    session_id: str | None = Field(None, description="UUID phiên hội thoại")
    customer_code: str | None = Field(None, description="Mã khách hàng (tùy chọn)")


class StepInfo(BaseModel):
    tool: str
    input: str
    output: str


class ChatResponse(BaseModel):
    session_id: str
    answer: str
    intent: str
    steps: list[StepInfo]
    created_at: str


class HistoryItem(BaseModel):
    type: str       # "question" | "answer"
    content: str
    created_at: str


class HistoryResponse(BaseModel):
    session_id: str
    messages: list[HistoryItem]


# ── Helpers ───────────────────────────────────────────────────────────────────

def _save_chat(session_id: str, customer_code: str | None,
               question: str, answer: str, order_code: str | None = None) -> None:
    """Lưu câu hỏi và trả lời vào chat_record_v2."""
    try:
        conn = get_connection()
        now = datetime.utcnow()
        rows = [
            (session_id, customer_code, order_code, "question", question, now),
            (session_id, customer_code, order_code, "answer",   answer,   now),
        ]
        with conn.cursor() as cur:
            cur.executemany(
                """INSERT INTO chat_record_v2
                   (id, customer_code, order_code, type, content, created_at)
                   VALUES (%s, %s, %s, %s, %s, %s)""",
                rows,
            )
        conn.commit()
        conn.close()
    except Exception as e:
        log.warning(f"Cannot save chat record: {e}")


def _extract_order_code(text: str) -> str | None:
    """Trích mã đơn hàng ORD... từ text nếu có."""
    import re
    m = re.search(r"\b(ORD\d+)\b", text, re.IGNORECASE)
    return m.group(1).upper() if m else None


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.post("", response_model=ChatResponse)
async def chat(req: ChatRequest):
    """Gửi câu hỏi đến AI Agent và nhận trả lời."""
    session_id = req.session_id or str(uuid.uuid4())

    # Nếu có customer_code, bổ sung context vào query
    query = req.message
    if req.customer_code:
        query = f"[Khách hàng: {req.customer_code}] {req.message}"

    result = run_agent(query, session_id=session_id)

    if result["error"]:
        log.warning(f"Agent returned error for session {session_id}: {result['error']}")

    # Lưu lịch sử
    order_code = _extract_order_code(req.message) or _extract_order_code(result["answer"])
    _save_chat(session_id, req.customer_code, req.message, result["answer"], order_code)

    return ChatResponse(
        session_id=session_id,
        answer=result["answer"],
        intent=result["intent"],
        steps=[StepInfo(**s) for s in result["steps"]],
        created_at=datetime.utcnow().isoformat() + "Z",
    )


@router.get("/history", response_model=HistoryResponse)
async def get_history(session_id: str, limit: int = 20):
    """Lấy lịch sử hội thoại của một phiên."""
    try:
        conn = get_connection()
        with conn.cursor() as cur:
            cur.execute(
                """SELECT type, content, created_at
                   FROM chat_record_v2
                   WHERE id = %s
                   ORDER BY created_at ASC
                   LIMIT %s""",
                (session_id, limit),
            )
            rows = cur.fetchall()
        conn.close()

        messages = [
            HistoryItem(type=r[0], content=r[1], created_at=str(r[2]))
            for r in rows
        ]
        return HistoryResponse(session_id=session_id, messages=messages)

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/health")
async def health():
    """Kiểm tra trạng thái agent và DB."""
    from ..ingestion.db import can_reach_host
    db_ok = can_reach_host()

    stats = {"totalMessages": 0, "activeConversations": 0, "averageLatencyMs": 0}
    if db_ok:
        try:
            conn = get_connection()
            with conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM chat_record_v2 WHERE type = 'question'")
                stats["totalMessages"] = cur.fetchone()[0]
                cur.execute(
                    """SELECT COUNT(DISTINCT id) FROM chat_record_v2
                       WHERE created_at > NOW() - INTERVAL '1 hour'"""
                )
                stats["activeConversations"] = cur.fetchone()[0]
            conn.close()
        except Exception as e:
            log.warning(f"Health stats query failed: {e}")

    return {
        "status": "ok" if db_ok else "degraded",
        "db": "connected" if db_ok else "unreachable",
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "service": "MuaHo AI Agent",
        "stats": stats,
    }
