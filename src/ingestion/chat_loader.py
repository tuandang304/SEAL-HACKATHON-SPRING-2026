"""
Parse nhat_ky_trao_doi markdown files -> chat_record_v2 table.

Format của mỗi dòng trao đổi:
    [2025-07-15 17:20]   KH: nội dung...
    [2025-07-15 08:18]   NV: nội dung...

KH -> type = 'question'
NV -> type = 'answer'
"""

import logging
import re
from datetime import datetime
from pathlib import Path

from .db import execute_batch, get_connection

log = logging.getLogger(__name__)

PROCESSED_DIR = Path(__file__).parents[2] / "data" / "processed" / "nhat_ky_trao_doi"

# Regex: [2025-07-15 17:20]   KH: nội dung
# NUL bytes (\x00) may appear between ] and KH/NV due to PDF extraction artifacts.
# Group 1: datetime string, Group 2: KH or NV, Group 3: content
LINE_RE = re.compile(
    r"^\[(\d{4}-\d{2}-\d{2}[\s\x00]+\d{2}:\d{2})\][\s\x00]+(KH|NV):\s*(.+)$",
    re.MULTILINE,
)

# Lookup cache: order_code -> customer_code
_order_customer_cache: dict[str, str | None] = {}


def _get_customer_code(order_code: str) -> str | None:
    if order_code not in _order_customer_cache:
        try:
            conn = get_connection()
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT customer_code FROM orders WHERE order_code = %s",
                    (order_code,),
                )
                row = cur.fetchone()
                _order_customer_cache[order_code] = row[0] if row else None
            conn.close()
        except Exception as e:
            log.warning(f"Cannot lookup customer for {order_code}: {e}")
            _order_customer_cache[order_code] = None
    return _order_customer_cache[order_code]


def _extract_order_code(filename: str) -> str | None:
    """Extract order code from filename: trao_doi_0001_ORD0002216.md"""
    m = re.search(r"(ORD\d+)", filename)
    return m.group(1) if m else None


def _parse_md_file(md_path: Path) -> list[tuple]:
    """Parse one markdown file, return list of DB row tuples."""
    order_code = _extract_order_code(md_path.name)
    customer_code = _get_customer_code(order_code) if order_code else None

    text = md_path.read_text(encoding="utf-8", errors="replace")

    # Only parse the section after "NỘI DUNG TRAO ĐỔI"
    section_marker = "NỘI DUNG TRAO ĐỔI"
    idx = text.find(section_marker)
    if idx == -1:
        log.warning(f"{md_path.name}: 'NỘI DUNG TRAO ĐỔI' section not found")
        return []

    exchange_text = text[idx + len(section_marker):]

    rows = []
    for m in LINE_RE.finditer(exchange_text):
        dt_str, role, content = m.group(1), m.group(2), m.group(3).strip()

        # Parse datetime (strip NUL/extra whitespace from PDF artifacts)
        dt_str_clean = re.sub(r"[\x00\s]+", " ", dt_str).strip()
        try:
            created_at = datetime.strptime(dt_str_clean, "%Y-%m-%d %H:%M")
        except ValueError:
            log.warning(f"{md_path.name}: cannot parse datetime '{dt_str}'")
            continue

        msg_type = "question" if role == "KH" else "answer"

        rows.append((
            customer_code,
            order_code,
            msg_type,
            content,
            created_at,
        ))

    return rows


def load_chat_records() -> int:
    """Parse all processed chat log files and insert into chat_record_v2."""
    md_files = sorted(PROCESSED_DIR.glob("trao_doi_*.md"))
    log.info(f"Found {len(md_files)} chat log files to parse")

    all_rows: list[tuple] = []
    for f in md_files:
        rows = _parse_md_file(f)
        all_rows.extend(rows)

    if not all_rows:
        log.warning("No chat records parsed")
        return 0

    sql = """
        INSERT INTO chat_record_v2
            (customer_code, order_code, type, content, created_at)
        VALUES (%s, %s, %s, %s, %s)
    """
    n = execute_batch(sql, all_rows)
    log.info(f"Inserted {n} chat record rows from {len(md_files)} files")
    return n
