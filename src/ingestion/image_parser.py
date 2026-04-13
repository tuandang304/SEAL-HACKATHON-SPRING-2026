"""
Parse shipping rate images (JPG) -> shipping_rates table.
Strategy: EasyOCR (local, Vietnamese) -> raw text -> Qwen3-32B (text) -> JSON
"""

import json
import logging
import re
from pathlib import Path

from .fpt_client import chat_completion, LLM_MODEL
from .db import execute_batch

log = logging.getLogger(__name__)

RAW_DIR = Path(__file__).parents[2] / "data" / "raw"
BANG_GIA_DIR = RAW_DIR / "SALE" / "bang_gia_hoa_don"

PARSE_PROMPT_TEMPLATE = """
You are parsing OCR text extracted from a Vietnamese logistics price table.
The image filename is: {filename}
From the filename you can infer: origin={origin}, destination={dest}

OCR text:
---
{ocr_text}
---

Extract ALL shipping rate rows and return a JSON array.
Each element must have these exact fields:
- route_origin: "HCM" or "HN" (from filename context)
- route_destination: destination city name (from filename context)
- service_type: service type if visible (e.g. "Economy", "Express", "Air"), else null
- weight_min_kg: minimum weight in kg (number), 0 if not specified
- weight_max_kg: maximum weight in kg (number), null if no upper limit
- rate_vnd_per_kg: price in VND per kg (integer, remove dots/commas)
- effective_date: date in YYYY-MM-DD format if visible, else null

Return ONLY the JSON array, no explanation.
"""

# Lazy-init EasyOCR reader to avoid loading model on import
_ocr_reader = None


def _get_ocr_reader():
    global _ocr_reader
    if _ocr_reader is None:
        import easyocr
        log.info("Loading EasyOCR model (vi + en)...")
        _ocr_reader = easyocr.Reader(["vi", "en"], gpu=False)
    return _ocr_reader


def _ocr_image(image_path: Path) -> str:
    """Run EasyOCR on image and return joined text.
    Uses PIL -> numpy to handle Unicode filenames (OpenCV limitation on Windows).
    """
    import numpy as np
    from PIL import Image as PILImage

    reader = _get_ocr_reader()
    img_array = np.array(PILImage.open(image_path).convert("RGB"))
    results = reader.readtext(img_array, detail=0, paragraph=True)
    return "\n".join(results)


def _parse_filename_meta(filename: str) -> dict:
    """
    Extract route info from filename like:
      bang_gia_001_HCM___Tham_Quyen.jpg -> origin=HCM, dest=Tham Quyen
    """
    name = Path(filename).stem
    parts = name.split("___")
    origin = None
    dest = None
    if len(parts) == 2:
        left = parts[0]
        dest = parts[1].replace("_", " ")
        if "HCM" in left:
            origin = "HCM"
        elif "HN" in left:
            origin = "HN"
    return {"route_origin": origin, "route_destination": dest}


def _clean_json_response(text: str) -> str:
    """Strip markdown code fences from LLM response."""
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    return text.strip()


def parse_image(image_path: Path) -> list[dict]:
    """OCR image then use LLM to parse into structured rows."""
    meta = _parse_filename_meta(image_path.name)

    try:
        ocr_text = _ocr_image(image_path)
    except Exception as e:
        log.warning(f"{image_path.name}: OCR failed - {e}")
        return []

    if not ocr_text.strip():
        log.warning(f"{image_path.name}: empty OCR result")
        return []

    prompt = PARSE_PROMPT_TEMPLATE.format(
        filename=image_path.name,
        origin=meta.get("route_origin") or "unknown",
        dest=meta.get("route_destination") or "unknown",
        ocr_text=ocr_text[:3000],  # cap to avoid token limits
    )

    try:
        raw = chat_completion([{"role": "user", "content": prompt}])
        cleaned = _clean_json_response(raw)
        rows = json.loads(cleaned)
        if not isinstance(rows, list):
            rows = [rows]
        for row in rows:
            if not row.get("route_origin") and meta.get("route_origin"):
                row["route_origin"] = meta["route_origin"]
            if not row.get("route_destination") and meta.get("route_destination"):
                row["route_destination"] = meta["route_destination"]
            row["source_file"] = image_path.name
        return rows
    except json.JSONDecodeError as e:
        log.warning(f"{image_path.name}: JSON parse error - {e}")
        return []
    except Exception as e:
        log.warning(f"{image_path.name}: LLM parse failed - {e}")
        return []


def load_shipping_rates(limit: int | None = None) -> int:
    """Parse all bang_gia JPG images and insert into shipping_rates."""
    images = sorted(BANG_GIA_DIR.glob("*.jpg"))
    if limit:
        images = images[:limit]
    log.info(f"Processing {len(images)} price table images...")

    all_rows: list[tuple] = []
    for img in images:
        parsed = parse_image(img)
        for row in parsed:
            all_rows.append((
                row.get("route_origin"),
                row.get("route_destination"),
                row.get("service_type"),
                row.get("weight_min_kg") or 0,
                row.get("weight_max_kg"),
                row.get("rate_vnd_per_kg"),
                row.get("effective_date"),
                row.get("source_file"),
            ))
        if parsed:
            log.info(f"  {img.name}: {len(parsed)} rows extracted")

    if not all_rows:
        log.warning("No shipping rate rows extracted from images")
        return 0

    sql = """
        INSERT INTO shipping_rates_v2
            (route_origin, route_destination, service_type,
             weight_min_kg, weight_max_kg, rate_vnd_per_kg,
             effective_date, source_file)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (route_origin, route_destination, service_type, weight_min_kg, effective_date)
        DO NOTHING
    """
    n = execute_batch(sql, all_rows)
    log.info(f"Inserted {n} shipping rate rows")
    return n
