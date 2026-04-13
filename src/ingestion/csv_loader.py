"""
Load CSV files into relational tables:
  - don_hang_*.csv   → customers, orders, order_detail
  - doi_soat_*.csv   → payments
"""

import os
import re
import glob
import logging
from pathlib import Path

import pandas as pd

from .db import execute_batch, get_cursor

log = logging.getLogger(__name__)

RAW_DIR = Path(__file__).parents[2] / "data" / "raw"
ORDERS_DIR = RAW_DIR / "SALE" / "don_hang_theo_ngay"
PAYMENTS_DIR = RAW_DIR / "SALE" / "doi_soat_thanh_toan"


# ── Helpers ──────────────────────────────────────────────────────────────────

def _na(val):
    """Convert NaN/NaT/empty to None."""
    if pd.isna(val):
        return None
    return val


def _bool_vn(val) -> bool:
    """Convert Vietnamese boolean string to Python bool."""
    if isinstance(val, bool):
        return val
    if isinstance(val, str):
        return val.strip().upper() in ("TRUE", "CÓ", "CO", "YES", "1")
    return bool(val)


# ── Orders + Customers ───────────────────────────────────────────────────────

def load_orders() -> None:
    """Read all don_hang_*.csv and upsert customers, orders, order_detail."""
    csv_files = sorted(ORDERS_DIR.glob("don_hang_*.csv"))
    log.info(f"Found {len(csv_files)} order CSV files")

    all_customers: dict[str, tuple] = {}  # customer_code → row
    order_rows: list[tuple] = []
    detail_rows: list[tuple] = []

    for f in csv_files:
        try:
            df = pd.read_csv(f, encoding="utf-8-sig")
        except Exception as e:
            log.warning(f"Skip {f.name}: {e}")
            continue

        for _, row in df.iterrows():
            ccode = _na(row.get("customer_code"))
            if not ccode:
                continue

            # Customer (deduplicate)
            if ccode not in all_customers:
                all_customers[ccode] = (
                    ccode,
                    _na(row.get("customer_tier")),
                    _na(row.get("province_origin")),
                    _na(row.get("website")),
                )

            # Order
            ocode = _na(row.get("order_code"))
            if not ocode:
                continue

            order_rows.append((
                ocode,
                ccode,
                _na(row.get("order_type")),
                _na(row.get("order_status")),
                _na(row.get("website")),
                _na(row.get("unit_price_foreign")),
                _na(row.get("unit_price_vnd")),
                _na(row.get("purchase_price_vnd")),
                _na(row.get("weight_kg")),
                _na(row.get("route_name")),
                _na(row.get("province_origin")),
                _bool_vn(row.get("is_international", False)),
                _na(row.get("flight_code")),
                _na(row.get("intl_rate_vnd_per_kg")),
                _na(row.get("shipping_fee_intl")),
                _na(row.get("shipping_fee_domestic")),
                _na(row.get("customs_pct")),
                _na(row.get("customs_fee")),
                _na(row.get("service_fee_pct")),
                _na(row.get("service_fee")),
                _na(row.get("insurance_fee")),
                _na(row.get("repack_fee")),
                _na(row.get("voucher_code")),
                _na(row.get("discount_amount")),
                _na(row.get("total_fee_vnd")),
                _na(row.get("total_payment_vnd")),
                _na(row.get("payment_method")),
                _na(row.get("payment_status")),
                _na(row.get("order_date")),
                _na(row.get("estimated_delivery")),
                _na(row.get("actual_delivery")),
                _na(row.get("customer_note")),
            ))

            # Order detail
            item_cat = _na(row.get("item_category"))
            product = _na(row.get("product_name"))
            if item_cat or product:
                detail_id = f"{ocode}-D1"
                detail_rows.append((
                    detail_id,
                    ocode,
                    item_cat,
                    product,
                    _na(row.get("quantity")),
                    _na(row.get("currency")) or "VND",
                    _na(row.get("unit_price_foreign")),
                    _na(row.get("unit_price_vnd")),
                    _na(row.get("purchase_price_vnd")),
                    _na(row.get("weight_kg")),
                ))

    # Insert customers
    customer_sql = """
        INSERT INTO customers (customer_code, customer_tier, region, lead_source)
        VALUES (%s, %s, %s, %s)
        ON CONFLICT (customer_code) DO NOTHING
    """
    n = execute_batch(customer_sql, list(all_customers.values()))
    log.info(f"Inserted {n} customers")

    # Insert orders
    order_sql = """
        INSERT INTO orders (
            order_code, customer_code, order_type, order_status, website,
            unit_price_foreign, unit_price_vnd, purchase_price_vnd, weight_kg,
            route_name, province_origin, is_international, flight_code,
            intl_rate_vnd_per_kg, shipping_fee_intl, shipping_fee_domestic,
            customs_pct, customs_fee, service_fee_pct, service_fee,
            insurance_fee, repack_fee, voucher_code, discount_amount,
            total_fee_vnd, total_payment_vnd, payment_method, payment_status,
            order_date, estimated_delivery, actual_delivery, customer_note
        ) VALUES (
            %s, %s, %s, %s, %s,
            %s, %s, %s, %s,
            %s, %s, %s, %s,
            %s, %s, %s,
            %s, %s, %s, %s,
            %s, %s, %s, %s,
            %s, %s, %s, %s,
            %s, %s, %s, %s
        )
        ON CONFLICT (order_code) DO NOTHING
    """
    n = execute_batch(order_sql, order_rows)
    log.info(f"Inserted {n} orders")

    # Insert order_detail
    detail_sql = """
        INSERT INTO order_detail (
            order_detail_id, order_code, item_category, product_name,
            quantity, currency, unit_price_foreign, unit_price_vnd,
            purchase_price_vnd, weight_kg
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (order_detail_id) DO NOTHING
    """
    n = execute_batch(detail_sql, detail_rows)
    log.info(f"Inserted {n} order_detail rows")


# ── Payments ─────────────────────────────────────────────────────────────────

def load_payments() -> None:
    """Read all doi_soat_*.csv and upsert payments."""
    csv_files = sorted(PAYMENTS_DIR.glob("doi_soat_*.csv"))
    log.info(f"Found {len(csv_files)} payment CSV files")

    payment_rows: list[tuple] = []

    for f in csv_files:
        try:
            df = pd.read_csv(f, encoding="utf-8-sig")
        except Exception as e:
            log.warning(f"Skip {f.name}: {e}")
            continue

        for _, row in df.iterrows():
            pid = _na(row.get("payment_id"))
            ocode = _na(row.get("order_code"))
            ccode = _na(row.get("customer_code"))
            if not all([pid, ocode, ccode]):
                continue

            # Map da_doi_soat (CÓ/KHÔNG) → is_reconciled bool
            is_reconciled = _bool_vn(row.get("da_doi_soat", False))

            payment_rows.append((
                pid,
                ocode,
                ccode,
                _na(row.get("payment_type")) or "full_payment",
                _na(row.get("amount_vnd")),
                _na(row.get("payment_method")),
                _na(row.get("payment_date")),
                _na(row.get("transaction_ref")),
                _na(row.get("status")) or "success",
                _na(row.get("note")),
                is_reconciled,
                _na(row.get("ma_ngan_hang")),
                _na(row.get("ke_toan_xu_ly")),
                _na(row.get("dot_xu_ly")),
            ))

    sql = """
        INSERT INTO payments (
            payment_id, order_code, customer_code,
            payment_type, amount_vnd, payment_method,
            payment_date, transaction_ref, status, note,
            is_reconciled, bank_ref, processed_by, processing_batch
        ) VALUES (
            %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
        )
        ON CONFLICT (payment_id) DO NOTHING
    """
    n = execute_batch(sql, payment_rows)
    log.info(f"Inserted {n} payment rows")
