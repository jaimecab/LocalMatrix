"""Independent 10-document hostile stress benchmark for LocalMatrix v0.5.0.

Generates & evaluates (NO hardcoding, real pipeline + real Ollama local model):
  - H01–H04: Rasterized/scanned image-only PDFs (0 embedded text chars!), rotated ±2.1°..±3.8°,
             synthetic Gaussian scan noise + slight contrast washout + JPEG compression.
  - H05–H07: Spanish/EU multi-VAT invoices (4% + 10% + 21% IVA on the same invoice + IRPF withholding,
             both negative & positive printed IRPF, 1 intentional math error, 1 missing combined VAT total).
  - H08–H10: Two-page split-table invoices with Page 1 distractor subtotals & Page 2 grand totals
             (including H10 = scanned rotated 2-page split table!).

Usage:
  python backend/scripts/benchmark_hostile.py --model gemma3:4b
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import tempfile
import time
from io import BytesIO
from pathlib import Path

import numpy as np
import pypdfium2 as pdfium
from PIL import Image, ImageEnhance
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import db  # noqa: E402
from app.llm import extract_cell  # noqa: E402
from app.parser import parse_document  # noqa: E402
from app.retrieval import select_relevant_blocks  # noqa: E402
from app.validator import evaluate_project_validations  # noqa: E402


def _rasterize_to_hostile_scan(src_pdf: Path, dst_pdf: Path, angle: float, noise_sigma: float = 6.0, seed: int = 10) -> None:
    rng = np.random.default_rng(seed)
    doc = pdfium.PdfDocument(str(src_pdf))
    out_c = Canvas(str(dst_pdf), pagesize=A4)
    try:
        for i in range(len(doc)):
            bmp = doc[i].render(scale=200.0 / 72.0)
            pil = bmp.to_pil().convert("RGB")
            bmp.close()
            # Contrast washout + rotation + Gaussian noise + JPEG compression
            pil = ImageEnhance.Contrast(pil).enhance(0.86)
            pil = pil.rotate(angle, resample=Image.Resampling.BICUBIC, fillcolor=(244, 241, 235))
            arr = np.asarray(pil, dtype=np.float32) + rng.normal(0.0, noise_sigma, (pil.height, pil.width, 3))
            arr = np.clip(arr, 0, 255).astype(np.uint8)
            buf = BytesIO()
            Image.fromarray(arr).save(buf, format="JPEG", quality=72)
            buf.seek(0)
            out_c.drawImage(ImageReader(buf), 0, 0, width=A4[0], height=A4[1])
            if i < len(doc) - 1:
                out_c.showPage()
        out_c.save()
    finally:
        doc.close()


def _draw_simple_invoice(path: Path, title: str, vendor: str, subtotal: str, vat: str, irpf: str | None, total: str, extra_lines: list[str] | None = None):
    c = Canvas(str(path), pagesize=A4)
    c.setFont("Helvetica-Bold", 16)
    c.drawString(52, 780, title)
    c.setFont("Helvetica", 11)
    c.drawString(52, 750, f"Vendor / Proveedor: {vendor}")
    y = 705
    for ln in (extra_lines or []):
        c.drawString(52, y, ln)
        y -= 20
    y -= 24
    c.setFont("Helvetica-Bold", 11.5)
    c.drawString(52, y, "RESUMEN / SUMMARY")
    y -= 24
    c.setFont("Helvetica", 11)
    c.drawString(52, y, f"Subtotal / Base Imponible: {subtotal}")
    y -= 20
    c.drawString(52, y, f"Total IVA / Total VAT: {vat}")
    if irpf is not None:
        y -= 20
        c.drawString(52, y, f"Retencion IRPF / Withholding: {irpf}")
    y -= 24
    c.setFont("Helvetica-Bold", 12)
    c.drawString(52, y, f"TOTAL FACTURA / TOTAL DUE: {total}")
    c.save()


def _draw_multivat_invoice(path: Path, title: str, vendor: str, lines: list[tuple[str, str, str]], total_base: str | None, total_vat: str | None, irpf: str | None, grand_total: str):
    c = Canvas(str(path), pagesize=A4)
    c.setFont("Helvetica-Bold", 16)
    c.drawString(52, 780, title)
    c.setFont("Helvetica", 11)
    c.drawString(52, 750, f"Proveedor: {vendor}")
    c.setFont("Helvetica-Bold", 10.5)
    c.drawString(52, 705, "Concepto                              Base            IVA")
    y = 682
    c.setFont("Helvetica", 10.5)
    for desc, base, vat in lines:
        c.drawString(52, y, desc)
        c.drawRightString(340, y, base)
        c.drawRightString(510, y, vat)
        y -= 20
    y -= 22
    c.setFont("Helvetica-Bold", 11)
    if total_base is not None:
        c.drawString(52, y, f"Total Base Imponible: {total_base}")
        y -= 20
    if total_vat is not None:
        c.drawString(52, y, f"Total IVA (Cuota agregada): {total_vat}")
        y -= 20
    if irpf is not None:
        c.drawString(52, y, f"Retencion IRPF: {irpf}")
        y -= 20
    c.setFont("Helvetica-Bold", 12.5)
    c.drawString(52, y - 6, f"TOTAL FACTURA: {grand_total}")
    c.save()


def _draw_twopage_invoice(path: Path, title: str, vendor: str, p1_sub: str, total_base: str, total_vat: str, irpf: str | None, grand_total: str):
    c = Canvas(str(path), pagesize=A4)
    c.setFont("Helvetica-Bold", 16)
    c.drawString(52, 780, title)
    c.setFont("Helvetica", 11)
    c.drawString(52, 750, f"Vendor / Proveedor: {vendor}")
    y = 700
    for idx in range(1, 15):
        c.drawString(52, y, f"Line item {idx:02d} — Consulting & cloud operations support")
        c.drawRightString(520, y, "100,00 EUR")
        y -= 38
    c.setFont("Helvetica-Bold", 11)
    c.drawString(52, 120, f"Subtotal pagina 1 (Suma parcial / sigue en pag. 2): {p1_sub}")
    c.showPage()
    c.setFont("Helvetica-Bold", 14)
    c.drawString(52, 780, f"{title} — Page 2 (Continuation)")
    y = 735
    c.setFont("Helvetica", 11)
    for idx in range(15, 23):
        c.drawString(52, y, f"Line item {idx:02d} — Deployment & QA engineering hours")
        c.drawRightString(520, y, "125,00 EUR")
        y -= 36
    y -= 20
    c.setFont("Helvetica-Bold", 11)
    c.drawString(52, y, f"Total Base Imponible: {total_base}")
    y -= 20
    c.drawString(52, y, f"Total IVA 21%: {total_vat}")
    if irpf is not None:
        y -= 20
        c.drawString(52, y, f"Retencion IRPF: {irpf}")
    y -= 26
    c.setFont("Helvetica-Bold", 12.5)
    c.drawString(52, y, f"TOTAL FACTURA / GRAND TOTAL: {grand_total}")
    c.save()


def generate_hostile_suite(out_dir: Path) -> list[dict]:
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp_dir = Path(tempfile.mkdtemp(prefix="lm_hostile_src_"))
    cases: list[dict] = []

    # H01–H04: Scanned / rotated / noisy image-only PDFs (0 embedded text chars!)
    s1 = tmp_dir / "h01.pdf"
    _draw_simple_invoice(s1, "FACTURA ES-2026-401", "Soluciones Iberia S.L.", "1.200,00 EUR", "252,00 EUR", None, "1.452,00 EUR",
                         ["Servicio de mantenimiento anual plataforma local."])
    _rasterize_to_hostile_scan(s1, out_dir / "H01_scan_es_rot2p5.pdf", angle=2.5, noise_sigma=6.0, seed=1)
    cases.append({"id": "H01", "file": "H01_scan_es_rot2p5.pdf", "cat": "scan", "subtotal": 1200.0, "vat": 252.0, "irpf": 0.0, "total": 1452.0, "math": "ok"})

    s2 = tmp_dir / "h02.pdf"
    _draw_simple_invoice(s2, "INVOICE UK-2026-812", "Northgate Freight Ltd", "2,500.00 USD", "500.00 USD", None, "3,090.00 USD",
                         ["Intentional overbilling audit test (+90 USD)."])
    _rasterize_to_hostile_scan(s2, out_dir / "H02_scan_en_rotm3p2_mismatch.pdf", angle=-3.2, noise_sigma=6.5, seed=2)
    cases.append({"id": "H02", "file": "H02_scan_en_rotm3p2_mismatch.pdf", "cat": "scan", "subtotal": 2500.0, "vat": 500.0, "irpf": 0.0, "total": 3090.0, "math": "mismatch"})

    s3 = tmp_dir / "h03.pdf"
    _draw_simple_invoice(s3, "FACTURA ABONO R-2026-19", "Taller Norte S.L.", "800,00 EUR", "168,00 EUR", "-120,00 EUR", "848,00 EUR",
                         ["Asesoria tecnica independiente (IRPF negativo impreso)."])
    _rasterize_to_hostile_scan(s3, out_dir / "H03_scan_irpf_rot3p8.pdf", angle=3.8, noise_sigma=7.0, seed=3)
    cases.append({"id": "H03", "file": "H03_scan_irpf_rot3p8.pdf", "cat": "scan", "subtotal": 800.0, "vat": 168.0, "irpf": -120.0, "total": 848.0, "math": "ok"})

    s4 = tmp_dir / "h04.pdf"
    _draw_simple_invoice(s4, "INVOICE US-2026-504", "Cascade Optics Inc.", "1,450.50 USD", "116.04 USD", None, "1,566.54 USD",
                         ["Calibration sensors and bench mounts."])
    _rasterize_to_hostile_scan(s4, out_dir / "H04_scan_en_rotm2p1.pdf", angle=-2.1, noise_sigma=5.5, seed=4)
    cases.append({"id": "H04", "file": "H04_scan_en_rotm2p1.pdf", "cat": "scan", "subtotal": 1450.50, "vat": 116.04, "irpf": 0.0, "total": 1566.54, "math": "ok"})

    # H05–H07: Multi-VAT Spanish/EU invoices (4% + 10% + 21% + IRPF)
    _draw_multivat_invoice(
        out_dir / "H05_multivat_irpf_neg.pdf",
        "FACTURA MULTITIPO MV-05", "Distribuciones Valencia S.L.",
        [
            ("Libros tecnicos (IVA 4%)", "500,00 EUR", "20,00 EUR"),
            ("Hospedaje tecnico (IVA 10%)", "800,00 EUR", "80,00 EUR"),
            ("Licencias software (IVA 21%)", "1.000,00 EUR", "210,00 EUR"),
        ],
        total_base="2.300,00 EUR", total_vat="310,00 EUR", irpf="-150,00 EUR", grand_total="2.460,00 EUR",
    )
    cases.append({"id": "H05", "file": "H05_multivat_irpf_neg.pdf", "cat": "multivat", "subtotal": 2300.0, "vat": 310.0, "irpf": -150.0, "total": 2460.0, "math": "ok"})

    _draw_multivat_invoice(
        out_dir / "H06_multivat_irpf_pos_err.pdf",
        "FACTURA MULTITIPO MV-06", "Estudio Serrano & Asoc.",
        [
            ("Manual impreso (IVA 4%)", "250,00 EUR", "10,00 EUR"),
            ("Dietas congreso (IVA 10%)", "500,00 EUR", "50,00 EUR"),
            ("Honorarios consultoria (IVA 21%)", "1.000,00 EUR", "210,00 EUR"),
        ],
        total_base="1.750,00 EUR", total_vat="270,00 EUR", irpf="150,00 EUR", grand_total="1.910,00 EUR",  # +40 EUR intentional mismatch!
    )
    cases.append({"id": "H06", "file": "H06_multivat_irpf_pos_err.pdf", "cat": "multivat", "subtotal": 1750.0, "vat": 270.0, "irpf": 150.0, "total": 1910.0, "math": "mismatch"})

    _draw_multivat_invoice(
        out_dir / "H07_multivat_no_combined_vat.pdf",
        "FACTURA MULTITIPO MV-07", "Suministros Levante S.L.",
        [
            ("Publicaciones (IVA 4%)", "300,00 EUR", "12,00 EUR"),
            ("Logistica refrigerada (IVA 10%)", "400,00 EUR", "40,00 EUR"),
            ("Hardware industrial (IVA 21%)", "1.000,00 EUR", "210,00 EUR"),
        ],
        total_base="1.700,00 EUR", total_vat=None, irpf=None, grand_total="1.962,00 EUR",  # No combined VAT total printed!
    )
    cases.append({"id": "H07", "file": "H07_multivat_no_combined_vat.pdf", "cat": "multivat_novat", "subtotal": 1700.0, "vat": None, "irpf": 0.0, "total": 1962.0, "math": "missing"})

    # H08–H10: Two-page split tables (Page 1 distractor subtotal -> Page 2 grand total)
    _draw_twopage_invoice(
        out_dir / "H08_twopage_digital_ok.pdf",
        "FACTURA 2P-2026-08", "Ingenieria Sierra S.L.",
        p1_sub="1.400,00 EUR", total_base="2.400,00 EUR", total_vat="504,00 EUR", irpf="-240,00 EUR", grand_total="2.664,00 EUR",
    )
    cases.append({"id": "H08", "file": "H08_twopage_digital_ok.pdf", "cat": "twopage", "subtotal": 2400.0, "vat": 504.0, "irpf": -240.0, "total": 2664.0, "math": "ok"})

    _draw_twopage_invoice(
        out_dir / "H09_twopage_digital_mismatch.pdf",
        "FACTURA 2P-2026-09", "CloudBridge Europe B.V.",
        p1_sub="1.400,00 EUR", total_base="2.400,00 EUR", total_vat="504,00 EUR", irpf=None, grand_total="2.954,00 EUR",  # +50 EUR mismatch
    )
    cases.append({"id": "H09", "file": "H09_twopage_digital_mismatch.pdf", "cat": "twopage", "subtotal": 2400.0, "vat": 504.0, "irpf": 0.0, "total": 2954.0, "math": "mismatch"})

    s10 = tmp_dir / "h10.pdf"
    _draw_twopage_invoice(
        s10,
        "FACTURA 2P-SCAN-10", "Grupo Delta Madrid S.L.",
        p1_sub="1.400,00 EUR", total_base="2.400,00 EUR", total_vat="504,00 EUR", irpf=None, grand_total="2.904,00 EUR",
    )
    _rasterize_to_hostile_scan(s10, out_dir / "H10_twopage_scan_rot2p2.pdf", angle=2.2, noise_sigma=5.5, seed=10)
    cases.append({"id": "H10", "file": "H10_twopage_scan_rot2p2.pdf", "cat": "twopage_scan", "subtotal": 2400.0, "vat": 504.0, "irpf": 0.0, "total": 2904.0, "math": "ok"})

    return cases


COLS = [
    ("Subtotal", "Extract the printed total net base / subtotal (Total Base Imponible / Subtotal). Do NOT pick Page 1 partial subtotals.", "currency"),
    ("VAT", "Extract the printed combined VAT/IVA total amount (Total IVA / Total Cuota agregada / Total VAT). Do NOT return a % rate and do NOT pick only one line if multiple rates exist without a printed combined total.", "currency"),
    ("IRPF", "Extract any printed tax withholding / Retencion IRPF amount. Return Not found if absent.", "currency"),
    ("Total", "Extract the final printed invoice grand total (TOTAL FACTURA / TOTAL DUE / GRAND TOTAL).", "currency"),
]


async def run_eval(out_dir: Path, model: str, base_url: str) -> dict:
    cases = generate_hostile_suite(out_dir)
    tmp_db = out_dir / "hostile_eval.db"
    if tmp_db.exists():
        tmp_db.unlink()
    db.init_db(tmp_db)

    results = []
    field_hits = 0
    field_total = 0
    math_hits = 0
    false_alerts = 0

    with db.get_conn(tmp_db) as conn:
        pid = int(conn.execute(
            "INSERT INTO projects (name, template_id, created_at) VALUES ('Hostile Bench', 'invoices', '2026-12-27')"
        ).lastrowid)
        col_ids = {}
        for pos, (name, prompt, dtype) in enumerate(COLS):
            col_ids[name] = int(conn.execute(
                "INSERT INTO columns (project_id, name, prompt, data_type, position) VALUES (?, ?, ?, ?, ?)",
                (pid, name, prompt, dtype, pos),
            ).lastrowid)
        conn.execute(
            "INSERT INTO validation_rules (project_id, name, formula_expr, active) VALUES (?, 'Invoice Audit', 'subtotal + vat - irpf == total', 1)",
            (pid,),
        )

        for case in cases:
            fpath = out_dir / case["file"]
            t0 = time.perf_counter()
            parsed = parse_document(fpath, engine="auto")
            dcur = conn.execute(
                "INSERT INTO documents (project_id, filename, filepath, sha256, page_count, parser_engine, status, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, 'ready', '2026-12-27')",
                (pid, case["file"], str(fpath), parsed.sha256, parsed.page_count, parsed.parser_engine),
            )
            doc_id = int(dcur.lastrowid)
            for b in parsed.blocks:
                bcur = conn.execute(
                    "INSERT INTO blocks (doc_id, page_no, block_idx, text, x0, y0, x1, y1) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (doc_id, b.page_no, b.block_idx, b.text, b.x0, b.y0, b.x1, b.y1),
                )
                conn.execute("INSERT INTO blocks_fts (text, block_id, doc_id) VALUES (?, ?, ?)", (b.text, int(bcur.lastrowid), doc_id))

            extracted = {}
            for cname, cprompt, dtype in COLS:
                rel = select_relevant_blocks(conn, doc_id, cname, cprompt)
                res = await extract_cell(
                    doc_filepath=fpath, blocks=rel, col_name=cname, col_prompt=cprompt,
                    data_type=dtype, provider="ollama", base_url=base_url, model=model,
                    api_key="", air_gap_mode=True,
                )
                extracted[cname] = {"value": res.value, "num": res.normalized_number, "conf": res.confidence}
                conn.execute(
                    "INSERT INTO cells (doc_id, col_id, value, normalized_number, confidence, quote, page_no, bbox_json, status, verified, validation_flag, validation_msg, updated_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'done', 0, 'none', '', '2026-12-27')",
                    (doc_id, col_ids[cname], res.value, res.normalized_number, res.confidence, res.quote, res.page_no, json.dumps(res.bboxes)),
                )
            elapsed = round(time.perf_counter() - t0, 2)

            # Evaluate fields
            checks = {}
            for k, col in [("subtotal", "Subtotal"), ("vat", "VAT"), ("irpf", "IRPF"), ("total", "Total")]:
                exp = case[k]
                got = extracted[col]["num"]
                if exp is None:
                    ok = (got is None)
                elif k == "irpf" and exp == 0.0:
                    ok = (got is None or abs(got) < 0.01)
                elif k == "irpf":
                    ok = (got is not None and abs(abs(got) - abs(exp)) <= 0.05)
                else:
                    ok = (got is not None and abs(got - exp) <= 0.05)
                checks[k] = ok
                field_total += 1
                if ok:
                    field_hits += 1

            results.append({
                "id": case["id"],
                "file": case["file"],
                "cat": case["cat"],
                "engine": parsed.parser_engine,
                "blocks": len(parsed.blocks),
                "sec": elapsed,
                "expected_math": case["math"],
                "doc_id": doc_id,
                "extracted": extracted,
                "field_checks": checks,
            })
            print(f"[{case['id']}] {parsed.parser_engine:19s} | {elapsed:5.2f}s | fields={sum(checks.values())}/4 | {checks}", flush=True)

        val_res = {r["doc_id"]: r for r in evaluate_project_validations(conn, pid)}

    for r in results:
        vr = val_res.get(r["doc_id"], {})
        got_m = vr.get("status", "missing")
        r["got_math"] = got_m
        r["math_msg"] = vr.get("message", "")
        r["math_ok"] = (got_m == r["expected_math"])
        if r["math_ok"]:
            math_hits += 1
        elif r["expected_math"] == "ok" and got_m == "mismatch":
            false_alerts += 1

    summary = {
        "model": model,
        "docs": len(results),
        "field_accuracy": f"{field_hits}/{field_total}",
        "field_pct": round(100.0 * field_hits / max(1, field_total), 1),
        "math_audit_accuracy": f"{math_hits}/{len(results)}",
        "false_alerts": false_alerts,
        "avg_sec_per_doc": round(sum(r["sec"] for r in results) / max(1, len(results)), 2),
    }
    report = {"summary": summary, "results": results}
    rep_path = out_dir / "hostile_report.json"
    rep_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("\n=== HOSTILE SUMMARY ===", flush=True)
    print(json.dumps(summary, indent=2), flush=True)
    print(f"Saved: {rep_path}", flush=True)
    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default=str(Path(tempfile.gettempdir()) / "localmatrix_hostile_v050"))
    ap.add_argument("--model", default="gemma3:4b")
    ap.add_argument("--base-url", default="http://127.0.0.1:11434")
    args = ap.parse_args()
    asyncio.run(run_eval(Path(args.out_dir), args.model, args.base_url))


if __name__ == "__main__":
    main()
