"""
Intent Router — dùng gemma-4-26B-A4B-it để phân loại câu hỏi nhanh.

Categories:
  sql      — câu hỏi cần tra cứu database (đơn hàng, doanh số, khách hàng)
  policy   — câu hỏi về chính sách, quy định
  complaint— phàn nàn, khiếu nại, yêu cầu bồi thường
  mixed    — cần nhiều tool
"""

import re
import logging
from langchain_openai import ChatOpenAI

from ..ingestion.fpt_client import FPT_BASE_URL, FPT_API_KEY

log = logging.getLogger(__name__)

ROUTER_MODEL = "gemma-4-26B-A4B-it"

ROUTER_SYSTEM = """Bạn là bộ phân loại ý định câu hỏi cho hệ thống hỗ trợ khách hàng logistics.

Phân loại câu hỏi vào MỘT trong các nhãn sau:
- sql: câu hỏi về dữ liệu cụ thể (trạng thái đơn, thông tin khách hàng, doanh số, tracking, phí vận chuyển theo tuyến đường)
- policy: câu hỏi về quy định, chính sách, điều khoản, hướng dẫn, quy trình
- complaint: phàn nàn, tức giận, yêu cầu bồi thường, khiếu nại, đe dọa
- mixed: câu hỏi cần cả dữ liệu lẫn chính sách

Chỉ trả lời DUY NHẤT một trong 4 nhãn: sql / policy / complaint / mixed
Không giải thích, không thêm gì khác."""


def classify_intent(query: str) -> str:
    """Trả về nhãn ý định: 'sql' | 'policy' | 'complaint' | 'mixed'."""
    try:
        llm = ChatOpenAI(
            model=ROUTER_MODEL,
            openai_api_key=FPT_API_KEY,
            openai_api_base=FPT_BASE_URL,
            temperature=0,
            max_tokens=10,
        )
        response = llm.invoke([
            {"role": "system", "content": ROUTER_SYSTEM},
            {"role": "user", "content": query},
        ])
        label = response.content.strip().lower()
        # Làm sạch: lấy từ đầu tiên
        label = re.sub(r"[^a-z]", "", label.split()[0] if label.split() else "")
        if label not in ("sql", "policy", "complaint", "mixed"):
            log.warning(f"Router returned unexpected label '{label}', defaulting to 'mixed'")
            return "mixed"
        log.info(f"Router: '{query[:60]}' -> {label}")
        return label
    except Exception as e:
        log.warning(f"Router error (defaulting to mixed): {e}")
        return "mixed"
