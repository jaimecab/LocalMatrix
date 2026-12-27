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


def parse_number(raw: str | float | int | None) -> float | None:
    if raw is None:
        return None
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return float(raw)
    text = str(raw).strip()
    if not text or text.lower() in {"not found", "n/a", "none", "-"}:
        return None
    cleaned = re.sub(r"[^\d,.\-]", "", text)
    if not cleaned or cleaned in {"-", ".", ","}:
        return None
    if "," in cleaned and "." in cleaned:
        if cleaned.rfind(",") > cleaned.rfind("."):
            cleaned = cleaned.replace(".", "").replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")
    elif "," in cleaned:
        parts = cleaned.split(",")
        if len(parts) == 2 and len(parts[1]) in {1, 2}:
            cleaned = cleaned.replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")
    try:
        return float(cleaned)
    except ValueError:
        return None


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
            if "id" not in slug and "nif" not in slug:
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
