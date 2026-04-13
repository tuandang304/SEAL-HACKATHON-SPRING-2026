"""
SQL_Query_Tool — tra cứu PostgreSQL bằng ngôn ngữ tự nhiên.

Business rules nhúng trong system prompt:
- Ưu tiên khách VIP > Gold > Silver > Standard
- Kiểm tra tracking, trạng thái đơn, lịch sử thanh toán
- KHÔNG thực thi DELETE / UPDATE / DROP
"""

import re
import logging
from langchain.tools import tool
from langchain_openai import ChatOpenAI

from ...ingestion.db import get_connection
from ...ingestion.fpt_client import FPT_BASE_URL, FPT_API_KEY

log = logging.getLogger(__name__)

# ── Schema context nhúng vào prompt ──────────────────────────────────────────
DB_SCHEMA = """
Cơ sở dữ liệu PostgreSQL gồm các bảng sau:

customers(customer_code PK, customer_name, customer_tier [Standard|Silver|Gold|VIP], region, lead_source, context)
orders(order_code PK, customer_code FK, order_type [Economy|Express|Standard], order_status [pending|confirmed|delivering|delivered|cancelled|returned], website, unit_price_foreign, unit_price_vnd, purchase_price_vnd, weight_kg, route_name, province_origin, is_international, flight_code, intl_rate_vnd_per_kg, shipping_fee_intl, shipping_fee_domestic, customs_pct, customs_fee, service_fee_pct, service_fee, insurance_fee, repack_fee, voucher_code, discount_amount, total_fee_vnd, total_payment_vnd, payment_method, payment_status [pending|paid|refunded|partial], order_date, estimated_delivery, actual_delivery, customer_note)
order_detail(order_detail_id PK, order_code FK, item_category, product_name, quantity, currency, unit_price_foreign, unit_price_vnd, purchase_price_vnd, weight_kg)
payments(payment_id PK, order_code FK, customer_code FK, payment_type [full_payment|deposit|refund], amount_vnd, payment_method, payment_date, transaction_ref, status [success|pending|failed], note, is_reconciled, bank_ref, processed_by, processing_batch)
complaints(complaint_id PK, order_code FK, customer_code FK, complaint_type, complaint_status [open|processing|escalated|resolved|closed], escalated_to, priority [low|normal|high|urgent], description, resolution, created_at, resolved_at)
shipping_rates_v2(rate_id, route_origin, route_destination, service_type, weight_min_kg, weight_max_kg, rate_vnd_per_kg, effective_date, source_file, is_active)
chat_record_v2(id, customer_code, order_code, type [question|answer], content, created_at)
"""

SQL_SYSTEM_PROMPT = f"""Bạn là chuyên gia SQL cho hệ thống logistics MuaHo.
Nhiệm vụ: Chuyển câu hỏi tiếng Việt thành SQL PostgreSQL chính xác.

{DB_SCHEMA}

QUY TẮC QUAN TRỌNG:
1. CHỈ sinh SELECT, không bao giờ sinh INSERT/UPDATE/DELETE/DROP/TRUNCATE.
2. Ưu tiên khách VIP trước: khi liệt kê khách hàng, ORDER BY CASE customer_tier WHEN 'VIP' THEN 1 WHEN 'Gold' THEN 2 WHEN 'Silver' THEN 3 ELSE 4 END.
3. Khi hỏi về đơn hàng cụ thể: JOIN với customers để lấy tier.
4. Khi tìm kiếm tên: dùng ILIKE '%tên%'.
5. Giới hạn kết quả LIMIT 20 trừ khi được yêu cầu khác.
6. Trả về ĐỘC LẬP SQL, không giải thích, không markdown, chỉ câu SQL thuần.
"""


def _generate_sql(question: str) -> str:
    """Dùng Qwen3-32B để sinh SQL từ câu hỏi tự nhiên."""
    llm = ChatOpenAI(
        model="Qwen3-32B",
        openai_api_key=FPT_API_KEY,
        openai_api_base=FPT_BASE_URL,
        temperature=0,
    )
    messages = [
        {"role": "system", "content": SQL_SYSTEM_PROMPT},
        {"role": "user", "content": f"Câu hỏi: {question}\nSQL:"},
    ]
    response = llm.invoke(messages)
    sql = response.content.strip()
    # Strip <think>...</think>
    sql = re.sub(r"<think>.*?</think>", "", sql, flags=re.DOTALL).strip()
    # Strip markdown fences
    sql = re.sub(r"^```(?:sql)?\s*", "", sql)
    sql = re.sub(r"\s*```$", "", sql).strip()
    return sql


def _is_safe_sql(sql: str) -> bool:
    """Kiểm tra SQL không chứa lệnh nguy hiểm."""
    forbidden = re.compile(
        r"\b(INSERT|UPDATE|DELETE|DROP|TRUNCATE|ALTER|CREATE|GRANT|REVOKE)\b",
        re.IGNORECASE,
    )
    return not forbidden.search(sql)


def _execute_sql(sql: str) -> list[dict]:
    """Thực thi SQL và trả về list of dicts."""
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(sql)
            columns = [desc[0] for desc in cur.description]
            rows = cur.fetchall()
            return [dict(zip(columns, row)) for row in rows]
    finally:
        conn.close()


def _format_results(rows: list[dict], sql: str) -> str:
    """Trả về dữ liệu dạng JSON thuần để model tổng hợp thành câu trả lời tự nhiên."""
    import json
    if not rows:
        return json.dumps({"data": [], "count": 0, "sql": sql}, ensure_ascii=False)

    # Chỉ trả về data sạch, không markdown — buộc model phải diễn giải
    return json.dumps(
        {"data": rows[:20], "count": len(rows), "sql": sql},
        ensure_ascii=False,
        default=str,
    )


@tool
def sql_query_tool(question: str) -> str:
    """
    Tra cứu cơ sở dữ liệu để trả lời câu hỏi về đơn hàng, khách hàng,
    thanh toán, khiếu nại và bảng giá vận chuyển.

    Dùng khi cần: trạng thái đơn hàng, thông tin khách VIP, lịch sử giao dịch,
    doanh số, tracking, phí vận chuyển theo tuyến đường.

    Input: câu hỏi bằng tiếng Việt.
    """
    try:
        sql = _generate_sql(question)
        log.info(f"Generated SQL: {sql[:120]}")

        if not _is_safe_sql(sql):
            return "Lỗi: SQL không được phép thực thi (chứa lệnh nguy hiểm)."

        rows = _execute_sql(sql)
        return _format_results(rows, sql)

    except Exception as e:
        log.error(f"sql_query_tool error: {e}")
        return f"Lỗi truy vấn: {str(e)}"
