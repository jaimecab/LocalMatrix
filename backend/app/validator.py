"""Deterministic AST arithmetic validator (NO eval()) for invoice/quote cross-checks."""

from __future__ import annotations

import ast
import operator
import re
import sqlite3
from typing import Any

OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


def slugify_col(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


MISSING_VALUE_MARKERS = {
    "", "not found", "n/a", "none", "-", "—", "–", "pending", "tbd",
    "sin determinar", "pendiente", "pendiente de revision", "pendiente de revisión",
    "to be confirmed", "no text extracted",
}

_MINUS_TRANS = str.maketrans({
    "\u2212": "-",  # Unicode minus sign
    "\u2013": "-",  # en dash
    "\u2014": "-",  # em dash
    "\u00a0": " ",  # NBSP
    "\u202f": " ",  # narrow NBSP
})

# Matches standalone numeric/monetary tokens including optional unary sign,
# thousands separators (dot, comma, or single space before 3 digits), and decimals.
_NUM_TOKEN_RE = re.compile(
    r"(?<![A-Za-z0-9.,])"
    r"(?P<sign>-)?"
    r"\s*"
    r"(?:EUR|USD|GBP|CHF|[$€£])?\s*"
    r"(?P<num>\d{1,3}(?:[.,\s]\d{3})+(?:[.,]\d{1,4})?|\d+(?:[.,]\d{1,4})?)"
    r"(?P<pct>\s*%)?"
    r"(?![A-Za-z0-9])"
)


def _normalize_numeric_token(num_str: str) -> float | None:
    s = num_str.strip()
    if not s:
        return None
    # Collapse space thousands separators (e.g. "1 700,00" or "170 000.50")
    s = re.sub(r"(?<=\d)\s+(?=\d{3}(?:[.,\s]|$))", "", s)
    if " " in s:
        return None
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        parts = s.split(",")
        if len(parts) == 2 and len(parts[1]) in {1, 2}:
            s = s.replace(",", ".")
        elif all(len(p) == 3 for p in parts[1:]):
            s = s.replace(",", "")
        else:
            s = s.replace(",", ".")
    elif "." in s:
        parts = s.split(".")
        if len(parts) > 2 and all(len(p) == 3 for p in parts[1:]):
            s = s.replace(".", "")
    try:
        return float(s)
    except ValueError:
        return None


def parse_number_strict(raw: str | float | int | None) -> tuple[float | None, str | None]:
    """Parse monetary/numeric strings strictly, preserving Unicode minus and accounting
    parentheses, ignoring tax rate percentages when paired with an amount, supporting
    EU/US/space-grouped thousands, and refusing to merge ambiguous multi-amount strings.

    Returns (parsed_float_or_None, reason_if_None_or_ambiguous).
    """
    if raw is None:
        return None, "missing"
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return float(raw), None
    text = str(raw).translate(_MINUS_TRANS).strip()
    if not text:
        return None, "missing"
    low = text.lower()
    if low in MISSING_VALUE_MARKERS:
        return None, "missing"

    # Detect accounting negative parentheses around the full value or around the number itself:
    # e.g. "(45,00 EUR)", "(100,00) EUR", "($1,234.56)"
    paren_negative = bool(
        re.search(r"\(\s*(?:EUR|USD|GBP|CHF|[$€£])?\s*\d[\d.,\s]*(?:\s*(?:EUR|USD|GBP|CHF|[$€£]))?\s*\)", text, re.I)
    )

    # Collect numeric token spans, separating percentage tokens ("21%") from amounts
    amount_tokens: list[tuple[str, bool]] = []
    pct_tokens: list[tuple[str, bool]] = []
    for m in _NUM_TOKEN_RE.finditer(text):
        num_part = m.group("num")
        is_pct = bool(m.group("pct"))
        # Check unary minus either captured inside match or immediately preceding match/currency
        prefix = text[max(0, m.start() - 8) : m.start()]
        is_neg = bool(m.group("sign")) or bool(re.search(r"-\s*(?:EUR|USD|GBP|CHF|[$€£])?\s*$", prefix, re.I))
        # Also detect trailing Unicode/ASCII minus if text is purely like "45,00 EUR -"
        if not is_neg and text.rstrip().endswith("-") and text.count("-") == 1:
            is_neg = True
        if is_pct:
            pct_tokens.append((num_part, is_neg))
        else:
            amount_tokens.append((num_part, is_neg))

    # Ambiguous: multiple distinct monetary/numeric amounts (e.g. "10,00 / 20,00")
    if len(amount_tokens) > 1:
        return None, "ambiguous_multiple_amounts"

    chosen: list[tuple[str, bool]] = amount_tokens if amount_tokens else pct_tokens
    if not chosen:
        return None, "unparseable"

    num_str, is_neg = chosen[0]
    val = _normalize_numeric_token(num_str)
    if val is None:
        return None, "unparseable"
    if (is_neg or paren_negative) and val > 0:
        val = -val
    return val, None


def parse_number(raw: str | float | int | None) -> float | None:
    val, _reason = parse_number_strict(raw)
    return val


def _eval_ast(node: ast.AST, env: dict[str, float]) -> float:
    if isinstance(node, ast.Expression):
        return _eval_ast(node.body, env)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.Name):
        if node.id not in env:
            raise KeyError(f"Unknown column variable: {node.id}")
        return env[node.id]
    if isinstance(node, ast.BinOp) and type(node.op) in OPS:
        left = _eval_ast(node.left, env)
        right = _eval_ast(node.right, env)
        if isinstance(node.op, ast.Div) and right == 0:
            raise ZeroDivisionError("Division by zero in validation rule")
        return float(OPS[type(node.op)](left, right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in OPS:
        return float(OPS[type(node.op)](_eval_ast(node.operand, env)))
    raise ValueError(f"Unsupported expression node: {type(node).__name__}")


def _extract_names(node: ast.AST) -> list[str]:
    return [n.id for n in ast.walk(node) if isinstance(n, ast.Name)]


def _subtracted_names(node: ast.AST, negated: bool = False) -> set[str]:
    """Identify variable names appearing under an odd number of subtractions/unary negations."""
    if isinstance(node, ast.Expression):
        return _subtracted_names(node.body, negated)
    if isinstance(node, ast.Name):
        return {node.id} if negated else set()
    if isinstance(node, ast.UnaryOp):
        if isinstance(node.op, ast.USub):
            return _subtracted_names(node.operand, not negated)
        return _subtracted_names(node.operand, negated)
    if isinstance(node, ast.BinOp):
        if isinstance(node.op, ast.Sub):
            return _subtracted_names(node.left, negated) | _subtracted_names(node.right, not negated)
        if isinstance(node.op, ast.Add):
            return _subtracted_names(node.left, negated) | _subtracted_names(node.right, negated)
        if isinstance(node.op, ast.Mult):
            if isinstance(node.right, ast.Constant) and isinstance(node.right.value, (int, float)) and node.right.value > 0:
                return _subtracted_names(node.left, negated)
            if isinstance(node.left, ast.Constant) and isinstance(node.left.value, (int, float)) and node.left.value > 0:
                return _subtracted_names(node.right, negated)
        if isinstance(node.op, ast.Div):
            if isinstance(node.right, ast.Constant) and isinstance(node.right.value, (int, float)) and node.right.value > 0:
                return _subtracted_names(node.left, negated)
    return set()


def _validate_ast_node(node: ast.AST) -> None:
    """Whitelist strictly safe arithmetic AST nodes (no calls, attributes, subscripts, etc.)."""
    if isinstance(node, ast.Expression):
        _validate_ast_node(node.body)
    elif isinstance(node, ast.Constant):
        if not isinstance(node.value, (int, float)) or isinstance(node.value, bool):
            raise ValueError(f"Only numeric constants are allowed (got {type(node.value).__name__}).")
    elif isinstance(node, ast.Name):
        return
    elif isinstance(node, ast.BinOp) and type(node.op) in OPS:
        _validate_ast_node(node.left)
        _validate_ast_node(node.right)
    elif isinstance(node, ast.UnaryOp) and type(node.op) in OPS:
        _validate_ast_node(node.operand)
    else:
        raise ValueError(f"Unsupported or unsafe expression element: {type(node).__name__}")


def validate_formula_syntax(expr: str) -> tuple[bool, str]:
    """Validate a cross-column arithmetic assertion like 'subtotal + vat - withholding == total'."""
    cleaned = (expr or "").strip()
    if not cleaned:
        return False, "Formula cannot be empty."
    if cleaned.count("==") != 1:
        return False, "Formula must contain exactly one '==' comparison (e.g., subtotal + vat == total)."
    lhs_str, rhs_str = cleaned.split("==", 1)
    lhs_str = lhs_str.strip()
    rhs_str = rhs_str.strip()
    if not lhs_str or not rhs_str:
        return False, "Both sides of '==' must be non-empty arithmetic expressions."
    try:
        lhs_ast = ast.parse(lhs_str, mode="eval")
        rhs_ast = ast.parse(rhs_str, mode="eval")
        _validate_ast_node(lhs_ast)
        _validate_ast_node(rhs_ast)
    except SyntaxError as exc:
        return False, f"Syntax error in formula: {exc.msg}"
    except ValueError as exc:
        return False, str(exc)
    if not _extract_names(rhs_ast):
        return False, "Right-hand side must reference a target column name (e.g., == total)."
    return True, ""


def evaluate_project_validations(
    conn: sqlite3.Connection,
    project_id: int,
    tolerance: float = 0.05,
) -> list[dict[str, Any]]:
    """Evaluate active validation rules across all documents in a project and persist flags."""
    rules = conn.execute(
        "SELECT id, name, formula_expr FROM validation_rules WHERE project_id = ? AND active = 1",
        (project_id,),
    ).fetchall()
    cols = conn.execute(
        "SELECT id, name FROM columns WHERE project_id = ?", (project_id,)
    ).fetchall()
    docs = conn.execute(
        "SELECT id, filename FROM documents WHERE project_id = ?", (project_id,)
    ).fetchall()

    # Reset previous flags before recomputing
    doc_ids = [int(d["id"]) for d in docs]
    if doc_ids:
        placeholders = ",".join("?" for _ in doc_ids)
        conn.execute(
            f"UPDATE cells SET validation_flag='none', validation_msg='' WHERE doc_id IN ({placeholders})",
            doc_ids,
        )

    if not rules or not cols or not docs:
        return []

    slug_to_col_id = {slugify_col(c["name"]): int(c["id"]) for c in cols}
    # Add short aliases for common invoice terms
    alias_map: dict[str, int] = dict(slug_to_col_id)
    for slug, cid in slug_to_col_id.items():
        if "subtotal" in slug or "base" in slug:
            alias_map.setdefault("subtotal", cid)
        if "vat" in slug or "iva" in slug or "tax" in slug:
            if not any(bad in slug for bad in ("id", "nif", "cif", "rate", "withhold", "retenci", "irpf")):
                alias_map.setdefault("vat", cid)
                alias_map.setdefault("tax", cid)
        if "irpf" in slug or "withholding" in slug:
            alias_map.setdefault("withholding", cid)
            alias_map.setdefault("irpf", cid)
        if slug == "total" or slug.startswith("total_"):
            alias_map.setdefault("total", cid)

    results: list[dict[str, Any]] = []
    for doc in docs:
        doc_id = int(doc["id"])
        cell_rows = conn.execute(
            "SELECT id, col_id, value, normalized_number FROM cells WHERE doc_id = ?",
            (doc_id,),
        ).fetchall()
        by_col = {int(r["col_id"]): r for r in cell_rows}

        for rule in rules:
            expr = str(rule["formula_expr"]).strip()
            if "==" not in expr:
                continue
            lhs_str, rhs_str = expr.split("==", 1)
            try:
                lhs_ast = ast.parse(lhs_str.strip(), mode="eval")
                rhs_ast = ast.parse(rhs_str.strip(), mode="eval")
            except SyntaxError:
                continue

            needed_vars = set(_extract_names(lhs_ast)) | set(_extract_names(rhs_ast))
            subtracted_vars = _subtracted_names(lhs_ast)
            env: dict[str, float] = {}
            missing_vars: list[str] = []
            for var in needed_vars:
                cid = alias_map.get(var)
                if cid is None or cid not in by_col:
                    missing_vars.append(var)
                    continue
                row = by_col[cid]
                num = row["normalized_number"]
                if num is None:
                    num = parse_number(row["value"])
                if num is None:
                    # Withholding/IRPF can legitimately be 0 if not listed on corporate invoices
                    if var in {"withholding", "irpf"}:
                        num = 0.0
                    else:
                        missing_vars.append(var)
                        continue
                env[var] = float(num)

            # Guard against double-negation on signed withholding/IRPF lines on standard invoices:
            # e.g. formula "subtotal + vat - withholding == total" when document prints "-150,00 €".
            # Applied after populating env so subtotal sign check is deterministic regardless of set order
            # (skipped on credit notes where subtotal < 0 so negative credit totals stay exact).
            if not missing_vars and env.get("subtotal", 0.0) >= 0.0:
                for var in subtracted_vars:
                    if var in {"withholding", "irpf"} and env.get(var, 0.0) < 0.0:
                        env[var] = abs(env[var])

            rhs_vars = _extract_names(rhs_ast)
            target_col_id = alias_map.get(rhs_vars[0]) if rhs_vars else None
            target_cell = by_col.get(target_col_id) if target_col_id is not None else None

            if missing_vars:
                if target_cell:
                    msg = f"Cannot verify '{rule['name']}': missing {', '.join(sorted(missing_vars))}"
                    conn.execute(
                        "UPDATE cells SET validation_flag='missing', validation_msg=? WHERE id=?",
                        (msg, int(target_cell["id"])),
                    )
                results.append(
                    {
                        "doc_id": doc_id,
                        "rule": rule["name"],
                        "status": "missing",
                        "message": f"Missing: {', '.join(sorted(missing_vars))}",
                    }
                )
                continue

            try:
                expected = _eval_ast(lhs_ast, env)
                actual = _eval_ast(rhs_ast, env)
            except Exception as exc:
                results.append(
                    {
                        "doc_id": doc_id,
                        "rule": rule["name"],
                        "status": "error",
                        "message": str(exc),
                    }
                )
                continue

            diff = actual - expected
            if abs(diff) <= tolerance:
                flag = "ok"
                msg = f"Math verified: expected {expected:,.2f}, document shows {actual:,.2f}"
            else:
                flag = "mismatch"
                msg = f"MATH MISMATCH: expected {expected:,.2f}, billed {actual:,.2f} (diff {diff:+,.2f})"

            if target_cell:
                conn.execute(
                    "UPDATE cells SET validation_flag=?, validation_msg=? WHERE id=?",
                    (flag, msg, int(target_cell["id"])),
                )
            results.append(
                {
                    "doc_id": doc_id,
                    "col_id": target_col_id,
                    "rule": rule["name"],
                    "status": flag,
                    "expected": round(expected, 2),
                    "actual": round(actual, 2),
                    "diff": round(diff, 2),
                    "message": msg,
                }
            )

    return results
