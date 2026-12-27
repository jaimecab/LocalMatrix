"""Hybrid FTS5 + overlap block retrieval so large PDFs fit comfortably in 8 GB VRAM."""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass

STOPWORDS = {
    "the", "and", "for", "that", "this", "with", "from", "are", "was", "were",
    "what", "when", "where", "which", "who", "how", "does", "any", "into", "over",
    "under", "per", "has", "have", "had", "not", "yes", "all", "can", "will",
    "que", "las", "los", "una", "uno", "por", "para", "con", "del", "sin", "sus",
    "como", "cual", "sobre", "entre", "esta", "este", "son", "hay", "extract",
    "value", "exact", "document", "total", "find", "return", "state", "list",
}


@dataclass
class RetrievedBlock:
    label: str  # e.g., B0, B1
    block_id: int
    page_no: int
    block_idx: int
    text: str
    x0: float
    y0: float
    x1: float
    y1: float

    @property
    def bbox(self) -> dict[str, float]:
        return {"x0": self.x0, "y0": self.y0, "x1": self.x1, "y1": self.y1}


def _tokenize(text: str) -> list[str]:
    tokens = re.findall(r"[a-zA-Z0-9áéíóúüñÁÉÍÓÚÜÑ]{2,}", text.lower())
    seen: set[str] = set()
    out: list[str] = []
    for t in tokens:
        if t in STOPWORDS or t in seen:
            continue
        seen.add(t)
        out.append(t)
    return out


def select_relevant_blocks(
    conn: sqlite3.Connection,
    doc_id: int,
    col_name: str,
    col_prompt: str,
    max_chars: int = 9000,
) -> list[RetrievedBlock]:
    rows = conn.execute(
        "SELECT id, page_no, block_idx, text, x0, y0, x1, y1 "
        "FROM blocks WHERE doc_id = ? ORDER BY block_idx ASC",
        (doc_id,),
    ).fetchall()
    if not rows:
        return []

    total_chars = sum(len(r["text"]) for r in rows)
    if total_chars <= max_chars:
        return [
            RetrievedBlock(
                label=f"B{i}",
                block_id=int(r["id"]),
                page_no=int(r["page_no"]),
                block_idx=int(r["block_idx"]),
                text=str(r["text"]),
                x0=float(r["x0"]),
                y0=float(r["y0"]),
                x1=float(r["x1"]),
                y1=float(r["y1"]),
            )
            for i, r in enumerate(rows)
        ]

    # Long document path: FTS5 + lexical overlap scoring
    query_tokens = _tokenize(f"{col_name} {col_prompt}")
    scores: dict[int, float] = {}

    if query_tokens:
        fts_expr = " OR ".join(f'"{t}"*' for t in query_tokens[:12])
        try:
            fts_rows = conn.execute(
                "SELECT block_id, bm25(blocks_fts) AS rank "
                "FROM blocks_fts WHERE blocks_fts MATCH ? AND doc_id = ? "
                "ORDER BY rank ASC LIMIT 40",
                (fts_expr, doc_id),
            ).fetchall()
            for r in fts_rows:
                bid = int(r["block_id"])
                scores[bid] = scores.get(bid, 0.0) + max(0.5, 5.0 - float(r["rank"]))
        except sqlite3.OperationalError:
            pass

    token_set = set(query_tokens)
    by_idx = {i: r for i, r in enumerate(rows)}
    financial_col_re = re.compile(
        r"\b(total|subtotal|base|imponible|vat|iva|igic|tva|mwst|ust|gst|irpf|tax|withhold\w*|retenci[oó]n|balance|amount|importe|due|net)\b",
        re.IGNORECASE,
    )
    is_financial_col = bool(financial_col_re.search(f"{col_name} {col_prompt}"))
    summary_re = re.compile(
        r"\b(total|base\s+imponible|cuota|iva|igic|tva|mwst|ust|gst|irpf|retenci[oó]n|subtotal|vat|tax|grand\s+total|balance\s+due|importe\s+total|resumen)\b",
        re.IGNORECASE,
    )
    total_rows = len(rows)
    max_page = max(int(r["page_no"]) for r in rows)
    tail_window = 5 if max_page > 5 else 10
    for i, r in enumerate(rows):
        bid = int(r["id"])
        txt_lower = str(r["text"]).lower()
        hits = sum(1 for t in token_set if re.search(rf"\b{re.escape(t)}\b", txt_lower))
        if hits:
            scores[bid] = scores.get(bid, 0.0) + hits * 1.5
        # Always boost header blocks (title/parties/invoice metadata)
        if i < 2:
            scores[bid] = scores.get(bid, 0.0) + 1.5
        # Boost final-page summary & totals blocks ONLY for financial/totals columns
        # so long 40-page contracts keep Governing Law / Liability Cap clauses ahead of signature blocks.
        if is_financial_col:
            if int(r["page_no"]) == max_page and i >= max(0, total_rows - tail_window):
                scores[bid] = scores.get(bid, 0.0) + 2.4
            if summary_re.search(txt_lower):
                scores[bid] = scores.get(bid, 0.0) + 1.8

    ranked_indices = sorted(
        range(len(rows)),
        key=lambda i: scores.get(int(rows[i]["id"]), 0.0),
        reverse=True,
    )

    selected_indices: set[int] = set()
    used_chars = 0
    for i in ranked_indices:
        if used_chars >= max_chars:
            break
        for nb in (i, i - 1, i + 1):
            if 0 <= nb < len(rows) and nb not in selected_indices:
                length = len(by_idx[nb]["text"])
                if used_chars + length > max_chars and selected_indices:
                    continue
                selected_indices.add(nb)
                used_chars += length

    ordered = sorted(selected_indices)
    return [
        RetrievedBlock(
            label=f"B{pos}",
            block_id=int(rows[i]["id"]),
            page_no=int(rows[i]["page_no"]),
            block_idx=int(rows[i]["block_idx"]),
            text=str(rows[i]["text"]),
            x0=float(rows[i]["x0"]),
            y0=float(rows[i]["y0"]),
            x1=float(rows[i]["x1"]),
            y1=float(rows[i]["y1"]),
        )
        for pos, i in enumerate(ordered)
    ]
