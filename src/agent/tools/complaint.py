"""
Complaint_Escalate_Tool — nhận diện khiếu nại/cảm xúc xấu và
sinh workflow chuyển Team Lead phù hợp theo tier khách hàng.
"""

import re
import logging
from langchain.tools import tool

from ...ingestion.db import get_connection

log = logging.getLogger(__name__)

# ── Từ điển nhận diện khiếu nại ──────────────────────────────────────────────
COMPLAINT_KEYWORDS = [
    # Yêu cầu bồi thường
    "bồi thường", "hoàn tiền", "hoàn trả", "refund",
    # Phàn nàn về dịch vụ
    "trễ hạn", "giao trễ", "thất lạc", "hư hỏng", "sai hàng", "thiếu hàng",
    "không nhận được", "chưa nhận", "mất hàng",
    # Cảm xúc tiêu cực
    "tức giận", "bức xúc", "thất vọng", "không chấp nhận", "vô lý",
    "kém chất lượng", "tệ", "thái độ", "thiếu chuyên nghiệp",
    # Hành động leo thang
    "khiếu nại", "kiếu nại", "báo cáo", "tố cáo", "kiện",
    "lên cấp trên", "quản lý", "giám đốc",
    # Dọa rời bỏ
    "không dùng nữa", "hủy hợp đồng", "chuyển sang", "nghỉ chơi",
]

URGENT_KEYWORDS = [
    "khẩn cấp", "gấp", "ngay lập tức", "ngay bây giờ",
    "hàng cần giao gấp", "thiệt hại lớn", "kiện ra tòa",
]

# ── Escalation SLA theo tier ──────────────────────────────────────────────────
TIER_SLA = {
    "VIP":      {"sla": "2 giờ",  "priority": "urgent", "team_lead": "TL-VIP"},
    "Gold":     {"sla": "8 giờ",  "priority": "high",   "team_lead": "TL-Gold"},
    "Silver":   {"sla": "24 giờ", "priority": "normal", "team_lead": "TL-Silver"},
    "Standard": {"sla": "48 giờ", "priority": "low",    "team_lead": "TL-Standard"},
}


def _detect_complaint_level(text: str) -> tuple[bool, bool]:
    """Trả về (is_complaint, is_urgent)."""
    text_lower = text.lower()
    is_complaint = any(kw in text_lower for kw in COMPLAINT_KEYWORDS)
    is_urgent = any(kw in text_lower for kw in URGENT_KEYWORDS)
    return is_complaint, is_urgent


def _get_customer_info(identifier: str) -> dict | None:
    """Tìm thông tin khách qua customer_code hoặc order_code."""
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            # Thử theo order_code trước
            if identifier.upper().startswith("ORD"):
                cur.execute(
                    """SELECT c.customer_code, c.customer_name, c.customer_tier,
                              o.order_code, o.order_status, o.total_payment_vnd
                       FROM orders o JOIN customers c USING(customer_code)
                       WHERE o.order_code = %s""",
                    (identifier.upper(),),
                )
            else:
                cur.execute(
                    """SELECT customer_code, customer_name, customer_tier,
                              NULL, NULL, NULL
                       FROM customers WHERE customer_code = %s""",
                    (identifier.upper(),),
                )
            row = cur.fetchone()
            if row:
                cols = ["customer_code", "customer_name", "customer_tier",
                        "order_code", "order_status", "total_payment_vnd"]
                return dict(zip(cols, row))
    except Exception as e:
        log.warning(f"Cannot fetch customer info for {identifier}: {e}")
    finally:
        conn.close()
    return None


def _build_escalation_message(
    message: str,
    customer: dict | None,
    is_urgent: bool,
) -> str:
    tier = customer.get("customer_tier", "Standard") if customer else "Standard"
    sla_info = TIER_SLA.get(tier, TIER_SLA["Standard"])

    if is_urgent:
        sla_info = dict(sla_info, priority="urgent", sla="1 giờ")

    lines = [
        "🚨 **PHÁT HIỆN KHIẾU NẠI — CẦN XỬ LÝ**",
        "",
    ]

    if customer:
        lines += [
            f"👤 Khách hàng: **{customer.get('customer_name', 'N/A')}** "
            f"[{customer.get('customer_code', '')}] — Tier: **{tier}**",
        ]
        if customer.get("order_code"):
            lines.append(
                f"📦 Đơn hàng: **{customer['order_code']}** "
                f"| Trạng thái: {customer.get('order_status', 'N/A')} "
                f"| Giá trị: {customer.get('total_payment_vnd', 0):,} VND"
            )
        lines.append("")

    lines += [
        f"⚡ Mức ưu tiên: **{sla_info['priority'].upper()}**",
        f"⏱  SLA xử lý: **{sla_info['sla']}** kể từ bây giờ",
        f"👥 Chuyển cho: **{sla_info['team_lead']}**",
        "",
        "📋 **NỘI DUNG KHIẾU NẠI:**",
        f"> {message[:300]}{'...' if len(message) > 300 else ''}",
        "",
        "✅ **HÀNH ĐỘNG TIẾP THEO:**",
        f"1. Gán ticket cho {sla_info['team_lead']}",
        "2. Gửi xác nhận tiếp nhận đến khách hàng trong 15 phút",
        f"3. Phản hồi giải quyết trong {sla_info['sla']}",
        "4. Cập nhật trạng thái complaint trong hệ thống",
    ]

    if tier == "VIP":
        lines += [
            "",
            "⭐ **KHÁCH VIP — ƯU TIÊN TUYỆT ĐỐI:**",
            "   • Liên hệ trực tiếp qua điện thoại (không chỉ chat)",
            "   • Báo cáo tiến độ mỗi 30 phút cho Manager",
            "   • Nếu chưa giải quyết sau 2h → escalate lên Director",
        ]

    return "\n".join(lines)


@tool
def complaint_escalate_tool(input_text: str) -> str:
    """
    Phân tích tin nhắn để phát hiện khiếu nại, cảm xúc tiêu cực hoặc
    yêu cầu bồi thường. Nếu phát hiện, sinh workflow chuyển Team Lead
    với SLA phù hợp theo tier khách hàng.

    Input format: "<order_code_hoặc_customer_code>|<nội dung tin nhắn>"
    Ví dụ: "ORD0002216|Hàng giao trễ 2 tuần, tôi yêu cầu bồi thường!"
    Hoặc chỉ: "nội dung tin nhắn" (không có mã đơn)

    Dùng khi: khách hàng phàn nàn, yêu cầu bồi thường, tức giận,
    dọa kiện, hoặc đơn hàng có vấn đề nghiêm trọng.
    """
    # Parse input: có thể "ORD123|message" hoặc chỉ "message"
    customer_info = None
    message = input_text.strip()

    if "|" in input_text:
        parts = input_text.split("|", 1)
        identifier = parts[0].strip()
        message = parts[1].strip()
        customer_info = _get_customer_info(identifier)

    is_complaint, is_urgent = _detect_complaint_level(message)

    if not is_complaint:
        return (
            "✅ Không phát hiện dấu hiệu khiếu nại trong tin nhắn này. "
            "Có thể xử lý qua kênh hỗ trợ thông thường."
        )

    return _build_escalation_message(message, customer_info, is_urgent)
