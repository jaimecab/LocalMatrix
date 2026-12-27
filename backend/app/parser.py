"""PDF parsing with normalized [0..1] top-left bounding boxes and tight quote lookup.

Primary engine: pypdfium2 (Apache-2.0 / BSD-3-Clause, fast, zero-torch, cross-platform).
Optional engine: Docling (auto-detected if installed for deep OCR / complex layouts).
"""

from __future__ import annotations

import hashlib
import logging
import re
import threading
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass
from pathlib import Path

import pypdfium2 as pdfium

logger = logging.getLogger(__name__)
MAX_DOCX_XML_BYTES = 25 * 1024 * 1024  # 25 MB decompressed zip-bomb guard
_OCR_ENGINE_LOCK = threading.Lock()
_RAPIDOCR_INSTANCE = None


def ocr_engine_name() -> str | None:
    """Return installed Apache-2.0 local OCR engine name if importable and usable, or None."""
    try:
        return "rapidocr" if _get_rapidocr() is not None else None
    except Exception:
        return None


def ocr_available() -> bool:
    return ocr_engine_name() is not None


def _get_rapidocr():
    global _RAPIDOCR_INSTANCE
    if _RAPIDOCR_INSTANCE is not None:
        return _RAPIDOCR_INSTANCE
    with _OCR_ENGINE_LOCK:
        if _RAPIDOCR_INSTANCE is None:
            try:
                from rapidocr import RapidOCR
                _RAPIDOCR_INSTANCE = RapidOCR()
            except Exception as exc:
                logger.warning("RapidOCR failed to initialize: %s", exc)
                return None
    return _RAPIDOCR_INSTANCE


def _deskew_pil_image(img, angles: tuple[float, ...] = (-4.0, -3.0, -2.0, -1.0, 0.0, 1.0, 2.0, 3.0, 4.0)):
    """Lightweight horizontal projection-profile deskew for rotated scans (±4°).
    Runs on a downscaled grayscale proxy to pick the sharpest line-row angle.
    """
    import numpy as np
    from PIL import Image

    gray = img.convert("L")
    # Downscale proxy for speed
    scale = min(1.0, 420.0 / max(1, max(gray.width, gray.height)))
    pw = max(64, int(gray.width * scale))
    ph = max(64, int(gray.height * scale))
    proxy = gray.resize((pw, ph), Image.Resampling.BILINEAR)
    arr0 = np.asarray(proxy, dtype=np.float32)
    if float(np.std(arr0)) < 2.0:
        return img, 0.0
    thresh = float(np.percentile(arr0, 25))
    best_angle = 0.0
    best_score = 0.0
    for ang in angles:
        rot = proxy.rotate(ang, resample=Image.Resampling.BILINEAR, fillcolor=255)
        arr = np.asarray(rot, dtype=np.float32)
        ink = (arr < thresh).astype(np.float32)
        proj = ink.sum(axis=1)
        # Variance of row sums peaks sharply when horizontal text lines align
        score = float(np.var(proj))
        if score > best_score:
            best_score = score
            best_angle = ang
    if best_score <= 0.0 or abs(best_angle) < 0.5:
        return img, 0.0
    return img.rotate(best_angle, resample=Image.Resampling.BICUBIC, expand=True, fillcolor=(255, 255, 255)), best_angle


def _ocr_page_lines(page) -> list[tuple[dict[str, float], str]]:
    """Render a scanned PDF page to ~200 DPI, deskew, and run local RapidOCR (Apache-2.0)."""
    import numpy as np

    ocr = _get_rapidocr()
    if ocr is None:
        return []
    bmp = page.render(scale=200.0 / 72.0)
    try:
        pil_img = bmp.to_pil().convert("RGB")
    finally:
        bmp.close()
    deskewed, _angle = _deskew_pil_image(pil_img)
    iw = float(max(1, deskewed.width))
    ih = float(max(1, deskewed.height))
    result = ocr(np.asarray(deskewed))
    boxes = getattr(result, "boxes", None)
    txts = getattr(result, "txts", None)
    scores = getattr(result, "scores", None)
    if boxes is None or txts is None:
        return []
    out: list[tuple[dict[str, float], str]] = []
    for idx, (quad, txt) in enumerate(zip(boxes, txts)):
        score = float(scores[idx]) if scores is not None and idx < len(scores) else 1.0
        clean = _normalize_whitespace(str(txt))
        if not clean or score < 0.35:
            continue
        xs = [float(pt[0]) for pt in quad]
        ys = [float(pt[1]) for pt in quad]
        norm_box = {
            "x0": _clamp01(min(xs) / iw),
            "y0": _clamp01(min(ys) / ih),
            "x1": _clamp01(max(xs) / iw),
            "y1": _clamp01(max(ys) / ih),
        }
        out.append((norm_box, clean))
    return out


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


def _pdf_rect_to_norm_topleft(rect: tuple[float, float, float, float], pw: float, ph: float) -> dict[str, float]:
    """Convert PDF bottom-left (left, bottom, right, top) rect to normalized top-left [0..1]."""
    left, bottom, right, top = rect
    x0 = _clamp01(min(left, right) / pw)
    x1 = _clamp01(max(left, right) / pw)
    y0 = _clamp01((ph - max(top, bottom)) / ph)
    y1 = _clamp01((ph - min(top, bottom)) / ph)
    return {"x0": x0, "y0": y0, "x1": x1, "y1": y1}


def _glue_line_fragments(ordered_line: list[tuple[dict[str, float], str]]) -> str:
    """Join left-to-right fragments on one visual line without detaching signs/parentheses."""
    if not ordered_line:
        return ""
    parts: list[str] = [ordered_line[0][1]]
    prev_box = ordered_line[0][0]
    for box, txt in ordered_line[1:]:
        gap_x = box["x0"] - prev_box["x1"]
        prev_txt = parts[-1]
        attach_tight = (
            gap_x <= 0.006
            and (
                prev_txt in {"−", "-", "+", "(", "$", "€", "£"}
                or prev_txt.endswith(("(", "−", "-"))
                or txt in {")", "%", ",", "."}
                or txt.startswith((")", "%"))
            )
        )
        if attach_tight:
            parts[-1] = prev_txt + txt
        else:
            parts.append(txt)
        prev_box = box
    return _normalize_whitespace(" ".join(parts))


def _group_line_rects_into_blocks(
    page_no: int,
    lines: list[tuple[dict[str, float], str]],
    start_idx: int,
) -> list[ParsedBlock]:
    """Cluster PDF text fragments into visual horizontal lines (sorted strictly L->R),
    then merge vertically adjacent aligned lines into coherent paragraph blocks.
    This prevents larger-font amounts or Unicode minus signs with slight baseline offsets
    from jumping ahead of their row label or detaching from their digits.
    """
    if not lines:
        return []

    # Step 1: Cluster fragments into visual horizontal lines by vertical center / overlap
    by_y = sorted(lines, key=lambda item: ((item[0]["y0"] + item[0]["y1"]) * 0.5, item[0]["x0"]))
    visual_lines: list[list[tuple[dict[str, float], str]]] = []
    for box, txt in by_y:
        yc = (box["y0"] + box["y1"]) * 0.5
        bh = max(0.006, box["y1"] - box["y0"])
        if not visual_lines:
            visual_lines.append([(dict(box), txt)])
            continue
        cur_line = visual_lines[-1]
        ref_y0 = min(b["y0"] for b, _ in cur_line)
        ref_y1 = max(b["y1"] for b, _ in cur_line)
        ref_yc = (ref_y0 + ref_y1) * 0.5
        ref_h = max(0.006, ref_y1 - ref_y0)
        tol = max(0.008, min(bh, ref_h) * 0.65)
        overlap = min(box["y1"], ref_y1) - max(box["y0"], ref_y0)
        if abs(yc - ref_yc) <= tol or overlap > 0.25 * min(bh, ref_h):
            cur_line.append((dict(box), txt))
        else:
            visual_lines.append([(dict(box), txt)])

    # Sort inside every visual line strictly left-to-right and split far-apart columns into same-row blocks
    row_entries: list[tuple[dict[str, float], str]] = []
    for vline in visual_lines:
        vline.sort(key=lambda item: item[0]["x0"])
        # Keep the entire visual row together when grouping horizontal label-value pairs
        # (e.g. "Base neta   −45,00 EUR") so sign and label remain associated in L->R order.
        merged_box = {
            "x0": min(b["x0"] for b, _ in vline),
            "y0": min(b["y0"] for b, _ in vline),
            "x1": max(b["x1"] for b, _ in vline),
            "y1": max(b["y1"] for b, _ in vline),
        }
        row_text = _glue_line_fragments(vline)
        if row_text:
            row_entries.append((merged_box, row_text))

    # Step 2: Merge narrow consecutive paragraph lines into multi-line blocks,
    # while keeping full-width key-value rows (spanning wide x-range) as clean separate rows.
    groups: list[tuple[dict[str, float], list[str]]] = []
    for box, txt in row_entries:
        if not groups:
            groups.append((dict(box), [txt]))
            continue
        prev_box, prev_texts = groups[-1]
        dy = box["y0"] - prev_box["y1"]
        prev_h = max(0.008, prev_box["y1"] - prev_box["y0"])
        is_wide_row = (box["x1"] - box["x0"]) > 0.55 or (prev_box["x1"] - prev_box["x0"]) > 0.55
        x_overlap = not (box["x1"] < prev_box["x0"] - 0.08 or box["x0"] > prev_box["x1"] + 0.08)
        next_line = (not is_wide_row) and (-0.006 <= dy <= max(0.018, prev_h * 1.35)) and x_overlap
        if next_line:
            prev_box["x0"] = min(prev_box["x0"], box["x0"])
            prev_box["y0"] = min(prev_box["y0"], box["y0"])
            prev_box["x1"] = max(prev_box["x1"], box["x1"])
            prev_box["y1"] = max(prev_box["y1"], box["y1"])
            prev_texts.append(txt)
        else:
            groups.append((dict(box), [txt]))

    blocks: list[ParsedBlock] = []
    idx = start_idx
    for box, texts in groups:
        merged = _normalize_whitespace(" ".join(texts))
        if not merged:
            continue
        blocks.append(
            ParsedBlock(
                page_no=page_no,
                block_idx=idx,
                text=merged,
                x0=box["x0"],
                y0=box["y0"],
                x1=box["x1"],
                y1=box["y1"],
            )
        )
        idx += 1
    return blocks


def _parse_with_pypdfium(filepath: Path, allow_ocr: bool = True) -> tuple[int, list[ParsedBlock], bool]:
    blocks: list[ParsedBlock] = []
    used_ocr = False
    pdf = pdfium.PdfDocument(str(filepath))
    try:
        page_count = len(pdf)
        global_idx = 0
        for p_idx in range(page_count):
            page = pdf[p_idx]
            tp = page.get_textpage()
            try:
                pw, ph = page.get_size()
                pw = float(pw or 1.0)
                ph = float(ph or 1.0)
                n_rects = tp.count_rects()
                raw_lines: list[tuple[dict[str, float], str]] = []
                total_chars = 0
                for r_idx in range(n_rects):
                    rect = tp.get_rect(r_idx)
                    txt = _normalize_whitespace(tp.get_text_bounded(*rect))
                    if not txt:
                        continue
                    total_chars += len(txt)
                    box = _pdf_rect_to_norm_topleft(rect, pw, ph)
                    raw_lines.append((box, txt))
            finally:
                tp.close()

            # Per-page fallback: if native embedded text is empty/tiny (scanned page), run local RapidOCR
            if allow_ocr and total_chars < 20 and ocr_available():
                try:
                    ocr_lines = _ocr_page_lines(page)
                    if ocr_lines:
                        raw_lines = ocr_lines
                        used_ocr = True
                except Exception as exc:
                    logger.exception("OCR fallback failed on %s page %d: %s", filepath.name, p_idx + 1, exc)
            page.close()

            page_blocks = _group_line_rects_into_blocks(p_idx + 1, raw_lines, global_idx)
            # Keep OCR rows individually citable (avoid collapsing single-page scans into 1 giant block)
            if used_ocr and len(raw_lines) > 1 and len(page_blocks) == 1:
                page_blocks = [
                    ParsedBlock(
                        page_no=p_idx + 1,
                        block_idx=global_idx + i,
                        text=txt,
                        x0=box["x0"],
                        y0=box["y0"],
                        x1=box["x1"],
                        y1=box["y1"],
                    )
                    for i, (box, txt) in enumerate(sorted(raw_lines, key=lambda item: (round(item[0]["y0"], 2), item[0]["x0"])))
                ]
            blocks.extend(page_blocks)
            global_idx += len(page_blocks)
        return page_count, blocks, used_ocr
    finally:
        pdf.close()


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
        info = zf.getinfo("word/document.xml")
        if info.file_size > MAX_DOCX_XML_BYTES:
            raise ValueError("DOCX document.xml exceeds 25 MB safety limit.")
        with zf.open(info, "r") as stream:
            xml_bytes = stream.read(MAX_DOCX_XML_BYTES + 1)
        if len(xml_bytes) > MAX_DOCX_XML_BYTES:
            raise ValueError("DOCX document.xml exceeds 25 MB safety limit.")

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

    page_count, blocks, used_ocr = _parse_with_pypdfium(filepath, allow_ocr=(engine != "pypdfium2"))
    used_engine = "pypdfium2+rapidocr" if used_ocr else "pypdfium2"

    # If auto mode still sees no text and docling is available, fall back.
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


def _search_page_normalized(page, needle: str) -> list[dict[str, float]]:
    pw, ph = page.get_size()
    pw = float(pw or 1.0)
    ph = float(ph or 1.0)
    tp = page.get_textpage()
    try:
        searcher = tp.search(needle, match_case=False)
        out: list[dict[str, float]] = []
        while True:
            hit = searcher.get_next()
            if not hit:
                break
            ci, cc = hit
            rc = tp.count_rects(ci, cc)
            for r_idx in range(rc):
                rect = tp.get_rect(r_idx)
                out.append(_pdf_rect_to_norm_topleft(rect, pw, ph))
        return _merge_rects(out)
    finally:
        tp.close()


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

    pdf = pdfium.PdfDocument(str(filepath))
    try:
        n_pages = len(pdf)
        if n_pages == 0:
            return page_no, ([fallback_bbox] if fallback_bbox else [])

        candidate_pages: list[int] = []
        if page_no and 1 <= page_no <= n_pages:
            candidate_pages.append(page_no)
        for p in range(1, n_pages + 1):
            if p not in candidate_pages:
                candidate_pages.append(p)

        if clean_quote:
            quote_variants = [clean_quote]
            # Try Unicode minus <-> ASCII hyphen variants when matching PDF text streams
            if "\u2212" in clean_quote:
                quote_variants.append(clean_quote.replace("\u2212", "-"))
            elif "-" in clean_quote:
                quote_variants.append(clean_quote.replace("-", "\u2212"))

            # 1) Exact quote match on hint page first, then rest
            for p_num in candidate_pages:
                page = pdf[p_num - 1]
                try:
                    rects = []
                    for qv in quote_variants:
                        rects = _search_page_normalized(page, qv)
                        if rects:
                            break
                finally:
                    page.close()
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
                starts = list(range(0, len(words) - window + 1, max(1, (len(words) - window) // 3 or 1)))
                if (len(words) - window) not in starts:
                    starts.append(len(words) - window)
                target_pages = [page_no] if page_no and 1 <= page_no <= n_pages else candidate_pages[:2]
                for p_num in target_pages:
                    page = pdf[p_num - 1]
                    collected: list[dict[str, float]] = []
                    try:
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
                    finally:
                        page.close()
                    if collected:
                        return p_num, _merge_rects(collected)[:8]
    finally:
        pdf.close()

    return page_no, ([fallback_bbox] if fallback_bbox else [])
