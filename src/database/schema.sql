-- =============================================================
--  RAG DATABASE SCHEMA
--  Hệ thống Hỗ trợ Khách hàng & Quản lý Đơn hàng
--  Tạo ngày: 2026-04-12
-- =============================================================

-- Bật extension pgvector (cần cài sẵn trên PostgreSQL)
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- =============================================================
-- TẦNG 1: RELATIONAL DATABASE
-- =============================================================

-- -------------------------------------------------------
-- Bảng 1: customers — Hồ sơ khách hàng
-- -------------------------------------------------------
CREATE TABLE IF NOT EXISTS customers (
    customer_code       VARCHAR(10)     PRIMARY KEY,            -- VD: KH01413
    customer_name       VARCHAR(255),
    customer_tier       VARCHAR(20)     NOT NULL                -- Bronze / Silver / Gold / VIP
                            CHECK (customer_tier IN ('Standard','Silver','Gold','VIP')),
    region              VARCHAR(100),                           -- Khu vực / tỉnh thành
    lead_source         VARCHAR(100),                           -- Kênh đến: Website, Temu, AliExpress...
    -- email               VARCHAR(255),
    -- phone               VARCHAR(20),
    -- total_spending_vnd  BIGINT          NOT NULL DEFAULT 0,     -- Tổng chi tiêu (cập nhật định kỳ)
    context             TEXT,
    created_at          TIMESTAMP       NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMP       NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_customers_tier
    ON customers(customer_tier);

CREATE INDEX IF NOT EXISTS idx_customers_region
    ON customers(region);

CREATE INDEX IF NOT EXISTS idx_customers_spending
    ON customers(total_spending_vnd DESC);

-- -------------------------------------------------------
-- Bảng 2: orders — Đơn hàng
-- -------------------------------------------------------
CREATE TABLE IF NOT EXISTS orders (
    order_code              VARCHAR(15)     PRIMARY KEY,        -- VD: ORD0000237
    customer_code           VARCHAR(10)     NOT NULL
                                REFERENCES customers(customer_code) ON DELETE RESTRICT,
    sale_staff_id           VARCHAR(20),                        -- Nhân viên phụ trách

    -- Thông tin đơn hàng
    order_type              VARCHAR(20)                         -- Economy / Express / Standard
                                CHECK (order_type IN ('Economy','Express','Standard')),
    order_status            VARCHAR(20)     NOT NULL DEFAULT 'pending'
                                CHECK (order_status IN ('pending','confirmed','delivering','delivered','cancelled','returned')),
    website                 VARCHAR(100),                       -- Nguồn: Amazon, Temu, Lazada...

    -- Giá
    unit_price_foreign      NUMERIC(18,2),
    unit_price_vnd          BIGINT,
    purchase_price_vnd      BIGINT,
    weight_kg               NUMERIC(10,2),

    -- Tuyến đường
    route_name              VARCHAR(100),                       -- VD: HCM - Los Angeles
    province_origin         VARCHAR(100),
    is_international        BOOLEAN         NOT NULL DEFAULT FALSE,
    flight_code             VARCHAR(20),

    -- Phí vận chuyển
    intl_rate_vnd_per_kg    BIGINT          DEFAULT 0,
    shipping_fee_intl       BIGINT          DEFAULT 0,
    shipping_fee_domestic   BIGINT          DEFAULT 0,

    -- Thuế & phí dịch vụ
    customs_pct             NUMERIC(5,4)    DEFAULT 0,
    customs_fee             BIGINT          DEFAULT 0,
    service_fee_pct         NUMERIC(5,4)    DEFAULT 0,
    service_fee             BIGINT          DEFAULT 0,
    insurance_fee           BIGINT          DEFAULT 0,
    repack_fee              BIGINT          DEFAULT 0,

    -- Giảm giá & tổng tiền
    voucher_code            VARCHAR(30),
    discount_amount         BIGINT          DEFAULT 0,
    total_fee_vnd           BIGINT,                             -- Tổng phí phát sinh
    total_payment_vnd       BIGINT,                             -- Tổng tiền KH phải trả

    -- Thanh toán
    payment_method          VARCHAR(50),
    payment_status          VARCHAR(20)     NOT NULL DEFAULT 'pending'
                                CHECK (payment_status IN ('pending','paid','refunded','partial')),

    -- Thời gian
    order_date              TIMESTAMP       NOT NULL,
    estimated_delivery      DATE,
    actual_delivery         DATE,
    customer_note           TEXT,
    created_at              TIMESTAMP       NOT NULL DEFAULT NOW(),

    -- Business rule: đơn hủy/trả lại phải có payment_status = 'refunded'
    CONSTRAINT chk_refund_status CHECK (
        order_status NOT IN ('cancelled', 'returned')
        OR payment_status = 'refunded'
    ),

    -- Đơn hoàn tất khi payment_status = 'paid'
    CONSTRAINT chk_delivered_status CHECK (
        order_status != 'delivered'
        OR payment_status = 'paid'
    )
);

CREATE TABLE IF NOT EXISTS order_detail (
    order_detail_id         VARCHAR(15)     PRIMARY KEY,
    order_code              VARCHAR(15)     NOT NULL
                                REFERENCES orders(order_code) ON DELETE RESTRICT,
    item_category           VARCHAR(100),
    product_name            VARCHAR(500),
    quantity                INT             CHECK (quantity > 0),
    currency                VARCHAR(10)     DEFAULT 'VND',

    unit_price_foreign      NUMERIC(18,2),
    unit_price_vnd          BIGINT,
    purchase_price_vnd      BIGINT,
    weight_kg               NUMERIC(10,2)
);

CREATE INDEX IF NOT EXISTS idx_orders_customer
    ON orders(customer_code);

CREATE INDEX IF NOT EXISTS idx_orders_status
    ON orders(order_status, payment_status);

CREATE INDEX IF NOT EXISTS idx_orders_date
    ON orders(order_date DESC);

CREATE INDEX IF NOT EXISTS idx_orders_staff
    ON orders(sale_staff_id);

CREATE INDEX IF NOT EXISTS idx_orders_payment_status
    ON orders(payment_status);

-- -------------------------------------------------------
-- Bảng 3: payments — Đối soát thanh toán
-- -------------------------------------------------------
CREATE TABLE IF NOT EXISTS payments (
    payment_id          VARCHAR(15)     PRIMARY KEY,            -- VD: PAY0000034
    order_code          VARCHAR(15)     NOT NULL
                            REFERENCES orders(order_code) ON DELETE RESTRICT,
    customer_code       VARCHAR(10)     NOT NULL
                            REFERENCES customers(customer_code) ON DELETE RESTRICT,

    payment_type        VARCHAR(30)     NOT NULL                -- full_payment / deposit / refund
                            CHECK (payment_type IN ('full_payment','deposit','refund')),
    amount_vnd          BIGINT          NOT NULL,               -- Âm nếu là refund
    payment_method      VARCHAR(50),                            -- MoMo / VNPay / Thẻ Visa / Tiền mặt...
    payment_date        TIMESTAMP       NOT NULL,
    transaction_ref     VARCHAR(50),                            -- VD: TXN598600759
    status              VARCHAR(20)     NOT NULL DEFAULT 'success'
                            CHECK (status IN ('success','pending','failed')),
    note                TEXT,

    -- Thông tin đối soát
    is_reconciled         BOOLEAN         NOT NULL DEFAULT FALSE,
    bank_ref       VARCHAR(30),                            -- VD: BANK5806583321
    processed_by       VARCHAR(20),                            -- VD: KT003
    processing_batch           VARCHAR(30),                            -- VD: LÔ-2023-01

    created_at          TIMESTAMP       NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_payments_order
    ON payments(order_code);

CREATE INDEX IF NOT EXISTS idx_payments_customer
    ON payments(customer_code);

CREATE INDEX IF NOT EXISTS idx_payments_date
    ON payments(payment_date DESC);

CREATE INDEX IF NOT EXISTS idx_payments_doi_soat
    ON payments(da_doi_soat);

CREATE INDEX IF NOT EXISTS idx_payments_dot_xu_ly
    ON payments(dot_xu_ly);

-- -------------------------------------------------------
-- Bảng 4: complaints — Hồ sơ khiếu nại
-- -------------------------------------------------------
CREATE TABLE IF NOT EXISTS complaints (
    complaint_id        VARCHAR(20)     PRIMARY KEY,            -- VD: COMP0001
    order_code          VARCHAR(15)
                            REFERENCES orders(order_code) ON DELETE SET NULL,
    customer_code       VARCHAR(10)
                            REFERENCES customers(customer_code) ON DELETE SET NULL,

    complaint_type      VARCHAR(100),                           -- hàng hỏng / giao trễ / sai hàng...
    complaint_status    VARCHAR(30)     NOT NULL DEFAULT 'open'
                            CHECK (complaint_status IN ('open','processing','escalated','resolved','closed')),
    escalated_to        VARCHAR(50),                            -- Team Lead được chuyển đến
    priority            VARCHAR(10)     DEFAULT 'normal'
                            CHECK (priority IN ('low','normal','high','urgent')),
    description         TEXT,
    resolution          TEXT,

    created_at          TIMESTAMP       NOT NULL DEFAULT NOW(),
    resolved_at         TIMESTAMP,

    -- Khách VIP phải escalate nếu chưa resolved trong 24h (logic ở app layer)
    CONSTRAINT chk_resolved_date CHECK (
        complaint_status != 'resolved'
        OR resolved_at IS NOT NULL
    )
);

CREATE INDEX IF NOT EXISTS idx_complaints_order
    ON complaints(order_code);

CREATE INDEX IF NOT EXISTS idx_complaints_customer
    ON complaints(customer_code);

CREATE INDEX IF NOT EXISTS idx_complaints_status
    ON complaints(complaint_status);

-- -------------------------------------------------------
-- Bảng 5: shipping_rates — Bảng giá vận chuyển
-- -------------------------------------------------------
CREATE TABLE IF NOT EXISTS shipping_rates (
    rate_id             SERIAL          PRIMARY KEY,
    route_origin        VARCHAR(50)     NOT NULL,               -- HCM / HN
    route_destination   VARCHAR(100)    NOT NULL,               -- Thâm Quyến / Bangkok / Los Angeles...
    service_type        VARCHAR(30),                            -- Economy / Express / Standard / Air
    weight_min_kg       NUMERIC(10,2)   NOT NULL DEFAULT 0,
    weight_max_kg       NUMERIC(10,2),
    rate_vnd_per_kg     BIGINT          NOT NULL,
    effective_date      DATE            NOT NULL,
    source_file         VARCHAR(255),                           -- Tên file ảnh gốc (VD: bang_gia_001...)
    is_active           BOOLEAN         NOT NULL DEFAULT TRUE,
    created_at          TIMESTAMP       NOT NULL DEFAULT NOW(),

    UNIQUE (route_origin, route_destination, service_type, weight_min_kg, effective_date)
);

CREATE INDEX IF NOT EXISTS idx_shipping_route
    ON shipping_rates(route_origin, route_destination);

CREATE INDEX IF NOT EXISTS idx_shipping_service
    ON shipping_rates(service_type);

CREATE INDEX IF NOT EXISTS idx_shipping_active
    ON shipping_rates(is_active, effective_date DESC);

-- -------------------------------------------------------
-- Bảng 6: tier_benefits — Quyền lợi theo hạng khách hàng
-- -------------------------------------------------------
CREATE TABLE IF NOT EXISTS tier_benefits (
    benefit_id          SERIAL          PRIMARY KEY,
    tier_name           VARCHAR(20)     NOT NULL
                            CHECK (tier_name IN ('Standard','Silver','Gold','VIP')),
    priority_level      INT             CHECK (priority_level BETWEEN 1 AND 4),
                                                                -- 1=Standard, 2=Silver, 3=Gold, 4=VIP
    options             JSONB
);

CREATE INDEX IF NOT EXISTS idx_tier_benefits_tier
    ON tier_benefits(tier_name);

-- -------------------------------------------------------
-- Bảng 7: order_conversations — Nhật ký trao đổi với KH
-- -------------------------------------------------------
CREATE TABLE IF NOT EXISTS chat_record (
    id             SERIAL          PRIMARY KEY,
    customer_code          VARCHAR(15)     NOT NULL
                            REFERENCES customers(customer_code) ON DELETE CASCADE,
    order_code          VARCHAR(15)  
                            REFERENCES orders(order_code) ON DELETE CASCADE,
    type                VARCHAR(20)     NOT NULL
                            CHECK (type IN ('question','answer')),   
    created_at          TIMESTAMP       NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_conv_order
    ON order_conversations(order_code);


-- =============================================================
-- TẦNG 2: VECTOR STORE — Knowledge Base (pgvector)
-- =============================================================

-- -------------------------------------------------------
-- Bảng 8: document_chunks — Vector embeddings cho RAG
-- -------------------------------------------------------
CREATE TABLE IF NOT EXISTS document_chunks (
    chunk_id            UUID            PRIMARY KEY DEFAULT uuid_generate_v4(),

    -- Metadata nguồn
    source_file         VARCHAR(255)    NOT NULL,               -- Tên file gốc
    doc_title           VARCHAR(500),                           -- Tiêu đề tài liệu

    -- Nội dung chunk
    chunk_text          TEXT            NOT NULL,               -- Đoạn văn bản gốc
    chunk_index         INT             NOT NULL DEFAULT 0,     -- Thứ tự chunk trong document

    -- Metadata filter (dùng để pre-filter trước vector search)
    -- order_code          VARCHAR(15),                            -- Liên kết đơn hàng (nếu có)
    -- customer_code       VARCHAR(10),                            -- Liên kết khách hàng (nếu có)
    -- tier_relevant       VARCHAR(20)
    --                         CHECK (tier_relevant IN ('Standard','Silver','Gold','VIP') OR tier_relevant IS NULL),
    -- policy_category     VARCHAR(100),                           -- bảo hiểm / hoàn trả / đóng gói...
    -- route_origin        VARCHAR(50),                            -- HCM / HN (với bảng giá)
    -- route_destination   VARCHAR(100),
    -- effective_date      DATE,                                   -- Ngày hiệu lực (với bảng giá)

    -- Vector embedding
    -- Dùng 1024 dims cho Vietnamese_Embedding (FPT AI Factory)
    embedding           VECTOR(1024)    NOT NULL,

    -- Traceability
    ingested_at         TIMESTAMP       NOT NULL DEFAULT NOW(),
    last_updated        TIMESTAMP       NOT NULL DEFAULT NOW()
);

-- HNSW index — tìm kiếm cosine similarity (~5-10ms với 100k vectors)
CREATE INDEX IF NOT EXISTS idx_chunk_embedding_hnsw
    ON document_chunks
    USING hnsw (embedding vector_cosine_ops)
    WITH (m = 16, ef_construction = 64);

-- IVFFlat index — phương án thay thế nếu HNSW chiếm quá nhiều RAM
-- CREATE INDEX IF NOT EXISTS idx_chunk_embedding_ivf
--     ON document_chunks
--     USING ivfflat (embedding vector_cosine_ops)
--     WITH (lists = 100);

-- B-tree indexes cho metadata filtering
CREATE INDEX IF NOT EXISTS idx_chunk_source_type
    ON document_chunks(source_type);

CREATE INDEX IF NOT EXISTS idx_chunk_order
    ON document_chunks(order_code)
    WHERE order_code IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_chunk_policy_cat
    ON document_chunks(policy_category)
    WHERE policy_category IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_chunk_tier
    ON document_chunks(tier_relevant)
    WHERE tier_relevant IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_chunk_route
    ON document_chunks(route_origin, route_destination)
    WHERE route_origin IS NOT NULL;


-- =============================================================
-- VIEW HỖ TRỢ TRUY VẤN RAG
-- =============================================================

-- View: Tổng quan đơn hàng + thanh toán mới nhất
CREATE OR REPLACE VIEW v_order_payment_summary AS
SELECT
    o.order_code,
    o.customer_code,
    c.customer_tier,
    c.customer_name,
    o.order_status,
    o.payment_status,
    o.total_payment_vnd,
    o.sale_staff_id,
    o.order_date,
    o.actual_delivery,
    o.estimated_delivery,
    p.payment_date,
    p.payment_method,
    p.transaction_ref
FROM orders o
JOIN customers c ON o.customer_code = c.customer_code
LEFT JOIN LATERAL (
    SELECT payment_date, payment_method, transaction_ref
    FROM payments
    WHERE order_code = o.order_code
      AND status = 'success'
    ORDER BY payment_date DESC
    LIMIT 1
) p ON TRUE;

-- View: Khách hàng VIP với chi tiêu cao
CREATE OR REPLACE VIEW v_vip_customers AS
SELECT
    customer_code,
    customer_name,
    customer_tier,
    region,
    total_spending_vnd,
    total_spending_vnd / 1000000.0 AS total_spending_million_vnd
FROM customers
WHERE customer_tier = 'VIP'
ORDER BY total_spending_vnd DESC;

-- View: Khiếu nại mở cần xử lý (ưu tiên VIP)
CREATE OR REPLACE VIEW v_open_complaints AS
SELECT
    comp.complaint_id,
    comp.order_code,
    comp.customer_code,
    c.customer_tier,
    comp.complaint_type,
    comp.complaint_status,
    comp.priority,
    comp.escalated_to,
    comp.created_at,
    EXTRACT(EPOCH FROM (NOW() - comp.created_at))/3600 AS hours_open
FROM complaints comp
JOIN customers c ON comp.customer_code = c.customer_code
WHERE comp.complaint_status IN ('open','processing','escalated')
ORDER BY
    CASE c.customer_tier WHEN 'VIP' THEN 1 WHEN 'Gold' THEN 2 WHEN 'Silver' THEN 3 ELSE 4 END,
    comp.created_at ASC;


-- =============================================================
-- DỮ LIỆU SEED — Tier priority
-- =============================================================

INSERT INTO tier_benefits (tier_name, benefit_category, benefit_description, priority_level)
VALUES
    ('VIP',    'Ưu tiên xử lý', 'Khiếu nại VIP được xử lý trong 2 giờ, ưu tiên cao nhất', 4),
    ('Gold',   'Ưu tiên xử lý', 'Khiếu nại Gold được xử lý trong 8 giờ', 3),
    ('Silver', 'Ưu tiên xử lý', 'Khiếu nại Silver được xử lý trong 24 giờ', 2),
    ('Bronze', 'Ưu tiên xử lý', 'Khiếu nại Bronze được xử lý trong 48 giờ', 1)
ON CONFLICT DO NOTHING;
