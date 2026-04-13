"""
Chunk documents and embed using Vietnamese_Embedding (FPT AI Factory).
Insert into document_chunks table.
"""

import logging
import uuid
from pathlib import Path

from llama_index.core.schema import Document
from llama_index.core.node_parser import SentenceSplitter

from .fpt_client import embed_texts, EMBEDDING_MODEL
from .db import execute_batch

log = logging.getLogger(__name__)

CHUNK_SIZE = 512      # tokens
CHUNK_OVERLAP = 64    # tokens
EMBED_BATCH = 32      # texts per API call


def _clean(text: str) -> str:
    """Strip NUL bytes and excessive whitespace from text."""
    return text.replace("\x00", "").strip()


def chunk_documents(docs: list[Document]) -> list[dict]:
    """Split Documents into chunks, return list of dicts with text + metadata."""
    splitter = SentenceSplitter(chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP)
    chunks = []
    for doc in docs:
        nodes = splitter.get_nodes_from_documents([doc])
        for idx, node in enumerate(nodes):
            chunks.append({
                "text": _clean(node.text),
                "source_file": doc.metadata.get("source_file", ""),
                "doc_title": doc.metadata.get("doc_title") or doc.metadata.get("source_file", ""),
                "chunk_index": idx,
                "order_code": doc.metadata.get("order_code"),
                "source_type": doc.metadata.get("source_type", ""),
            })
    log.info(f"Created {len(chunks)} chunks from {len(docs)} documents")
    return chunks


def embed_and_insert(chunks: list[dict]) -> int:
    """Embed chunks in batches and insert into document_chunks."""
    if not chunks:
        return 0

    rows = []
    for i in range(0, len(chunks), EMBED_BATCH):
        batch = chunks[i : i + EMBED_BATCH]
        texts = [_clean(c["text"]) for c in batch]
        log.info(f"Embedding batch {i//EMBED_BATCH + 1}/{(len(chunks)-1)//EMBED_BATCH + 1} ({len(texts)} texts)...")
        try:
            vectors = embed_texts(texts)
        except Exception as e:
            log.error(f"Embedding batch failed: {e}")
            continue

        for chunk, vector in zip(batch, vectors):
            rows.append((
                str(uuid.uuid4()),
                chunk["source_file"],
                chunk["doc_title"],
                chunk["text"],
                chunk["chunk_index"],
                vector,
            ))

    # Use document_chunks_v2 (correct 1024-dim, owned by hieu)
    # Once document_chunks is migrated to VECTOR(1024), swap back.
    sql = """
        INSERT INTO document_chunks_v2
            (chunk_id, source_file, doc_title, chunk_text, chunk_index, embedding)
        VALUES (%s, %s, %s, %s, %s, %s::vector)
        ON CONFLICT (chunk_id) DO NOTHING
    """
    n = execute_batch(sql, rows)
    log.info(f"Inserted {n} document chunks")
    return n


def run_embedding_pipeline(docs: list[Document]) -> int:
    chunks = chunk_documents(docs)
    return embed_and_insert(chunks)
