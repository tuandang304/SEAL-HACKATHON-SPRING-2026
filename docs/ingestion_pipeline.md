# Ingestion Pipeline — LlamaIndex → PostgreSQL

Tài liệu mô tả kế hoạch và triển khai pipeline nạp toàn bộ raw dataset vào database.

---

## Tổng quan kiến trúc

```
data/raw/
├── chinh_sach_cong_ty/*.docx  ─→  LlamaIndex DocxReader  ─→  Markdown  ─→  embed  ─→  document_chunks
├── SALE/chinh_sach/*.pdf      ─→  LlamaIndex PDFReader   ─→  Markdown  ─→  embed  ─→  document_chunks
├── SALE/nhat_ky_trao_doi/*.pdf ─→ LlamaIndex PDFReader   ─→  Markdown  ─→  embed  ─→  document_chunks
│                                                                                   ─→  chat_record (structured)
├── SALE/bang_gia_hoa_don/*.jpg ─→ Claude Vision (claude-haiku-4-5) ─→  JSON  ─→  shipping_rates
├── SALE/don_hang_theo_ngay/*.csv ─→ pandas  ─→  customers + orders + order_detail
└── SALE/doi_soat_thanh_toan/*.csv ─→ pandas ─→  payments
```

---

## Các bước thực hiện

### Bước 0 — Cài đặt dependencies

```bash
uv add llama-index-core llama-index-readers-file
uv add openai anthropic
uv add psycopg2-binary pandas
uv add python-dotenv
```

### Bước 1 — CSV → Relational DB

**Thứ tự quan trọng** (do FK constraints):
1. `customers` — extract unique customers từ tất cả CSV đơn hàng
2. `orders` + `order_detail` — từ `don_hang_YYYY-MM-DD.csv`
3. `payments` — từ `doi_soat_YYYY-MM.csv`

**File:** `src/ingestion/csv_loader.py`

**Mapping CSV → bảng:**

| CSV column | DB table.column |
|---|---|
| `customer_code` | `customers.customer_code` |
| `customer_tier` | `customers.customer_tier` |
| `province_origin` | `customers.region` |
| `website` | `customers.lead_source` |
| `order_code` | `orders.order_code` |
| `order_type`, `order_status`, ... | `orders.*` |
| `item_category`, `product_name`, ... | `order_detail.*` |
| `payment_id` | `payments.payment_id` |
| `da_doi_soat` | `payments.is_reconciled` (CÓ→True) |

### Bước 2 — DOCX/PDF → Markdown → Vector DB

**Tool:** LlamaIndex `SimpleDirectoryReader` với `DocxReader` và `PDFReader`

**Pipeline:**
1. Load file → `Document` (LlamaIndex object)
2. Extract text → lưu vào `data/processed/{source_type}/` dưới dạng `.md`
3. Chunk bằng `SentenceSplitter` (chunk_size=512, overlap=64 tokens)
4. Embed mỗi chunk bằng OpenAI `text-embedding-3-small` (1536 dims)
5. Insert vào `document_chunks`

**Nguồn tài liệu:**
- `chinh_sach_cong_ty/` → 19 DOCX policy docs
- `SALE/chinh_sach/` → 3 PDF policy docs
- `SALE/nhat_ky_trao_doi/` → 250 PDF chat logs

**File:** `src/ingestion/doc_parser.py`, `src/ingestion/embedder.py`

### Bước 3 — JPG → `shipping_rates`

**Tool:** Claude Vision (`claude-haiku-4-5`) — nhanh và rẻ cho OCR bảng

**Pipeline:**
1. Đọc từng ảnh JPG (590 file bang_gia)
2. Gửi lên Claude Vision với prompt yêu cầu extract JSON
3. Parse JSON response → `shipping_rates` rows
4. Batch insert vào PostgreSQL

**Prompt strategy:**
```
Extract shipping rate table from this image as JSON array with fields:
route_origin, route_destination, service_type, weight_min_kg, weight_max_kg,
rate_vnd_per_kg, effective_date
```

**File:** `src/ingestion/image_parser.py`

### Bước 4 — Chat Record PDFs → `chat_record`

PDF `trao_doi_*.pdf` chứa nhật ký trao đổi có cấu trúc (order_code trong tên file).
Extract `order_code` từ tên file → insert vào `chat_record`.
Full text → `document_chunks` (để RAG tìm kiếm ngữ nghĩa).

---

## Cấu trúc file

```
src/ingestion/
├── __init__.py
├── db.py           — connection pool, helper execute/fetch
├── csv_loader.py   — CSV → customers, orders, order_detail, payments
├── doc_parser.py   — DOCX/PDF → Markdown (LlamaIndex) → data/processed/
├── embedder.py     — text chunks → OpenAI embeddings → document_chunks
├── image_parser.py — JPG → Claude Vision → shipping_rates
└── pipeline.py     — CLI runner: python -m src.ingestion.pipeline [--step all|csv|docs|images]
```

---

## Models sử dụng (FPT AI Factory)

| Model | Vai trò trong pipeline |
|---|---|
| `Vietnamese_Embedding` | Embed text chunks → `document_chunks` |
| `Qwen3-32B` | OCR bảng giá từ ảnh JPG (vision) |
| `gemma-4-26B-A4B-it` | Router / phân loại nhanh (dùng trong RAG, không dùng trong ingestion) |
| `bge-reranker-v2-m3` | Reranking (dùng trong RAG, không dùng trong ingestion) |

**FPT AI Factory API:**
- Base URL: `https://mkp-api.fptcloud.com`
- LLM/Chat: `POST /chat/completions` (OpenAI-compatible)
- Embedding: `POST /embeddings` (OpenAI-compatible)
- Rerank: `POST /v1/rerank` (custom)
- Vision: dùng base64 image trong chat completions

## Biến môi trường cần thiết (`.env`)

```
DATABASE_URL=postgresql://user:password@localhost:5432/seal_hackathon
FPT_API_KEY=your-fpt-api-key
FPT_BASE_URL=https://mkp-api.fptcloud.com
EMBEDDING_MODEL=Vietnamese_Embedding
EMBEDDING_DIM=768
LLM_MODEL=Qwen3-32B
```

---

## Thứ tự chạy

```bash
# 1. Nạp dữ liệu có cấu trúc (CSV) trước
uv run python -m src.ingestion.pipeline --step csv

# 2. Parse docs → markdown → embed → vector DB
uv run python -m src.ingestion.pipeline --step docs

# 3. Parse ảnh bảng giá → shipping_rates
uv run python -m src.ingestion.pipeline --step images
```

---

## Quyết định kỹ thuật

| Vấn đề | Lựa chọn | Lý do |
|---|---|---|
| Parse DOCX | LlamaIndex `DocxReader` | Tích hợp sẵn, giữ structure |
| Parse PDF text | LlamaIndex `PDFReader` (pypdf) | Nhanh, không cần LLM |
| OCR bảng giá JPG | Claude Vision claude-haiku-4-5 | Bảng phức tạp, cần hiểu layout |
| Embedding | OpenAI `text-embedding-3-small` | 1536 dims, cost-effective |
| Vector DB | pgvector (cùng PG) | Đơn giản, không cần infra thêm |
| CSV load | pandas + psycopg2 | Nhanh, batch insert |

---

## Việc còn lại / mở rộng

- [ ] Xử lý trùng lặp khi chạy lại pipeline (idempotent upsert)
- [ ] Chunking riêng cho bảng trong markdown (table-aware splitting)
- [ ] Thêm metadata filter vào `document_chunks`: `policy_category`, `route_origin`
- [ ] Test với 5% data trước khi chạy full batch
