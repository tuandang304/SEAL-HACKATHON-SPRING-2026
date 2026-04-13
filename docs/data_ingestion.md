# Xử lý & Ingestion Dữ liệu

Tài liệu mô tả cách hệ thống xử lý các định dạng tài liệu đầu vào, đặc biệt là PDF — phần hiện đang có khoảng trống cần hoàn thiện.

## Các định dạng cần hỗ trợ

- **Văn bản:** PDF, DOCX, TXT, HTML, Markdown
- **Hình ảnh:** PNG, JPG (OCR / mô tả)
- **Âm thanh:** MP3, WAV (ASR → text)
- **Video:** MP4 (tách audio + frame, rồi ASR + caption)

## Chiến lược cho PDF

PDF là định dạng khó nhất vì có hai trường hợp rất khác nhau. Chiến lược phân nhánh theo nội dung:

### Nhánh A — PDF thuần văn bản (không ảnh, hoặc ảnh không mang thông tin)

1. Dùng một **model chuyên dụng (không phải LLM)** để convert PDF → Markdown.
   - Ứng viên: `marker`, `docling`, `pymupdf4llm`, `unstructured`.
   - Ưu điểm: nhanh, rẻ, deterministic.
2. Từ Markdown, chia chunk theo cấu trúc (heading, đoạn, bảng).
3. Embed chunk bằng model embedding (OpenAI `text-embedding-3-large` hoặc tương đương).

### Nhánh B — PDF có hình ảnh mang thông tin (sơ đồ, biểu đồ, công thức)

1. Dùng **LLM đa phương thức (vision)** để:
   - Mô tả hình ảnh thành văn bản.
   - Chia chunk có nhận thức ngữ nghĩa (semantic chunking), giữ được context quanh hình.
2. Gộp mô tả ảnh vào chunk tương ứng trước khi embed.
3. Embed như Nhánh A.

### Tiêu chí chọn nhánh

- **Heuristic đơn giản:** nếu tỷ lệ ảnh / trang > ngưỡng X, hoặc ảnh chiếm diện tích lớn → Nhánh B.
- **Nâng cao:** dùng classifier nhẹ để phân loại trang trước khi quyết định.

## Chunking

- **Kích thước mục tiêu:** 300–800 token / chunk (tuỳ domain).
- **Overlap:** 10–15% để tránh mất ngữ cảnh ở ranh giới.
- **Ưu tiên cắt theo cấu trúc** (heading, đoạn, câu) trước khi rơi về cắt theo độ dài.

## Embedding

- Model mặc định: OpenAI `text-embedding-3-large` (hoặc `text-embedding-3-small` cho pilot).
- Lưu vào vector store (Qdrant / Chroma / pgvector — chốt sau).
- Lưu kèm metadata: `source`, `page`, `section`, `chunk_id`, `created_at`.

## Việc còn thiếu / cần quyết định

- [ ] Chốt bộ công cụ convert PDF → Markdown cho Nhánh A.
- [ ] Chốt LLM đa phương thức cho Nhánh B (chi phí vs chất lượng).
- [ ] Ngưỡng heuristic để chọn nhánh.
- [ ] Pipeline cho audio/video (ASR model, chunking theo thời gian).
- [ ] Chiến lược xử lý bảng (table) — tách riêng hay nhúng inline trong Markdown.
