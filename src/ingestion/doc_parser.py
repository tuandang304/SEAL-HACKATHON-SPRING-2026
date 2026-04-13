"""
Parse DOCX and PDF files → plain text (saved as .md in data/processed/).
Uses LlamaIndex readers.
"""

import logging
from pathlib import Path

from llama_index.core import SimpleDirectoryReader
from llama_index.core.schema import Document

log = logging.getLogger(__name__)

RAW_DIR = Path(__file__).parents[2] / "data" / "raw"
PROCESSED_DIR = Path(__file__).parents[2] / "data" / "processed"


def _save_markdown(text: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(text, encoding="utf-8")


def parse_docx_files() -> list[Document]:
    """Parse all DOCX policy files → Document list + save .md files."""
    src = RAW_DIR / "chinh_sach_cong_ty"
    docs = SimpleDirectoryReader(
        input_dir=str(src),
        required_exts=[".docx"],
        recursive=False,
    ).load_data()

    for doc in docs:
        stem = Path(doc.metadata.get("file_name", "unknown")).stem
        dest = PROCESSED_DIR / "chinh_sach_cong_ty" / f"{stem}.md"
        _save_markdown(doc.text, dest)
        doc.metadata["source_type"] = "policy_docx"
        doc.metadata["source_file"] = Path(doc.metadata.get("file_name", "")).name

    log.info(f"Parsed {len(docs)} DOCX files from {src}")
    return docs


def parse_policy_pdfs() -> list[Document]:
    """Parse SALE/chinh_sach PDFs."""
    src = RAW_DIR / "SALE" / "chinh_sach"
    docs = SimpleDirectoryReader(
        input_dir=str(src),
        required_exts=[".pdf"],
        recursive=False,
    ).load_data()

    for doc in docs:
        stem = Path(doc.metadata.get("file_name", "unknown")).stem
        dest = PROCESSED_DIR / "sale_chinh_sach" / f"{stem}.md"
        _save_markdown(doc.text, dest)
        doc.metadata["source_type"] = "policy_pdf"
        doc.metadata["source_file"] = Path(doc.metadata.get("file_name", "")).name

    log.info(f"Parsed {len(docs)} policy PDFs")
    return docs


def parse_chat_pdfs() -> list[Document]:
    """Parse SALE/nhat_ky_trao_doi PDFs (conversation logs)."""
    src = RAW_DIR / "SALE" / "nhat_ky_trao_doi"
    docs = SimpleDirectoryReader(
        input_dir=str(src),
        required_exts=[".pdf"],
        recursive=False,
    ).load_data()

    for doc in docs:
        fname = Path(doc.metadata.get("file_name", "")).name
        stem = Path(fname).stem
        dest = PROCESSED_DIR / "nhat_ky_trao_doi" / f"{stem}.md"
        _save_markdown(doc.text, dest)
        doc.metadata["source_type"] = "chat_log"
        doc.metadata["source_file"] = fname

        # Extract order_code from filename: trao_doi_XXXX_ORD0000000.pdf
        parts = stem.split("_")
        for part in parts:
            if part.startswith("ORD"):
                doc.metadata["order_code"] = part
                break

    log.info(f"Parsed {len(docs)} chat log PDFs")
    return docs


def parse_all_docs() -> list[Document]:
    """Parse all document types. Return combined list."""
    docs = []
    docs.extend(parse_docx_files())
    docs.extend(parse_policy_pdfs())
    docs.extend(parse_chat_pdfs())
    log.info(f"Total documents parsed: {len(docs)}")
    return docs
