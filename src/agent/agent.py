"""
Main ReAct Agent — Qwen3-32B với 3 tools: SQL, Policy, Complaint.

Flow:
  1. classify_intent() → sql | policy | complaint | mixed
  2. LangGraph ReAct agent chọn tool phù hợp
  3. Sinh câu trả lời với citations
"""

import re
import logging
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.prebuilt import create_react_agent

from ..ingestion.fpt_client import FPT_BASE_URL, FPT_API_KEY
from .router import classify_intent
from .tools.sql_query import sql_query_tool
from .tools.policy_search import policy_search_tool
from .tools.complaint import complaint_escalate_tool

log = logging.getLogger(__name__)

AGENT_MODEL = "Qwen3-32B"

TOOLS = [sql_query_tool, policy_search_tool, complaint_escalate_tool]

SYSTEM_PROMPT = """Bạn là trợ lý AI chuyên nghiệp cho hệ thống logistics MuaHo.
Nhiệm vụ: trả lời câu hỏi của khách hàng và nhân viên bằng ngôn ngữ tự nhiên, thân thiện.

Bạn có 3 công cụ:
- sql_query_tool: khi cần dữ liệu cụ thể (đơn hàng, khách hàng, thanh toán, tracking, doanh số)
- policy_search_tool: khi cần thông tin chính sách, quy định, điều khoản, hướng dẫn
- complaint_escalate_tool: khi phát hiện khiếu nại, yêu cầu bồi thường, cảm xúc tiêu cực

QUAN TRỌNG — Cách trình bày câu trả lời:
- TUYỆT ĐỐI KHÔNG copy nguyên văn output thô của tool vào câu trả lời
- KHÔNG hiển thị câu SQL, key=value, markdown table thô, hay bất kỳ định dạng kỹ thuật nào
- LUÔN diễn giải dữ liệu thành câu văn tiếng Việt tự nhiên
- Ví dụ đúng: "Đơn hàng ORD0002216 hiện đã được giao thành công."
- Ví dụ SAI: "order_status=delivered | customer_tier=Gold"
- Ví dụ đúng: "Theo chính sách bồi thường, nếu hàng bị hỏng trong quá trình vận chuyển..."
- Ví dụ SAI: "[1] Nguồn: Chinh_sach_boi_thuong.docx (relevance: 0.974) ..."

Hướng dẫn nội dung:
- Nhắc tên/mã đơn hàng, tên khách hàng một cách tự nhiên trong câu
- Nêu nguồn chính sách ở cuối nếu cần (ví dụ: "Theo Chính sách Bồi thường MuaHo")
- Nếu là khiếu nại: trình bày rõ ràng bước xử lý tiếp theo
- Với câu hỏi cần nhiều thông tin: gọi nhiều tool nếu cần
- Trả lời ngắn gọn, đi thẳng vào vấn đề, tối đa 3-4 câu trừ khi cần giải thích chi tiết"""


def _strip_thinking(text: str) -> str:
    """Xoá <think>...</think> từ Qwen3."""
    return re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()


_RAW_OUTPUT_PATTERNS = re.compile(
    r"\*\*Kết quả \(\d+"          # **Kết quả (N dòng):**
    r"|_SQL đã dùng:"              # _SQL đã dùng: ...
    r"|\w+=\w+\s*\|"              # key=value | key=value
    r'|"sql"\s*:\s*"SELECT'        # JSON with sql key
    r"|\[Nguồn: .+\.docx\]"       # [Nguồn: file.docx]
    r"|relevance: 0\.\d{3}",      # relevance: 0.974
    re.IGNORECASE,
)


def _looks_like_raw_output(text: str) -> bool:
    return bool(_RAW_OUTPUT_PATTERNS.search(text))


def _synthesize(raw: str, question: str) -> str:
    """Gọi LLM tổng hợp lại raw tool output thành câu trả lời tự nhiên."""
    llm = ChatOpenAI(
        model=AGENT_MODEL,
        openai_api_key=FPT_API_KEY,
        openai_api_base=FPT_BASE_URL,
        temperature=0.1,
        max_tokens=512,
    )
    prompt = (
        f"Câu hỏi của khách hàng: {question}\n\n"
        f"Dữ liệu từ hệ thống:\n{raw}\n\n"
        "Hãy trả lời câu hỏi trên bằng tiếng Việt tự nhiên, ngắn gọn (2-4 câu) "
        "dựa vào dữ liệu trên. KHÔNG hiển thị SQL, code, key=value hay dữ liệu thô. "
        "Chỉ viết câu trả lời cho khách hàng."
    )
    response = llm.invoke([{"role": "user", "content": prompt}])
    return _strip_thinking(response.content.strip())


# ── Singleton LLM + Agent ─────────────────────────────────────────────────────
_agent_graph = None


def _get_agent():
    global _agent_graph
    if _agent_graph is None:
        llm = ChatOpenAI(
            model=AGENT_MODEL,
            openai_api_key=FPT_API_KEY,
            openai_api_base=FPT_BASE_URL,
            temperature=0.1,
            max_tokens=2048,
        )
        _agent_graph = create_react_agent(
            model=llm,
            tools=TOOLS,
            prompt=SYSTEM_PROMPT,
        )
    return _agent_graph


def run_agent(query: str, session_id: str | None = None) -> dict:
    """
    Chạy agent với câu hỏi và trả về kết quả.

    Returns:
        {
            "answer": str,
            "intent": str,
            "steps": list[dict],
            "error": str | None,
        }
    """
    intent = classify_intent(query)
    log.info(f"[{session_id}] Intent: {intent} | Query: {query[:80]}")

    try:
        agent = _get_agent()
        result = agent.invoke({
            "messages": [HumanMessage(content=query)]
        })

        # Extract final answer — must be an AIMessage (has tool_calls attr),
        # not a ToolMessage (has tool_call_id attr)
        messages = result.get("messages", [])
        answer = ""
        for msg in reversed(messages):
            is_tool_msg = hasattr(msg, "tool_call_id")
            is_human_msg = hasattr(msg, "type") and getattr(msg, "type", "") == "human"
            has_content = hasattr(msg, "content") and msg.content
            if has_content and not is_tool_msg and not is_human_msg:
                answer = _strip_thinking(str(msg.content))
                if answer:
                    break

        # Extract tool call steps
        steps = []
        for msg in messages:
            tool_calls = getattr(msg, "tool_calls", None)
            if tool_calls:
                for tc in tool_calls:
                    steps.append({
                        "tool": tc.get("name", "") if isinstance(tc, dict) else tc.name,
                        "input": str(tc.get("args", "") if isinstance(tc, dict) else tc.args)[:300],
                        "output": "",
                    })
            # Fill outputs from ToolMessages
            if hasattr(msg, "tool_call_id") and steps:
                steps[-1]["output"] = str(msg.content)[:500]

        # Synthesis guard: nếu model vẫn trả về raw tool output, tổng hợp lại
        if _looks_like_raw_output(answer):
            log.warning(f"[{session_id}] Raw output detected — re-synthesizing")
            answer = _synthesize(answer, query)

        log.info(f"[{session_id}] Done. Steps: {len(steps)}")
        return {
            "answer": answer,
            "intent": intent,
            "steps": steps,
            "error": None,
        }

    except Exception as e:
        log.error(f"[{session_id}] Agent error: {e}")
        return {
            "answer": "Xin loi, he thong gap loi khi xu ly cau hoi cua ban. Vui long thu lai.",
            "intent": intent,
            "steps": [],
            "error": str(e),
        }
