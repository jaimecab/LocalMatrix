"""Reproducible ground-truth benchmark harness for local Ollama models on LocalMatrix.

Usage:
    python backend/scripts/benchmark_models.py --models gemma3:4b qwen2.5-coder:7b
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
import tempfile
import time
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import db  # noqa: E402
from app.llm import extract_cell  # noqa: E402
from app.parser import parse_document  # noqa: E402
from app.retrieval import select_relevant_blocks  # noqa: E402
from app.templates import get_template  # noqa: E402
from app.validator import evaluate_project_validations  # noqa: E402
from scripts.generate_demo_pdfs import CONTRACTS_DIR, INVOICES_DIR, generate_all  # noqa: E402

INVOICE_TRUTH = {
    "INV-2026-001_CloudVortex.pdf": {
        "Vendor": "cloudvortex",
        "Tax ID / NIF": "b91234567",
        "Invoice #": "inv-2026-001",
        "Issue Date": "2026-01-31",
        "Subtotal": 1000.0,
        "VAT": 210.0,
        "Withholding": 0.0,
        "Total": 1210.0,
    },
    "INV-2026-002_ElenaMorales.pdf": {
        "Vendor": "elena morales",
        "Tax ID / NIF": "44219876k",
        "Invoice #": "inv-2026-002",
        "Issue Date": "2026-02-14",
        "Subtotal": 1600.0,
        "VAT": 336.0,
        "Withholding": 240.0,
        "Total": 1696.0,
    },
    "INV-2026-003_SolisPrint.pdf": {
        "Vendor": "solis print",
        "Tax ID / NIF": "a28456789",
        "Invoice #": "inv-2026-003",
        "Issue Date": "2026-02-22",
        "Subtotal": 850.0,
        "VAT": 178.5,
        "Withholding": 0.0,
        "Total": 1028.5,
    },
    "INV-2026-004_MeridianDesign.pdf": {
        "Vendor": "meridian design",
        "Tax ID / NIF": "51990823p",
        "Invoice #": "inv-2026-004",
        "Issue Date": "2026-03-05",
        "Subtotal": 2000.0,
        "VAT": 420.0,
        "Withholding": 300.0,
        "Total": 2165.0,
    },
    "INV-2026-005_EuroTrain.pdf": {
        "Vendor": "eurotrain",
        "Tax ID / NIF": "b66321987",
        "Invoice #": "inv-2026-005",
        "Issue Date": "2026-03-18",
        "Subtotal": 450.0,
        "VAT": 45.0,
        "Withholding": 0.0,
        "Total": 495.0,
    },
}

CONTRACT_TRUTH = {
    "MSA_ApexCloud_2026.pdf": {
        "Counterparty": "apexcloud",
        "Annual Value": 48000.0,
        "Expiration Date": "2027-01-14",
        "Auto-Renewal": "60",
        "Governing Law": "germany",
    },
    "OfficeLease_MadridCentro_2026.pdf": {
        "Counterparty": "recoletos",
        "Annual Value": 64800.0,
        "Expiration Date": "2029-02-28",
        "Auto-Renewal": "90",
        "Governing Law": "spain",
    },
    "VendorAgreement_NordicLogistics.pdf": {
        "Counterparty": "nordiclogistics",
        "Annual Value": 36000.0,
        "Expiration Date": "2027-01-31",
        "Auto-Renewal": "no",
        "Governing Law": "sweden",
    },
    "SaaS_Enterprise_DataPulse.pdf": {
        "Counterparty": "datapulse",
        "Annual Value": 29400.0,
        "Expiration Date": "2027-03-31",
        "Auto-Renewal": "90",
        "Governing Law": "delaware",
    },
    "Consultancy_IberiaTech_2026.pdf": {
        "Counterparty": "iberiatech",
        "Annual Value": 24000.0,
        "Expiration Date": "2026-10-31",
        "Auto-Renewal": "no",
        "Governing Law": "spain",
    },
}


def _check_match(value: str, num: float | None, expected: str | float) -> bool:
    if isinstance(expected, (int, float)):
        if num is not None:
            return abs(num - float(expected)) <= 0.05
        # Strict numeric extraction fallback (no loose digit-substring matches)
        from app.validator import parse_number
        parsed = parse_number(value or "")
        return parsed is not None and abs(parsed - float(expected)) <= 0.05
    pat = r"\b" + re.escape(expected.lower()) + r"\b"
    if re.search(pat, (value or "").lower()):
        return True
    # Allow adjective form for Spain
    if expected.lower() == "spain" and re.search(r"\bspanish\b", (value or "").lower()):
        return True
    return False


async def benchmark_model(model: str, base_url: str) -> dict:
    if not (INVOICES_DIR / "INV-2026-004_MeridianDesign.pdf").exists():
        generate_all()

    with tempfile.TemporaryDirectory() as tmp:
        test_db = Path(tmp) / "bench.db"
        db.init_db(test_db)

        total_cells = 0
        bbox_hits = 0
        errors = 0
        truth_checked = 0
        truth_correct = 0
        math_audit_ok = False
        t0 = time.perf_counter()

        for pack, doc_dir, truth_map in [
            ("invoices", INVOICES_DIR, INVOICE_TRUTH),
            ("contracts", CONTRACTS_DIR, CONTRACT_TRUTH),
        ]:
            tpl = get_template(pack)
            assert tpl is not None
            with db.get_conn(test_db) as conn:
                pid = int(
                    conn.execute(
                        "INSERT INTO projects (name, template_id, created_at) VALUES (?, ?, '2026-01-01')",
                        (pack, pack),
                    ).lastrowid
                )
                col_ids = {}
                for pos, col in enumerate(tpl["columns"]):
                    cid = int(
                        conn.execute(
                            "INSERT INTO columns (project_id, name, prompt, data_type, position) VALUES (?, ?, ?, ?, ?)",
                            (pid, col["name"], col["prompt"], col["data_type"], pos),
                        ).lastrowid
                    )
                    col_ids[col["name"]] = (cid, col)
                for r in tpl.get("validation_rules", []):
                    conn.execute(
                        "INSERT INTO validation_rules (project_id, name, formula_expr, active) VALUES (?, ?, ?, 1)",
                        (pid, r["name"], r["formula_expr"]),
                    )
                doc_records = []
                for pdf_path in sorted(doc_dir.glob("*.pdf")):
                    parsed = parse_document(pdf_path)
                    did = int(
                        conn.execute(
                            "INSERT INTO documents (project_id, filename, filepath, sha256, page_count, parser_engine, status, created_at) "
                            "VALUES (?, ?, ?, ?, ?, ?, 'ready', '2026-01-01')",
                            (pid, pdf_path.name, str(pdf_path), parsed.sha256, parsed.page_count, parsed.parser_engine),
                        ).lastrowid
                    )
                    for b in parsed.blocks:
                        bid = int(
                            conn.execute(
                                "INSERT INTO blocks (doc_id, page_no, block_idx, text, x0, y0, x1, y1) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                                (did, b.page_no, b.block_idx, b.text, b.x0, b.y0, b.x1, b.y1),
                            ).lastrowid
                        )
                        conn.execute(
                            "INSERT INTO blocks_fts (text, block_id, doc_id) VALUES (?, ?, ?)",
                            (b.text, bid, did),
                        )
                    doc_records.append((did, pdf_path))

            for did, pdf_path in doc_records:
                for col_name, (cid, col) in col_ids.items():
                    total_cells += 1
                    with db.get_conn(test_db) as conn:
                        blocks = select_relevant_blocks(conn, did, col_name, col["prompt"])
                    try:
                        res = await extract_cell(
                            doc_filepath=pdf_path,
                            blocks=blocks,
                            col_name=col_name,
                            col_prompt=col["prompt"],
                            data_type=col["data_type"],
                            provider="ollama",
                            base_url=base_url,
                            model=model,
                            api_key="",
                            air_gap_mode=True,
                        )
                        if res.bboxes:
                            bbox_hits += 1
                        with db.get_conn(test_db) as conn:
                            conn.execute(
                                "INSERT INTO cells (doc_id, col_id, value, normalized_number, confidence, quote, page_no, bbox_json, status, verified, validation_flag, validation_msg, updated_at) "
                                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'done', 0, 'none', '', '2026-01-01')",
                                (did, cid, res.value, res.normalized_number, res.confidence, res.quote, res.page_no, json.dumps(res.bboxes)),
                            )
                        exp_row = truth_map.get(pdf_path.name, {})
                        if col_name in exp_row:
                            truth_checked += 1
                            if _check_match(res.value, res.normalized_number, exp_row[col_name]):
                                truth_correct += 1
                    except Exception as exc:
                        errors += 1
                        print(f"  [{model}] ERROR {pdf_path.name} / {col_name}: {exc}")

            if pack == "invoices":
                with db.get_conn(test_db) as conn:
                    v_res = evaluate_project_validations(conn, pid)
                    by_name = {}
                    for vr in v_res:
                        fn = conn.execute("SELECT filename FROM documents WHERE id=?", (vr["doc_id"],)).fetchone()["filename"]
                        by_name[fn] = vr["status"]
                    math_audit_ok = (
                        by_name.get("INV-2026-004_MeridianDesign.pdf") == "mismatch"
                        and sum(1 for k, v in by_name.items() if k != "INV-2026-004_MeridianDesign.pdf" and v == "ok") == 4
                    )

        elapsed = time.perf_counter() - t0
        return {
            "model": model,
            "total_cells": total_cells,
            "errors": errors,
            "elapsed_s": round(elapsed, 2),
            "sec_per_cell": round(elapsed / max(total_cells, 1), 2),
            "bbox_coverage": f"{bbox_hits}/{total_cells} ({round(100*bbox_hits/max(total_cells,1))}%)",
            "accuracy": f"{truth_correct}/{truth_checked} ({round(100*truth_correct/max(truth_checked,1), 1)}%)",
            "truth_correct": truth_correct,
            "truth_checked": truth_checked,
            "math_audit_pass": math_audit_ok,
        }


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--models", nargs="+", default=["gemma3:4b", "qwen2.5-coder:7b"])
    parser.add_argument("--base-url", default="http://127.0.0.1:11434")
    parser.add_argument("--out", default="")
    args = parser.parse_args()

    results = []
    for m in args.models:
        print(f"Benchmarking {m} (75 cells across 5 invoices + 5 multi-page contracts)...")
        r = await benchmark_model(m, args.base_url)
        results.append(r)
        print("  =>", json.dumps(r))

    print("\n| Model | Cells | Elapsed | Sec/Cell | Ground-Truth Accuracy | BBox Coverage | Math Audit |")
    print("| :--- | :---: | :---: | :---: | :---: | :---: | :---: |")
    for r in results:
        audit_icon = "5/5 PASS" if r["math_audit_pass"] else "FAIL"
        print(
            f"| `{r['model']}` | {r['total_cells']} | {r['elapsed_s']}s | {r['sec_per_cell']}s | "
            f"**{r['accuracy']}** | {r['bbox_coverage']} | {audit_icon} |"
        )

    if args.out:
        Path(args.out).write_text(json.dumps(results, indent=2), encoding="utf-8")


if __name__ == "__main__":
    asyncio.run(main())
