"""Local-first LLM extraction client (Ollama native JSON Schema + OpenAI-compatible).

Enforces Air-Gap Mode strictly before any outbound HTTP call.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from .config import assert_url_allowed
from .parser import locate_quote_bboxes
from .retrieval import RetrievedBlock

EXTRACTION_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "value": {"type": "string"},
        "normalized_number": {"type": ["number", "null"]},
        "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
        "block_id": {"type": "string"},
        "quote": {"type": "string"},
    },
    "required": ["value", "normalized_number", "confidence", "block_id", "quote"],
    "additionalProperties": False,
}

SYSTEM_PROMPT = (
    "You are LocalMatrix, a strict factual document extraction engine.\n"
    "You will receive numbered document blocks formatted like [B0 | Page 1] text.\n"
    "Extract ONLY the requested field directly from the provided blocks.\n"
    "Rules:\n"
    "1. NEVER guess or invent facts. If absent, set value to 'Not found', confidence to 'low', block_id to '', quote to ''.\n"
    "2. Keep 'value' concise, clean, and formatted for a spreadsheet cell.\n"
    "3. If the field is a currency or numeric amount, set 'normalized_number' to the plain float (no symbols), else null.\n"
    "4. Set 'block_id' to the EXACT block label (e.g. 'B12') where the answer appears.\n"
    "5. Set 'quote' to a short, EXACT verbatim excerpt copied word-for-word from that block (5 to 25 words) containing the answer.\n"
    "6. Return valid JSON matching the requested schema."
)


@dataclass
class ExtractionResult:
    value: str
    normalized_number: float | None
    confidence: str
    quote: str
    page_no: int | None
    bboxes: list[dict[str, float]]


async def list_ollama_models(base_url: str, air_gap_mode: bool = True) -> tuple[bool, list[str]]:
    clean = base_url.rstrip("/")
    try:
        assert_url_allowed(clean, air_gap_mode)
    except PermissionError:
        return False, []
    try:
        async with httpx.AsyncClient(timeout=3.5) as client:
            resp = await client.get(f"{clean}/api/tags")
            if resp.status_code != 200:
                return False, []
            data = resp.json()
            models = [m["name"] for m in data.get("models", []) if isinstance(m, dict) and m.get("name")]
            return True, models
    except Exception:
        return False, []


def _parse_json_payload(raw_text: str) -> dict[str, Any]:
    text = (raw_text or "").strip()
    if not text:
        return {}
    # Strip optional markdown code fences
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.DOTALL | re.IGNORECASE)
    if fence:
        text = fence.group(1).strip()
    try:
        obj = json.loads(text)
        return obj if isinstance(obj, dict) else {}
    except json.JSONDecodeError:
        brace = re.search(r"\{.*\}", text, flags=re.DOTALL)
        if brace:
            try:
                obj = json.loads(brace.group(0))
                return obj if isinstance(obj, dict) else {}
            except json.JSONDecodeError:
                return {}
        return {}


def _coerce_float(val: Any) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        return float(val)
    if isinstance(val, str):
        cleaned = re.sub(r"[^\d,.\-]", "", val.strip())
        if not cleaned or cleaned in {"-", ".", ","}:
            return None
        if "," in cleaned and "." in cleaned:
            if cleaned.rfind(",") > cleaned.rfind("."):
                cleaned = cleaned.replace(".", "").replace(",", ".")
            else:
                cleaned = cleaned.replace(",", "")
        elif "," in cleaned and len(cleaned.split(",")[-1]) in {1, 2}:
            cleaned = cleaned.replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")
        try:
            return float(cleaned)
        except ValueError:
            return None
    return None


async def extract_cell(
    *,
    doc_filepath: Path,
    blocks: list[RetrievedBlock],
    col_name: str,
    col_prompt: str,
    data_type: str,
    provider: str,
    base_url: str,
    model: str,
    api_key: str,
    air_gap_mode: bool,
) -> ExtractionResult:
    if not blocks:
        return ExtractionResult(
            value="No text extracted",
            normalized_number=None,
            confidence="low",
            quote="",
            page_no=None,
            bboxes=[],
        )

    clean_base = base_url.rstrip("/")
    assert_url_allowed(clean_base, air_gap_mode)

    context_lines = [f"[{b.label} | Page {b.page_no}] {b.text}" for b in blocks]
    user_prompt = (
        f"FIELD NAME: {col_name}\n"
        f"FIELD TYPE: {data_type}\n"
        f"INSTRUCTION: {col_prompt}\n\n"
        f"DOCUMENT BLOCKS:\n" + "\n".join(context_lines)
    )

    raw_content = ""
    async with httpx.AsyncClient(timeout=120.0) as client:
        if provider == "ollama":
            payload = {
                "model": model,
                "stream": False,
                "format": EXTRACTION_SCHEMA,
                "options": {"temperature": 0.0, "num_ctx": 8192},
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
                ],
            }
            resp = await client.post(f"{clean_base}/api/chat", json=payload)
            resp.raise_for_status()
            data = resp.json()
            raw_content = str(data.get("message", {}).get("content", ""))
        else:
            endpoint = clean_base if clean_base.endswith("/v1") else f"{clean_base}/v1"
            headers = {"Content-Type": "application/json"}
            if api_key:
                headers["Authorization"] = f"Bearer {api_key}"
            payload = {
                "model": model,
                "temperature": 0.0,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
                ],
            }
            resp = await client.post(f"{endpoint}/chat/completions", headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
            choices = data.get("choices") or []
            if choices:
                raw_content = str(choices[0].get("message", {}).get("content", ""))

    parsed = _parse_json_payload(raw_content)
    value = str(parsed.get("value", "")).strip() or "Not found"
    conf = str(parsed.get("confidence", "low")).strip().lower()
    if conf not in {"high", "medium", "low"}:
        conf = "low"
    block_label = str(parsed.get("block_id", "")).strip().upper()
    quote = str(parsed.get("quote", "")).strip()
    norm_num = _coerce_float(parsed.get("normalized_number"))
    if norm_num is None and data_type in {"currency", "number"} and value.lower() != "not found":
        norm_num = _coerce_float(value)
    # Guard against small local models putting the extracted number in normalized_number while leaving value="Not found"
    if value.lower() == "not found" and norm_num is not None:
        value = f"{norm_num:,.2f}" if data_type == "currency" else (str(int(norm_num)) if norm_num.is_integer() else f"{norm_num:g}")
        if conf == "low" and quote:
            conf = "medium"

    block_map = {b.label.upper(): b for b in blocks}
    matched_block = block_map.get(block_label)
    # Fuzzy match if model returned bare digits like "12" or "[B12]"
    if not matched_block and block_label:
        cleaned_lbl = re.sub(r"[^A-Z0-9]", "", block_label)
        if cleaned_lbl.isdigit():
            cleaned_lbl = f"B{cleaned_lbl}"
        matched_block = block_map.get(cleaned_lbl)

    hint_page = matched_block.page_no if matched_block else None
    fallback_bbox = matched_block.bbox if matched_block else None

    if value.lower() == "not found" and not quote:
        return ExtractionResult(
            value="Not found",
            normalized_number=None,
            confidence="low",
            quote="",
            page_no=None,
            bboxes=[],
        )

    resolved_page, bboxes = locate_quote_bboxes(
        doc_filepath, hint_page, quote or value, fallback_bbox
    )
    return ExtractionResult(
        value=value,
        normalized_number=norm_num,
        confidence=conf,
        quote=quote,
        page_no=resolved_page,
        bboxes=bboxes,
    )
