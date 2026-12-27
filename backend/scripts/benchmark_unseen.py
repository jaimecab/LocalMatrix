"""Unseen hold-out PDF benchmark for LocalMatrix (zero overlap with demo docs or templates).

Generates 4 unseen international PDFs (UK GBP invoice, US USD invoice with +$100 math error,
Tokyo MSA, Zurich warehouse lease) in a temporary directory and scores strict ground truth.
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

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import db  # noqa: E402
from app.llm import extract_cell  # noqa: E402
from app.parser import parse_document  # noqa: E402
from app.retrieval import select_relevant_blocks  # noqa: E402
from app.templates import get_template  # noqa: E402
from app.validator import evaluate_project_validations, parse_number  # noqa: E402


def _write_lines_pdf(path: Path, title: str, lines: list[str]) -> None:
    c = canvas.Canvas(str(path), pagesize=A4)
    w, h = A4
    y = h - 24 * mm
    c.setFont("Helvetica-Bold", 15)
    c.drawString(20 * mm, y, title)
    y -= 10 * mm
    c.setFont("Helvetica", 10.5)
    for line in lines:
        if line == "---PAGE---":
            c.showPage()
            y = h - 24 * mm
            c.setFont("Helvetica", 10.5)
            continue
        if y < 25 * mm:
            c.showPage()
            y = h - 24 * mm
            c.setFont("Helvetica", 10.5)
        c.drawString(20 * mm, y, line)
        y -= 7 * mm
    c.save()


def generate_unseen_corpus(root: Path) -> tuple[Path, Path]:
    inv_dir = root / "invoices"
    ctr_dir = root / "contracts"
    inv_dir.mkdir(parents=True, exist_ok=True)
    ctr_dir.mkdir(parents=True, exist_ok=True)

    _write_lines_pdf(
        inv_dir / "Unseen_Invoice_London_GBP.pdf",
        "TAX STATEMENT / INVOICE",
        [
            "Seller: Thames Cloud Analytics Ltd",
            "Supplier VAT Reg: GB884120934",
            "Reference: UK-9941",
            "Date Issued: 2026-07-12",
            "Recipient: Northgate Publishing plc (VAT: GB112233445)",
            "",
            "Description: Quarterly telemetry hosting and archive retention",
            "Net Value: GBP 3,200.00",
            "VAT (20%): GBP 640.00",
            "Withholding / Retention: GBP 0.00",
            "Grand Amount Payable: GBP 3,840.00",
        ],
    )

    # Deliberate +$100.00 billing error: 5000 + 412.50 - 250 = 5162.50, billed 5262.50
    _write_lines_pdf(
        inv_dir / "Unseen_Invoice_Austin_USD_Error.pdf",
        "COMMERCIAL BILLING STATEMENT",
        [
            "From: LoneStar Structural Engineering LLC",
            "EIN: 74-2981140",
            "Bill No: US-4410",
            "Statement Date: 2026-08-03",
            "Customer: RedRiver Logistics Inc (EIN: 75-0099112)",
            "",
            "Services: Load-bearing inspection and seismic certification",
            "Subtotal: $5,000.00",
            "Sales Tax: $412.50",
            "Withholding: $250.00",
            "Balance Due: $5,262.50",
        ],
    )

    _write_lines_pdf(
        ctr_dir / "Unseen_MSA_Tokyo_Japan.pdf",
        "MASTER SERVICES AGREEMENT",
        [
            "This Master Services Agreement is entered into on 2026-07-01 between",
            "Kurokawa Robotics K.K. (Service Provider) and Pacific Retail Group (Client).",
            "",
            "Annual Fee: USD 92,000.00 payable in semi-annual installments.",
            "Term: Initial agreement term runs until Expires: 2028-06-30.",
            "---PAGE---",
            "Renewal Clause: Auto-renewal: Yes (45 days prior written notice required to opt out).",
            "Early Termination: Client may terminate with 60 days notice subject to 15% break fee.",
            "Liability Cap: Aggregate liability shall not exceed 12 months of fees paid.",
            "Governing Law: Japan. Disputes shall be resolved in Tokyo District Court.",
        ],
    )

    _write_lines_pdf(
        ctr_dir / "Unseen_Lease_Zurich_Switzerland.pdf",
        "COMMERCIAL WAREHOUSE LEASE",
        [
            "Landlord: Helvetia Real Estate AG",
            "Tenant: Alpine Distribution GmbH",
            "Property: Industriestrasse 88, Zurich",
            "Annual Rent: CHF 120,000.00",
            "Expires: 2030-12-31",
            "---PAGE---",
            "Renewal: Auto-renewal: No. Renewal requires written addendum signed by both parties.",
            "Break Fee: Termination prior to maturity incurs six months base rent.",
            "Liability Cap: Limited to CHF 250,000.00 per contract year.",
            "Governing Law: Switzerland.",
        ],
    )
    return inv_dir, ctr_dir


INVOICE_TRUTH = {
    "Unseen_Invoice_London_GBP.pdf": {
        "Vendor": "thames cloud",
        "Tax ID / NIF": "gb884120934",
        "Invoice #": "uk-9941",
        "Issue Date": "2026-07-12",
        "Subtotal": 3200.0,
        "VAT": 640.0,
        "Withholding": 0.0,
        "Total": 3840.0,
    },
    "Unseen_Invoice_Austin_USD_Error.pdf": {
        "Vendor": "lonestar structural",
        "Tax ID / NIF": "74-2981140",
        "Invoice #": "us-4410",
        "Issue Date": "2026-08-03",
        "Subtotal": 5000.0,
        "VAT": 412.5,
        "Withholding": 250.0,
        "Total": 5262.5,
    },
}

CONTRACT_TRUTH = {
    "Unseen_MSA_Tokyo_Japan.pdf": {
        "Counterparty": "kurokawa",
        "Annual Value": 92000.0,
        "Expiration Date": "2028-06-30",
        "Auto-Renewal": "45",
        "Governing Law": "japan",
    },
    "Unseen_Lease_Zurich_Switzerland.pdf": {
        "Counterparty": "helvetia",
        "Annual Value": 120000.0,
        "Expiration Date": "2030-12-31",
        "Auto-Renewal": "no",
        "Governing Law": "switzerland",
    },
}


def _strict_match(value: str, num: float | None, expected: str | float) -> bool:
    if isinstance(expected, (int, float)):
        if num is not None:
            return abs(num - float(expected)) <= 0.05
        p = parse_number(value or "")
        return p is not None and abs(p - float(expected)) <= 0.05
    return re.search(r"\b" + re.escape(expected.lower()) + r"\b", (value or "").lower()) is not None


async def benchmark_model(model: str, base_url: str) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        inv_dir, ctr_dir = generate_unseen_corpus(root)
        test_db = root / "unseen.db"
        db.init_db(test_db)

        total_cells = 0
        bbox_hits = 0
        errors = 0
        truth_checked = 0
        truth_correct = 0
        math_audit_ok = False
        t0 = time.perf_counter()

        for pack, doc_dir, truth_map in [
            ("invoices", inv_dir, INVOICE_TRUTH),
            ("contracts", ctr_dir, CONTRACT_TRUTH),
        ]:
            tpl = get_template(pack)
            assert tpl is not None
            with db.get_conn(test_db) as conn:
                pid = int(
                    conn.execute(
                        "INSERT INTO projects (name, template_id, created_at) VALUES (?, ?, '2026-07-01')",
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
                            "VALUES (?, ?, ?, ?, ?, ?, 'ready', '2026-07-01')",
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
                                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'done', 0, 'none', '', '2026-07-01')",
                                (did, cid, res.value, res.normalized_number, res.confidence, res.quote, res.page_no, json.dumps(res.bboxes)),
                            )
                        exp_row = truth_map.get(pdf_path.name, {})
                        if col_name in exp_row:
                            truth_checked += 1
                            if _strict_match(res.value, res.normalized_number, exp_row[col_name]):
                                truth_correct += 1
                            else:
                                print(f"    MISS [{model}] {pdf_path.name} / {col_name}: got={res.value!r} num={res.normalized_number} exp={exp_row[col_name]!r}")
                    except Exception as exc:
                        errors += 1
                        print(f"    ERROR [{model}] {pdf_path.name} / {col_name}: {exc}")

            if pack == "invoices":
                with db.get_conn(test_db) as conn:
                    v_res = evaluate_project_validations(conn, pid)
                    by_name = {}
                    for vr in v_res:
                        fn = conn.execute("SELECT filename FROM documents WHERE id=?", (vr["doc_id"],)).fetchone()["filename"]
                        by_name[fn] = vr["status"]
                    math_audit_ok = (
                        by_name.get("Unseen_Invoice_Austin_USD_Error.pdf") == "mismatch"
                        and by_name.get("Unseen_Invoice_London_GBP.pdf") == "ok"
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
            "math_audit_pass": math_audit_ok,
        }


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--models", nargs="+", default=["gemma3:4b", "qwen2.5-coder:7b"])
    parser.add_argument("--base-url", default="http://127.0.0.1:11434")
    args = parser.parse_args()

    results = []
    for m in args.models:
        print(f"\nBenchmarking {m} on UNSEEN hold-out corpus (4 docs, 30 cells)...")
        r = await benchmark_model(m, args.base_url)
        results.append(r)
        print("  =>", json.dumps(r))

    print("\n| Model | Cells | Elapsed | Sec/Cell | Strict Hold-Out Accuracy | BBox Coverage | Math Audit |")
    print("| :--- | :---: | :---: | :---: | :---: | :---: | :---: |")
    for r in results:
        audit_icon = "2/2 PASS" if r["math_audit_pass"] else "FAIL"
        print(
            f"| `{r['model']}` | {r['total_cells']} | {r['elapsed_s']}s | {r['sec_per_cell']}s | "
            f"**{r['accuracy']}** | {r['bbox_coverage']} | {audit_icon} |"
        )


if __name__ == "__main__":
    asyncio.run(main())
