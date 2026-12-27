"""PDF parsing with normalized [0..1] top-left bounding boxes and tight quote lookup.

Primary engine: PyMuPDF (fast, zero-torch, cross-platform).
Optional engine: Docling (auto-detected if installed for deep OCR / complex layouts).
"""

from __future__ import annotations

import hashlib
import re
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass
from pathlib import Path

import pymupdf as fitz  # PyMuPDF


@dataclass
class ParsedBlock:
    page_no: int  # 1-indexed
    block_idx: int
    text: str
    x0: float
    y0: float
    x1: float
    y1: float


@dataclass
class ParsedDocument:
    page_count: int
    parser_engine: str
    sha256: str
    blocks: list[ParsedBlock]


def docling_available() -> bool:
    try:
        import docling  # noqa: F401
        return True
    except Exception:
        return False


def compute_sha256(filepath: Path) -> str:
    h = hashlib.sha256()
    with filepath.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _clamp01(v: float) -> float:
    return max(0.0, min(1.0, float(v)))


def _normalize_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _parse_with_pymupdf(filepath: Path) -> tuple[int, list[ParsedBlock]]:
    blocks: list[ParsedBlock] = []
    with fitz.open(str(filepath)) as pdf:
        page_count = len(pdf)
        global_idx = 0
        for p_idx in range(page_count):
            page = pdf[p_idx]
            pw = page.rect.width or 1.0
            ph = page.rect.height or 1.0
            raw_blocks = page.get_text("blocks")
            # Sort top-to-bottom, left-to-right for stable reading order
            raw_blocks = sorted(raw_blocks, key=lambda b: (round(b[1], 1), round(b[0], 1)))
            for b in raw_blocks:
                # b = (x0, y0, x1, y1, text, block_no, block_type)
                if len(b) < 7 or b[6] != 0:
                    continue
                txt = _normalize_whitespace(str(b[4]))
                if not txt:
                    continue
                blocks.append(
                    ParsedBlock(
                        page_no=p_idx + 1,
                        block_idx=global_idx,
                        text=txt,
                        x0=_clamp01(b[0] / pw),
                        y0=_clamp01(b[1] / ph),
                        x1=_clamp01(b[2] / pw),
                        y1=_clamp01(b[3] / ph),
                    )
                )
                global_idx += 1
    return page_count, blocks


def _parse_with_docling(filepath: Path) -> tuple[int, list[ParsedBlock]]:
    from docling.document_converter import DocumentConverter

    converter = DocumentConverter()
    result = converter.convert(str(filepath))
    doc = result.document
    page_sizes: dict[int, tuple[float, float]] = {}
    for p_no, page in doc.pages.items():
        page_sizes[int(p_no)] = (float(page.size.width), float(page.size.height))

    blocks: list[ParsedBlock] = []
    idx = 0
    for item, _level in doc.iterate_items():
        text = _normalize_whitespace(getattr(item, "text", "") or "")
        if not text:
            continue
        prov_list = getattr(item, "prov", None) or []
        if not prov_list:
            continue
        prov = prov_list[0]
        p_no = int(prov.page_no)
        pw, ph = page_sizes.get(p_no, (612.0, 792.0))
        bb = prov.bbox
        # Docling uses BOTTOMLEFT origin by default; convert to TOPLEFT [0..1]
        origin = str(getattr(bb, "coord_origin", "BOTTOMLEFT")).upper()
        if "BOTTOM" in origin:
            top = ph - max(bb.t, bb.b)
            bottom = ph - min(bb.t, bb.b)
        else:
            top = min(bb.t, bb.b)
            bottom = max(bb.t, bb.b)
        left = min(bb.l, bb.r)
        right = max(bb.l, bb.r)
        blocks.append(
            ParsedBlock(
                page_no=p_no,
                block_idx=idx,
                text=text,
                x0=_clamp01(left / pw),
                y0=_clamp01(top / ph),
                x1=_clamp01(right / pw),
                y1=_clamp01(bottom / ph),
            )
        )
        idx += 1

    page_count = max(page_sizes.keys(), default=1)
    return page_count, blocks


def _parse_docx_blocks(filepath: Path) -> tuple[int, list[ParsedBlock]]:
    """Pure-stdlib DOCX parser extracting paragraphs and table rows from word/document.xml."""
    raw_texts: list[str] = []
    with zipfile.ZipFile(filepath, "r") as zf:
        if "word/document.xml" not in zf.namelist():
            return 1, []
        xml_bytes = zf.read("word/document.xml")

    root = ET.fromstring(xml_bytes)
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    body = root.find("w:body", ns)
    if body is None:
        return 1, []

    for child in body:
        tag = child.tag.split("}")[-1]
        if tag == "p":
            txt = "".join(t.text or "" for t in child.findall(".//w:t", ns))
            txt = _normalize_whitespace(txt)
            if txt:
                raw_texts.append(txt)
        elif tag == "tbl":
            for tr in child.findall("w:tr", ns):
                cells = []
                for tc in tr.findall("w:tc", ns):
                    c_txt = "".join(t.text or "" for t in tc.findall(".//w:t", ns))
                    cells.append(_normalize_whitespace(c_txt))
                row_txt = " | ".join(c for c in cells if c)
                if row_txt:
                    raw_texts.append(row_txt)

    if not raw_texts:
        return 1, []

    step = 1.0 / max(len(raw_texts), 1)
    blocks = [
        ParsedBlock(
            page_no=1,
            block_idx=idx,
            text=txt,
            x0=0.05,
            y0=_clamp01(idx * step),
            x1=0.95,
            y1=_clamp01((idx + 1) * step),
        )
        for idx, txt in enumerate(raw_texts)
    ]
    return 1, blocks


def _parse_text_blocks(filepath: Path) -> tuple[int, list[ParsedBlock]]:
    """Parse plain text or Markdown files into paragraph blocks."""
    content = filepath.read_text(encoding="utf-8", errors="replace")
    chunks = [
        _normalize_whitespace(part)
        for part in re.split(r"\r?\n\s*\r?\n", content)
    ]
    chunks = [c for c in chunks if c]
    if not chunks:
        return 1, []
    step = 1.0 / max(len(chunks), 1)
    blocks = [
        ParsedBlock(
            page_no=1,
            block_idx=idx,
            text=txt,
            x0=0.05,
            y0=_clamp01(idx * step),
            x1=0.95,
            y1=_clamp01((idx + 1) * step),
        )
        for idx, txt in enumerate(chunks)
    ]
    return 1, blocks


def parse_document(filepath: Path, engine: str = "auto") -> ParsedDocument:
    """Parse PDF, DOCX, TXT, or Markdown into normalized ParsedBlocks."""
    suffix = filepath.suffix.lower()
    if suffix == ".docx":
        sha = compute_sha256(filepath)
        page_count, blocks = _parse_docx_blocks(filepath)
        return ParsedDocument(
            page_count=page_count,
            parser_engine="docx",
            sha256=sha,
            blocks=blocks,
        )
    if suffix in {".txt", ".md"}:
        sha = compute_sha256(filepath)
        page_count, blocks = _parse_text_blocks(filepath)
        return ParsedDocument(
            page_count=page_count,
            parser_engine="text",
            sha256=sha,
            blocks=blocks,
        )
    return parse_pdf(filepath, engine=engine)


def parse_pdf(filepath: Path, engine: str = "auto") -> ParsedDocument:
    sha = compute_sha256(filepath)
    if engine == "docling" and docling_available():
        page_count, blocks = _parse_with_docling(filepath)
        return ParsedDocument(
            page_count=page_count,
            parser_engine="docling",
            sha256=sha,
            blocks=blocks,
        )

    page_count, blocks = _parse_with_pymupdf(filepath)
    used_engine = "pymupdf"

    # If auto mode encounters a likely scanned PDF (no extracted text) and docling is available, fall back.
    if engine == "auto" and not blocks and docling_available():
        page_count, blocks = _parse_with_docling(filepath)
        used_engine = "docling"

    return ParsedDocument(
        page_count=page_count,
        parser_engine=used_engine,
        sha256=sha,
        blocks=blocks,
    )


def _merge_rects(rects: list[dict[str, float]]) -> list[dict[str, float]]:
    """Merge horizontal fragments on the same visual line into clean highlight boxes."""
    if not rects:
        return []
    ordered = sorted(rects, key=lambda r: (round(r["y0"], 3), r["x0"]))
    merged = [dict(ordered[0])]
    for cur in ordered[1:]:
        prev = merged[-1]
        same_line = abs(cur["y0"] - prev["y0"]) < 0.012 and abs(cur["y1"] - prev["y1"]) < 0.015
        close_x = cur["x0"] <= prev["x1"] + 0.018
        if same_line and close_x:
            prev["x0"] = min(prev["x0"], cur["x0"])
            prev["y0"] = min(prev["y0"], cur["y0"])
            prev["x1"] = max(prev["x1"], cur["x1"])
            prev["y1"] = max(prev["y1"], cur["y1"])
        else:
            merged.append(dict(cur))
    return merged


def _search_page_normalized(page: fitz.Page, needle: str) -> list[dict[str, float]]:
    pw = page.rect.width or 1.0
    ph = page.rect.height or 1.0
    hits = page.search_for(needle, quads=False)
    out = [
        {
            "x0": _clamp01(r.x0 / pw),
            "y0": _clamp01(r.y0 / ph),
            "x1": _clamp01(r.x1 / pw),
            "y1": _clamp01(r.y1 / ph),
        }
        for r in hits
    ]
    return _merge_rects(out)


def _within_block(rect: dict[str, float], block_bbox: dict[str, float] | None) -> bool:
    if not block_bbox:
        return True
    cx = (rect["x0"] + rect["x1"]) / 2
    cy = (rect["y0"] + rect["y1"]) / 2
    pad = 0.04
    return (
        block_bbox["x0"] - pad <= cx <= block_bbox["x1"] + pad
        and block_bbox["y0"] - pad <= cy <= block_bbox["y1"] + pad
    )


def locate_quote_bboxes(
    filepath: Path,
    page_no: int | None,
    quote: str,
    fallback_bbox: dict[str, float] | None = None,
) -> tuple[int | None, list[dict[str, float]]]:
    """Return (resolved_page_no, list of tight normalized [0..1] highlight boxes)."""
    clean_quote = _normalize_whitespace(quote or "")
    if not filepath.exists():
        return page_no, ([fallback_bbox] if fallback_bbox else [])
    if filepath.suffix.lower() != ".pdf":
        return page_no or 1, ([fallback_bbox] if fallback_bbox else [])

    with fitz.open(str(filepath)) as pdf:
        if len(pdf) == 0:
            return page_no, ([fallback_bbox] if fallback_bbox else [])

        candidate_pages: list[int] = []
        if page_no and 1 <= page_no <= len(pdf):
            candidate_pages.append(page_no)
        # Try other pages only if quote isn't found on hint page
        for p in range(1, len(pdf) + 1):
            if p not in candidate_pages:
                candidate_pages.append(p)

        if clean_quote:
            # 1) Exact quote match on hint page first, then rest
            for p_num in candidate_pages:
                page = pdf[p_num - 1]
                rects = _search_page_normalized(page, clean_quote)
                if rects:
                    if p_num == page_no and fallback_bbox:
                        scoped = [r for r in rects if _within_block(r, fallback_bbox)]
                        if scoped:
                            return p_num, scoped
                    return p_num, rects

            # 2) Sliding window distinctive phrase chunks (handles line breaks / ellipses)
            words = [w for w in re.split(r"\s+", clean_quote) if w]
            for window in (8, 6, 4, 3):
                if len(words) < window:
                    continue
                # Try chunks starting from the beginning and middle
                starts = list(range(0, len(words) - window + 1, max(1, (len(words) - window) // 3 or 1)))
                if (len(words) - window) not in starts:
                    starts.append(len(words) - window)
                for p_num in ([page_no] if page_no and 1 <= page_no <= len(pdf) else candidate_pages[:2]):
                    page = pdf[p_num - 1]
                    collected: list[dict[str, float]] = []
                    for s in starts:
                        phrase = " ".join(words[s : s + window]).strip(".,;:()[]{}\"'")
                        if len(phrase) < 6:
                            continue
                        rects = _search_page_normalized(page, phrase)
                        if fallback_bbox:
                            scoped = [r for r in rects if _within_block(r, fallback_bbox)]
                            rects = scoped or rects
                        if rects:
                            collected.extend(rects)
                    if collected:
                        # Deduplicate overlapping boxes
                        return p_num, _merge_rects(collected)[:8]

    return page_no, ([fallback_bbox] if fallback_bbox else [])
