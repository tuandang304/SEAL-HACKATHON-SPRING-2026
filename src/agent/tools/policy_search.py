"""
Policy_Search_Tool — tìm kiếm chính sách công ty trong VectorDB.

Pipeline: Vietnamese_Embedding → cosine search document_chunks_v2
          → bge-reranker-v2-m3 rerank → top-K chunks với citations.
"""

import logging
from langchain.tools import tool

from ...ingestion.fpt_client import embed_text, rerank, FPT_API_KEY, FPT_BASE_URL
from ...ingestion.db import get_connection

log = logging.getLogger(__name__)

TOP_K_RETRIEVE = 15   # số chunk lấy từ vector DB trước khi rerank
TOP_K_FINAL = 5       # số chunk sau khi rerank


def _vector_search(query_embedding: list[float], top_k: int = TOP_K_RETRIEVE) -> list[dict]:
    """Tìm kiếm cosine similarity trong document_chunks_v2."""
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT chunk_id, source_file, doc_title, chunk_text,
                       1 - (embedding <=> %s::vector) AS similarity
                FROM document_chunks_v2
                WHERE source_file NOT LIKE %s
                ORDER BY embedding <=> %s::vector
                LIMIT %s
                """,
                (query_embedding, "trao_doi%", query_embedding, top_k),
            )
            columns = [desc[0] for desc in cur.description]
            return [dict(zip(columns, row)) for row in cur.fetchall()]
    finally:
        conn.close()


def _rerank_chunks(query: str, chunks: list[dict], top_n: int = TOP_K_FINAL) -> list[dict]:
    """Rerank chunks bằng bge-reranker-v2-m3 và trả về top_n."""
    if not chunks:
        return []
    try:
        docs = [c["chunk_text"] for c in chunks]
        results = rerank(query, docs, top_n=top_n)
        # results: [{"index": int, "relevance_score": float, ...}]
        reranked = []
        for r in results:
            idx = r.get("index", 0)
            if idx < len(chunks):
                chunk = dict(chunks[idx])
                chunk["rerank_score"] = r.get("relevance_score", 0)
                reranked.append(chunk)
        return reranked
    except Exception as e:
        log.warning(f"Rerank failed, using vector order: {e}")
        return chunks[:top_n]


def _format_policy_answer(query: str, chunks: list[dict]) -> str:
    """Trả về nội dung chính sách dạng text thuần để model tổng hợp."""
    if not chunks:
        return "Không tìm thấy chính sách liên quan đến câu hỏi này."

    sections = []
    for chunk in chunks:
        source = chunk.get("source_file", "unknown")
        text = chunk["chunk_text"].strip()
        sections.append(f"[Nguồn: {source}]\n{text}")

    return "\n\n---\n\n".join(sections)


@tool
def policy_search_tool(query: str) -> str:
    """
    Tìm kiếm chính sách công ty, quy định vận chuyển, bảo hiểm, khiếu nại,
    điều khoản hợp đồng và các tài liệu nội bộ.

    Dùng khi cần: câu hỏi về chính sách bồi thường, thủ tục khiếu nại,
    quy định đóng gói, điều kiện hủy đơn, chính sách bảo hiểm hàng hóa,
    quy trình vận hành, danh mục hàng cấm/hạn chế.

    Input: câu hỏi hoặc từ khóa tìm kiếm bằng tiếng Việt.
    """
    try:
        # Bước 1: Embed câu hỏi
        query_vec = embed_text(query)

        # Bước 2: Vector search
        candidates = _vector_search(query_vec, top_k=TOP_K_RETRIEVE)
        if not candidates:
            return "Không có tài liệu chính sách trong hệ thống."

        # Bước 3: Rerank
        top_chunks = _rerank_chunks(query, candidates, top_n=TOP_K_FINAL)

        return _format_policy_answer(query, top_chunks)

    except Exception as e:
        log.error(f"policy_search_tool error: {e}")
        return f"Lỗi tìm kiếm chính sách: {str(e)}"
