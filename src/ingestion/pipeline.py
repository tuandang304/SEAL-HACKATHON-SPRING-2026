"""
Main ingestion pipeline CLI.

Usage:
    uv run python -m src.ingestion.pipeline --step all
    uv run python -m src.ingestion.pipeline --step csv
    uv run python -m src.ingestion.pipeline --step docs
    uv run python -m src.ingestion.pipeline --step images [--limit 10]
    uv run python -m src.ingestion.pipeline --step chat
"""

import argparse
import logging
import sys
import time

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
log = logging.getLogger("pipeline")


def step_csv():
    from .csv_loader import load_orders, load_payments
    log.info("=== STEP: CSV → Relational DB ===")
    t = time.time()
    load_orders()
    load_payments()
    log.info(f"CSV step done in {time.time()-t:.1f}s")


def step_docs():
    from .doc_parser import parse_all_docs
    from .embedder import run_embedding_pipeline
    log.info("=== STEP: DOCX/PDF -> Markdown -> Vector DB ===")
    t = time.time()
    docs = parse_all_docs()
    n = run_embedding_pipeline(docs)
    log.info(f"Docs step done: {n} chunks embedded in {time.time()-t:.1f}s")


def step_images(limit: int | None = None):
    from .image_parser import load_shipping_rates
    log.info("=== STEP: Images -> shipping_rates ===")
    t = time.time()
    n = load_shipping_rates(limit=limit)
    log.info(f"Images step done: {n} rows in {time.time()-t:.1f}s")


def step_chat():
    from .chat_loader import load_chat_records
    log.info("=== STEP: Chat logs -> chat_record_v2 ===")
    t = time.time()
    n = load_chat_records()
    log.info(f"Chat step done: {n} rows in {time.time()-t:.1f}s")


def main():
    parser = argparse.ArgumentParser(description="SEAL Hackathon — Data Ingestion Pipeline")
    parser.add_argument(
        "--step",
        choices=["all", "csv", "docs", "images", "chat"],
        default="all",
        help="Which pipeline step to run",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Limit number of images to process (for testing)",
    )
    args = parser.parse_args()

    if args.step in ("all", "csv"):
        step_csv()
    if args.step in ("all", "docs"):
        step_docs()
    if args.step in ("all", "images"):
        step_images(limit=args.limit)
    if args.step in ("all", "chat"):
        step_chat()

    log.info("=== Pipeline complete ===")


if __name__ == "__main__":
    main()
