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
from .validator import MISSING_VALUE_MARKERS, parse_number_strict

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
    "1. NEVER guess, calculate, or invent missing values. If absent, pending, or undetermined, set value to 'Not found', normalized_number to null, confidence to 'low', block_id to '', quote to ''.\n"
    "2. Keep 'value' concise, clean, and formatted for a spreadsheet cell, preserving exact negative signs ('-' or parentheses '(amount)') on credit notes/adjustments.\n"
    "3. If the field is a currency or numeric amount, set 'normalized_number' to the plain signed float (negative for credit notes/refunds/parentheses; no currency symbols or % rates), else null.\n"
    "4. Set 'block_id' to the EXACT block label (e.g. 'B12') where the answer appears. For multi-page documents and split tables, prioritize the final page's grand total / summary section over carried-forward page subtotals, prior balances, or unapplied quotes.\n"
    "5. Multi-rate tax invoices (e.g., 4%, 10%, 21% VAT/IVA on the same invoice): extract the printed combined/aggregate summary row (Total Base Imponible, Total IVA / Total Cuota, Retención IRPF, Total Factura). If multiple separate tax rates exist with NO printed combined total, do NOT pick only one rate — return value='Not found', normalized_number=null, confidence='low'.\n"
    "6. Set 'quote' to a short, EXACT verbatim excerpt copied word-for-word from that block (5 to 25 words) containing the answer.\n"
    "7. Return valid JSON matching the requested schema."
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
    parsed, _reason = parse_number_strict(val)
    return parsed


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
    norm_num: float | None = None
    low_val = value.lower().strip()
    is_missing_text = low_val in MISSING_VALUE_MARKERS or any(
        tok in low_val for tok in ("sin determinar", "pendiente", "to be confirmed", "not found")
    )
    if data_type in {"currency", "number"} and not is_missing_text:
        parsed_val, parse_reason = parse_number_strict(value)
        if parse_reason == "ambiguous_multiple_amounts":
            norm_num = None
            conf = "low"
        elif parsed_val is not None:
            # Prefer strictly parsed value from verbatim text/sign over LLM rounding/sign errors
            norm_num = parsed_val
        else:
            norm_num = _coerce_float(parsed.get("normalized_number"))
    elif not is_missing_text:
        norm_num = _coerce_float(parsed.get("normalized_number"))

    # Guard: if the quote explicitly shows a negative/parenthesized amount on a credit note,
    # ensure the sign is preserved even if the model dropped it in 'value'.
    if norm_num is not None and norm_num > 0 and data_type == "currency" and quote:
        q_val, q_reason = parse_number_strict(quote)
        if q_reason is None and q_val is not None and q_val < 0 and abs(abs(q_val) - norm_num) < 0.01:
            norm_num = -norm_num

    # General grounding guard: if a numeric/currency quote explicitly says pending/undetermined
    # or contains no digits at all, refuse to trust a model-fabricated number.
    if not is_missing_text and data_type in {"currency", "number"} and quote:
        ql = quote.lower()
        quote_has_digits = bool(re.search(r"\d", quote))
        quote_is_pending = any(tok in ql for tok in ("sin determinar", "pendiente", "to be confirmed", "tbd", "pending"))
        if not quote_has_digits and (quote_is_pending or norm_num is not None):
            norm_num = None
            value = "Not found"
            conf = "low"
            is_missing_text = True

    # General semantic cross-label guard for withholding/IRPF & VAT/IVA fields (word-boundary regex,
    # EU/international tax terms to prevent false abstentions on valid invoices or substrings like "private"/"renovation").
    if not is_missing_text and data_type in {"currency", "number"} and quote:
        cn_low = col_name.lower()
        ql = quote.lower()
        is_withholding_col = bool(re.search(r"\b(irpf|withhold\w*|retenci[oó]n|retenue|ritenuta|quellensteuer|tds)\b", cn_low))
        if is_withholding_col:
            has_withholding_term = bool(re.search(
                r"\b(irpf|withhold\w*|retenci[oó]n|retenue|ritenuta|quellensteuer|steuerabzug|bronbelasting|tds)\b",
                ql,
            ))
            if not has_withholding_term:
                norm_num = None
                value = "Not found"
                conf = "low"
                is_missing_text = True
        is_vat_col = (
            bool(re.search(r"\b(vat|iva|igic|ipsi|tva|mwst|ust|btw|gst|hst|pst)\b", cn_low))
            and not bool(re.search(r"\b(id|nif|cif|number|rate|pct|percent)\b", cn_low))
        )
        if is_vat_col:
            has_vat_term = bool(re.search(
                r"\b(vat|iva|igic|ipsi|tva|mwst|ust|umsatzsteuer|mehrwertsteuer|btw|gst|hst|pst|cgst|sgst|tax|taxes|cuota|impuesto)\b",
                ql,
            ))
            if not has_vat_term:
                norm_num = None
                value = "Not found"
                conf = "low"
                is_missing_text = True

    # General multi-page guard: if a Subtotal/Base quote explicitly indicates a partial/carried-forward
    # page subtotal, downgrade confidence (handles ES & EN phrasing).
    if not is_missing_text and data_type in {"currency", "number"} and quote:
        ql = quote.lower()
        if any(tok in ql for tok in (
            "suma parcial", "sigue en p", "arrastre", "carried forward", "brought forward",
            "subtotal pagina 1", "subtotal página 1", "subtotal pág. 1", "page 1 subtotal", "subtotal page 1",
        )):
            conf = "low"

    # Guard against small local models putting a fabricated number in normalized_number when value is missing/pending
    if is_missing_text:
        norm_num = None
        if quote:
            # If the quote itself clearly says pending/undetermined, keep abstention clean
            ql = quote.lower()
            if any(tok in ql for tok in ("sin determinar", "pendiente", "to be confirmed", "tbd")):
                conf = "low"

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
