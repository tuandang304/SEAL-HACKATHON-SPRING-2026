# Database Schema Documentation
## RAG System — Hỗ trợ Khách hàng & Quản lý Đơn hàng

---

## Tổng quan kiến trúc

Database được chia thành **2 tầng**:

| Tầng | Mô tả | Bảng |
|---|---|---|
| **Tầng 1 — Relational** | Dữ liệu có cấu trúc (SQL) | `customers`, `orders`, `order_detail`, `payments`, `complaints`, `shipping_rates`, `tier_benefits`, `chat_record` |
| **Tầng 2 — Vector Store** | Knowledge base cho RAG (pgvector) | `document_chunks` |

**Extensions cần thiết:**
```sql
CREATE EXTENSION IF NOT EXISTS vector;      -- pgvector: lưu & tìm kiếm embedding
CREATE EXTENSION IF NOT EXISTS "uuid-ossp"; -- tạo UUID tự động
```

---

## Sơ đồ quan hệ (ERD)

```mermaid
erDiagram
    customers {
        VARCHAR(10) customer_code PK
        VARCHAR(255) customer_name
        VARCHAR(20) customer_tier
        VARCHAR(100) region
        VARCHAR(100) lead_source
        TEXT context
        TIMESTAMP created_at
        TIMESTAMP updated_at
    }

    orders {
        VARCHAR(15) order_code PK
        VARCHAR(10) customer_code FK
        VARCHAR(20) sale_staff_id
        VARCHAR(20) order_type
        VARCHAR(20) order_status
        VARCHAR(100) website
        NUMERIC unit_price_foreign
        BIGINT unit_price_vnd
        BIGINT purchase_price_vnd
        NUMERIC weight_kg
        VARCHAR(100) route_name
        VARCHAR(100) province_origin
        BOOLEAN is_international
        VARCHAR(20) flight_code
        BIGINT shipping_fee_intl
        BIGINT shipping_fee_domestic
        NUMERIC customs_pct
        BIGINT customs_fee
        NUMERIC service_fee_pct
        BIGINT service_fee
        BIGINT insurance_fee
        BIGINT repack_fee
        VARCHAR(30) voucher_code
        BIGINT discount_amount
        BIGINT total_fee_vnd
        BIGINT total_payment_vnd
        VARCHAR(50) payment_method
        VARCHAR(20) payment_status
        TIMESTAMP order_date
        DATE estimated_delivery
        DATE actual_delivery
        TEXT customer_note
        TIMESTAMP created_at
    }

    order_detail {
        VARCHAR(15) order_detail_id PK
        VARCHAR(15) order_code FK
        VARCHAR(100) item_category
        VARCHAR(500) product_name
        INT quantity
        VARCHAR(10) currency
        NUMERIC unit_price_foreign
        BIGINT unit_price_vnd
        BIGINT purchase_price_vnd
        NUMERIC weight_kg
    }

    payments {
        VARCHAR(15) payment_id PK
        VARCHAR(15) order_code FK
        VARCHAR(10) customer_code FK
        VARCHAR(30) payment_type
        BIGINT amount_vnd
        VARCHAR(50) payment_method
        TIMESTAMP payment_date
        VARCHAR(50) transaction_ref
        VARCHAR(20) status
        TEXT note
        BOOLEAN is_reconciled
        VARCHAR(30) bank_ref
        VARCHAR(20) processed_by
        VARCHAR(30) processing_batch
        TIMESTAMP created_at
    }

    complaints {
        VARCHAR(20) complaint_id PK
        VARCHAR(15) order_code FK
        VARCHAR(10) customer_code FK
        VARCHAR(100) complaint_type
        VARCHAR(30) complaint_status
        VARCHAR(50) escalated_to
        VARCHAR(10) priority
        TEXT description
        TEXT resolution
        TIMESTAMP created_at
        TIMESTAMP resolved_at
    }

    shipping_rates {
        SERIAL rate_id PK
        VARCHAR(50) route_origin
        VARCHAR(100) route_destination
        VARCHAR(30) service_type
        NUMERIC weight_min_kg
        NUMERIC weight_max_kg
        BIGINT rate_vnd_per_kg
        DATE effective_date
        VARCHAR(255) source_file
        BOOLEAN is_active
        TIMESTAMP created_at
    }

    tier_benefits {
        SERIAL benefit_id PK
        VARCHAR(20) tier_name
        INT priority_level
        JSONB options
    }

    chat_record {
        SERIAL id PK
        VARCHAR(15) customer_code FK
        VARCHAR(15) order_code FK
        VARCHAR(20) type
        TIMESTAMP created_at
    }

    document_chunks {
        UUID chunk_id PK
        VARCHAR(255) source_file
        VARCHAR(500) doc_title
        TEXT chunk_text
        INT chunk_index
        VECTOR_1536 embedding
        TIMESTAMP ingested_at
        TIMESTAMP last_updated
    }

    customers ||--o{ orders : "đặt hàng"
    customers ||--o{ payments : "thanh toán"
    customers ||--o{ complaints : "khiếu nại"
    customers ||--o{ chat_record : "trao đổi"
    orders ||--o{ order_detail : "chi tiết sản phẩm"
    orders ||--o{ payments : "giao dịch"
    orders ||--o| complaints : "phát sinh khiếu nại"
    orders ||--o{ chat_record : "liên quan"
```

---

## Tầng 1 — Relational Database

### 1. `customers` — Hồ sơ khách hàng

> **Nguồn dữ liệu:** Tổng hợp từ các file `don_hang_*.csv`

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `customer_code` | VARCHAR(10) | **PK** | Mã KH, VD: `KH01413` |
| `customer_name` | VARCHAR(255) | | Tên đầy đủ |
| `customer_tier` | VARCHAR(20) | NOT NULL, CHECK | Hạng: `Standard` / `Silver` / `Gold` / `VIP` |
| `region` | VARCHAR(100) | | Khu vực / tỉnh thành |
| `lead_source` | VARCHAR(100) | | Kênh đến: Temu, Amazon, AliExpress... |
| `context` | TEXT | | Thông tin bổ sung dùng cho RAG |
| `created_at` | TIMESTAMP | DEFAULT NOW() | |
| `updated_at` | TIMESTAMP | DEFAULT NOW() | |

**Business rule:** Ưu tiên xử lý theo thứ tự tier: `VIP > Gold > Silver > Standard`

---

### 2. `orders` — Đơn hàng

> **Nguồn dữ liệu:** Các file `don_hang_YYYY-MM-DD.csv` (~1,036 file)

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `order_code` | VARCHAR(15) | **PK** | Mã đơn, VD: `ORD0000237` |
| `customer_code` | VARCHAR(10) | **FK** → customers | |
| `sale_staff_id` | VARCHAR(20) | | Nhân viên phụ trách |
| `order_type` | VARCHAR(20) | CHECK | `Economy` / `Express` / `Standard` |
| `order_status` | VARCHAR(20) | NOT NULL, CHECK | `pending` / `confirmed` / `delivering` / `delivered` / `cancelled` / `returned` |
| `website` | VARCHAR(100) | | Nền tảng đặt hàng |
| `unit_price_foreign` | NUMERIC(18,2) | | Giá theo ngoại tệ |
| `unit_price_vnd` | BIGINT | | Giá quy đổi VND |
| `purchase_price_vnd` | BIGINT | | Tổng tiền hàng VND |
| `weight_kg` | NUMERIC(10,2) | | Khối lượng (kg) |
| `route_name` | VARCHAR(100) | | Tuyến đường, VD: `HCM - Los Angeles` |
| `province_origin` | VARCHAR(100) | | Tỉnh xuất phát |
| `is_international` | BOOLEAN | DEFAULT FALSE | Hàng quốc tế? |
| `flight_code` | VARCHAR(20) | | Mã chuyến bay |
| `shipping_fee_intl` | BIGINT | DEFAULT 0 | Phí vận chuyển quốc tế |
| `shipping_fee_domestic` | BIGINT | DEFAULT 0 | Phí vận chuyển nội địa |
| `customs_pct` | NUMERIC(5,4) | DEFAULT 0 | % thuế nhập khẩu |
| `customs_fee` | BIGINT | DEFAULT 0 | Tiền thuế |
| `service_fee_pct` | NUMERIC(5,4) | DEFAULT 0 | % phí dịch vụ |
| `service_fee` | BIGINT | DEFAULT 0 | Tiền phí dịch vụ |
| `insurance_fee` | BIGINT | DEFAULT 0 | Phí bảo hiểm |
| `repack_fee` | BIGINT | DEFAULT 0 | Phí đóng gói lại |
| `voucher_code` | VARCHAR(30) | | Mã voucher |
| `discount_amount` | BIGINT | DEFAULT 0 | Tiền giảm giá |
| `total_fee_vnd` | BIGINT | | Tổng phí phát sinh |
| `total_payment_vnd` | BIGINT | | Tổng tiền KH phải trả |
| `payment_method` | VARCHAR(50) | | MoMo / VNPay / Thẻ Visa... |
| `payment_status` | VARCHAR(20) | NOT NULL, CHECK | `pending` / `paid` / `refunded` / `partial` |
| `order_date` | TIMESTAMP | NOT NULL | Ngày đặt hàng |
| `estimated_delivery` | DATE | | Ngày dự kiến giao |
| `actual_delivery` | DATE | | Ngày giao thực tế |
| `customer_note` | TEXT | | Ghi chú của KH |
| `created_at` | TIMESTAMP | DEFAULT NOW() | |

**Business rules (CHECK constraints):**

| Tên constraint | Điều kiện |
|---|---|
| `chk_refund_status` | Nếu `order_status` ∈ `{cancelled, returned}` → `payment_status` phải là `refunded` |
| `chk_delivered_status` | Nếu `order_status = delivered` → `payment_status` phải là `paid` |

---

### 3. `order_detail` — Chi tiết sản phẩm trong đơn hàng

> **Nguồn dữ liệu:** Tách từ dữ liệu đơn hàng (hỗ trợ đa sản phẩm trên một đơn)

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `order_detail_id` | VARCHAR(15) | **PK** | Mã chi tiết dòng |
| `order_code` | VARCHAR(15) | **FK** → orders | |
| `item_category` | VARCHAR(100) | | Danh mục hàng |
| `product_name` | VARCHAR(500) | | Tên sản phẩm |
| `quantity` | INT | CHECK > 0 | Số lượng |
| `currency` | VARCHAR(10) | DEFAULT 'VND' | Đơn vị tiền tệ |
| `unit_price_foreign` | NUMERIC(18,2) | | Đơn giá ngoại tệ |
| `unit_price_vnd` | BIGINT | | Đơn giá VND |
| `purchase_price_vnd` | BIGINT | | Thành tiền VND |
| `weight_kg` | NUMERIC(10,2) | | Khối lượng |

---

### 4. `payments` — Đối soát thanh toán

> **Nguồn dữ liệu:** Các file `doi_soat_YYYY-MM.csv` (~35 file)

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `payment_id` | VARCHAR(15) | **PK** | Mã giao dịch, VD: `PAY0000034` |
| `order_code` | VARCHAR(15) | **FK** → orders | |
| `customer_code` | VARCHAR(10) | **FK** → customers | |
| `payment_type` | VARCHAR(30) | NOT NULL, CHECK | `full_payment` / `deposit` / `refund` |
| `amount_vnd` | BIGINT | NOT NULL | Số tiền (âm nếu là refund) |
| `payment_method` | VARCHAR(50) | | MoMo / VNPay / Thẻ Visa / Tiền mặt... |
| `payment_date` | TIMESTAMP | NOT NULL | Thời điểm giao dịch |
| `transaction_ref` | VARCHAR(50) | | Mã giao dịch ngân hàng, VD: `TXN598600759` |
| `status` | VARCHAR(20) | NOT NULL, CHECK | `success` / `pending` / `failed` |
| `note` | TEXT | | Ghi chú (VD: "Thanh toán cọc 54%") |
| `is_reconciled` | BOOLEAN | NOT NULL, DEFAULT FALSE | Đã đối soát kế toán? |
| `bank_ref` | VARCHAR(30) | | Mã ngân hàng, VD: `BANK5806583321` |
| `processed_by` | VARCHAR(20) | | Kế toán xử lý, VD: `KT003` |
| `processing_batch` | VARCHAR(30) | | Lô xử lý, VD: `LÔ-2023-01` |
| `created_at` | TIMESTAMP | DEFAULT NOW() | |

---

### 5. `complaints` — Hồ sơ khiếu nại

> **Nguồn dữ liệu:** File `ho_so_khieu_nai_200_case.docx`

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `complaint_id` | VARCHAR(20) | **PK** | Mã khiếu nại, VD: `COMP0001` |
| `order_code` | VARCHAR(15) | **FK** → orders (nullable) | |
| `customer_code` | VARCHAR(10) | **FK** → customers (nullable) | |
| `complaint_type` | VARCHAR(100) | | hàng hỏng / giao trễ / sai hàng... |
| `complaint_status` | VARCHAR(30) | NOT NULL, CHECK | `open` / `processing` / `escalated` / `resolved` / `closed` |
| `escalated_to` | VARCHAR(50) | | Team Lead được escalate |
| `priority` | VARCHAR(10) | CHECK | `low` / `normal` / `high` / `urgent` |
| `description` | TEXT | | Mô tả khiếu nại |
| `resolution` | TEXT | | Cách xử lý |
| `created_at` | TIMESTAMP | DEFAULT NOW() | |
| `resolved_at` | TIMESTAMP | | Thời điểm giải quyết xong |

**Business rule:** Khi `complaint_status = 'resolved'` thì `resolved_at` phải có giá trị (CHECK constraint `chk_resolved_date`).

---

### 6. `shipping_rates` — Bảng giá vận chuyển

> **Nguồn dữ liệu:** 40 file ảnh `bang_gia_*.jpg` (sau OCR)

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `rate_id` | SERIAL | **PK** | Auto-increment |
| `route_origin` | VARCHAR(50) | NOT NULL | Điểm xuất phát: `HCM` / `HN` |
| `route_destination` | VARCHAR(100) | NOT NULL | Điểm đến: Thâm Quyến, Bangkok, Los Angeles... |
| `service_type` | VARCHAR(30) | | Economy / Express / Standard / Air |
| `weight_min_kg` | NUMERIC(10,2) | DEFAULT 0 | Khối lượng tối thiểu |
| `weight_max_kg` | NUMERIC(10,2) | | Khối lượng tối đa |
| `rate_vnd_per_kg` | BIGINT | NOT NULL | Đơn giá VND/kg |
| `effective_date` | DATE | NOT NULL | Ngày áp dụng |
| `source_file` | VARCHAR(255) | | Tên file ảnh gốc |
| `is_active` | BOOLEAN | DEFAULT TRUE | Còn hiệu lực? |
| `created_at` | TIMESTAMP | DEFAULT NOW() | |

**Unique constraint:** `(route_origin, route_destination, service_type, weight_min_kg, effective_date)`

---

### 7. `tier_benefits` — Quyền lợi theo hạng khách hàng

> **Nguồn dữ liệu:** 50 file ảnh `quyen_loi_tier_*.jpg` (sau OCR)

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `benefit_id` | SERIAL | **PK** | Auto-increment |
| `tier_name` | VARCHAR(20) | NOT NULL, CHECK | `Standard` / `Silver` / `Gold` / `VIP` |
| `priority_level` | INT | CHECK 1–4 | 1=Standard, 2=Silver, 3=Gold, 4=VIP |
| `options` | JSONB | | Chi tiết quyền lợi dạng JSON linh hoạt |

---

### 8. `chat_record` — Nhật ký trao đổi với khách hàng

> **Nguồn dữ liệu:** 250 file `trao_doi_*.pdf`

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `id` | SERIAL | **PK** | Auto-increment |
| `customer_code` | VARCHAR(15) | **FK** → customers, NOT NULL | |
| `order_code` | VARCHAR(15) | **FK** → orders (nullable) | |
| `type` | VARCHAR(20) | NOT NULL, CHECK | `question` / `answer` |
| `created_at` | TIMESTAMP | DEFAULT NOW() | |

---

## Tầng 2 — Vector Store (pgvector)

### 9. `document_chunks` — Knowledge Base cho RAG

> Lưu trữ các đoạn văn bản đã được embedding để tìm kiếm ngữ nghĩa

| Cột | Kiểu | Ràng buộc | Mô tả |
|---|---|---|---|
| `chunk_id` | UUID | **PK**, DEFAULT uuid_generate_v4() | |
| `source_file` | VARCHAR(255) | NOT NULL | Tên file gốc |
| `doc_title` | VARCHAR(500) | | Tiêu đề tài liệu |
| `chunk_text` | TEXT | NOT NULL | Đoạn văn bản gốc |
| `chunk_index` | INT | DEFAULT 0 | Thứ tự chunk trong document |
| `embedding` | VECTOR(1536) | NOT NULL | Vector embedding (OpenAI text-embedding-3-small) |
| `ingested_at` | TIMESTAMP | DEFAULT NOW() | Thời điểm nạp vào hệ thống |
| `last_updated` | TIMESTAMP | DEFAULT NOW() | |

**Index:** HNSW với `vector_cosine_ops` — tìm kiếm cosine similarity ~5–10ms với 100k vectors.

```sql
-- Tìm kiếm ngữ nghĩa: top 5 đoạn liên quan đến câu hỏi
SELECT chunk_text, source_file,
       1 - (embedding <=> query_vector) AS similarity
FROM document_chunks
ORDER BY embedding <=> query_vector
LIMIT 5;
```

---

## Tóm tắt quan hệ giữa các bảng

```
customers (1) ──────────────────────────────────────────── (N) orders
    │                                                              │
    │                                                     (N) order_detail
    │                                                              │
    ├── (N) payments ◄──────────────────────────────────────(N) orders
    │
    ├── (N) complaints ◄──────────────────────── (optional) orders
    │
    └── (N) chat_record ◄────────────────────── (optional) orders

tier_benefits        — standalone, không FK, dùng tier_name để join logic
shipping_rates       — standalone, dùng route_name để match với orders.route_name
document_chunks      — isolated vector store, không FK trực tiếp
```

| Quan hệ | Loại | Mô tả |
|---|---|---|
| `customers` → `orders` | 1–N | Một KH có nhiều đơn hàng |
| `orders` → `order_detail` | 1–N | Một đơn chứa nhiều sản phẩm |
| `orders` → `payments` | 1–N | Một đơn có thể có nhiều giao dịch (cọc + thanh toán đủ) |
| `customers` → `payments` | 1–N | Tra cứu lịch sử giao dịch theo KH |
| `orders` → `complaints` | 1–0..1 | Đơn có thể phát sinh khiếu nại |
| `customers` → `complaints` | 1–N | KH có thể có nhiều khiếu nại |
| `customers` → `chat_record` | 1–N | Lịch sử hội thoại với KH |
| `orders` → `chat_record` | 1–N | Trao đổi liên quan đến đơn hàng |

---

## Views hỗ trợ

| View | Mô tả |
|---|---|
| `v_order_payment_summary` | Tổng hợp đơn hàng + thông tin thanh toán mới nhất |
| `v_vip_customers` | Danh sách KH VIP với tổng chi tiêu |
| `v_open_complaints` | Khiếu nại đang mở, sắp xếp theo tier (VIP ưu tiên trước) |
