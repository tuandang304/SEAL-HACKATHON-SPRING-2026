"""
FPT AI Factory API client wrapper.
OpenAI-compatible base URL: https://mkp-api.fptcloud.com
"""

import os
import re
import base64
import httpx
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()

FPT_BASE_URL = os.getenv("FPT_BASE_URL", "https://mkp-api.fptcloud.com")
FPT_API_KEY = os.getenv("FPT_API_KEY", "")
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "Vietnamese_Embedding")
EMBEDDING_DIM = int(os.getenv("EMBEDDING_DIM", "1024"))
LLM_MODEL = os.getenv("LLM_MODEL", "Qwen3-32B")


def get_openai_client() -> OpenAI:
    return OpenAI(api_key=FPT_API_KEY, base_url=FPT_BASE_URL)


def embed_texts(texts: list[str]) -> list[list[float]]:
    """Embed a batch of texts using Vietnamese_Embedding via FPT API."""
    client = get_openai_client()
    response = client.embeddings.create(model=EMBEDDING_MODEL, input=texts)
    return [item.embedding for item in response.data]


def embed_text(text: str) -> list[float]:
    return embed_texts([text])[0]


def _strip_thinking(text: str) -> str:
    """Strip <think>...</think> blocks returned by Qwen3-32B."""
    return re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()


def chat_completion(messages: list[dict], model: str = LLM_MODEL, temperature: float = 0.0) -> str:
    """Call LLM via FPT API (OpenAI-compatible). Strips <think> blocks."""
    client = get_openai_client()
    response = client.chat.completions.create(
        model=model,
        messages=messages,
        temperature=temperature,
    )
    return _strip_thinking(response.choices[0].message.content)


def vision_completion(image_path: str, prompt: str, model: str = LLM_MODEL) -> str:
    """Send an image + prompt to a VLM via FPT API (base64 encoded)."""
    with open(image_path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode("utf-8")

    ext = image_path.lower().rsplit(".", 1)[-1]
    mime = "image/jpeg" if ext in ("jpg", "jpeg") else f"image/{ext}"

    messages = [
        {
            "role": "user",
            "content": [
                {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
                {"type": "text", "text": prompt},
            ],
        }
    ]
    client = get_openai_client()
    response = client.chat.completions.create(model=model, messages=messages, temperature=0.0)
    return _strip_thinking(response.choices[0].message.content)


def rerank(query: str, documents: list[str], top_n: int = 10) -> list[dict]:
    """Rerank documents using bge-reranker-v2-m3 via FPT API."""
    url = f"{FPT_BASE_URL.rstrip('/')}/v1/rerank"
    headers = {"Authorization": f"Bearer {FPT_API_KEY}", "Content-Type": "application/json"}
    payload = {
        "model": "bge-reranker-v2-m3",
        "query": query,
        "documents": documents,
        "top_n": top_n,
    }
    with httpx.Client(timeout=30) as client:
        resp = client.post(url, json=payload, headers=headers)
        resp.raise_for_status()
        return resp.json().get("results", [])
