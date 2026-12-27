"""Automated backend test suite for LocalMatrix."""

from __future__ import annotations

import io
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import config, db, main  # noqa: E402
from app.exporter import export_project_xlsx  # noqa: E402
from app.parser import locate_quote_bboxes, parse_pdf  # noqa: E402
from app.validator import evaluate_project_validations, parse_number  # noqa: E402
from scripts.generate_demo_pdfs import CONTRACTS_DIR, INVOICES_DIR, generate_all  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def ensure_demo_docs():
    if not (INVOICES_DIR / "INV-2026-004_MeridianDesign.pdf").exists():
        generate_all()


@pytest.fixture()
def isolated_env(tmp_path, monkeypatch):
    test_db = tmp_path / "test_localmatrix.db"
    test_uploads = tmp_path / "uploads"
    test_uploads.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(db, "DB_PATH", test_db)
    monkeypatch.setattr(main, "UPLOAD_DIR", test_uploads)
    monkeypatch.setattr(config, "UPLOAD_DIR", test_uploads)

    # Ensure main uses isolated db via patched get_conn
    from contextlib import contextmanager

    @contextmanager
    def _test_conn():
        with db.get_conn(test_db) as c:
            yield c

    db.init_db(test_db)
    monkeypatch.setattr(main, "get_conn", _test_conn)
    monkeypatch.setattr(main, "init_db", lambda: db.init_db(test_db))
    return test_db, test_uploads


def test_air_gap_guard():
    assert config.is_local_url("http://127.0.0.1:11434") is True
    assert config.is_local_url("http://localhost:8080/v1") is True
    assert config.is_local_url("http://host.docker.internal:11434") is True
    assert config.is_local_url("https://api.openai.com/v1") is False
    assert config.is_local_url("https://127.0.0.1.evil.com") is False

    # Should raise in air-gap mode
    with pytest.raises(PermissionError):
        config.assert_url_allowed("https://api.openai.com/v1", air_gap_mode=True)

    # Should pass when air-gap disabled
    config.assert_url_allowed("https://api.openai.com/v1", air_gap_mode=False)


def test_parse_pdf_and_quote_bbox():
    pdf_path = CONTRACTS_DIR / "SaaS_Enterprise_DataPulse.pdf"
    parsed = parse_pdf(pdf_path, engine="pypdfium2")
    assert parsed.parser_engine == "pypdfium2"
    assert parsed.page_count >= 2
    assert len(parsed.blocks) >= 8
    for b in parsed.blocks:
        assert 0.0 <= b.x0 <= b.x1 <= 1.0
        assert 0.0 <= b.y0 <= b.y1 <= 1.0

    page_no, boxes = locate_quote_bboxes(pdf_path, 2, "USD 31,458.00", None)
    assert page_no == 2
    assert len(boxes) >= 1
    assert 0.0 <= boxes[0]["x0"] < boxes[0]["x1"] <= 1.0


def test_zero_pymupdf_and_formula_injection_guard(isolated_env):
    from app.exporter import _safe_cell

    # Confirm AGPL PyMuPDF is not imported anywhere in runtime code
    assert "pymupdf" not in sys.modules
    assert "fitz" not in sys.modules

    # Confirm CSV/Excel formula injection neutralization
    assert _safe_cell("=CMD|' /C calc'!A0").startswith("'")
    assert _safe_cell("+1+1").startswith("'")
    assert _safe_cell("-2+3").startswith("'")
    assert _safe_cell("@SUM(A1:A2)").startswith("'")
    assert _safe_cell("Normal Vendor Ltd") == "Normal Vendor Ltd"

    # Confirm path traversal blocked on SPA catch-all
    client = TestClient(main.app)
    r_trav = client.get("/..%2f..%2fbackend%2fapp%2fmain.py")
    assert "FastAPI" not in r_trav.text


def test_currency_parsing_us_and_eu():
    assert parse_number("EUR 1,250.50") == pytest.approx(1250.50)
    assert parse_number("1.250,50 €") == pytest.approx(1250.50)
    assert parse_number("$29,400.00") == pytest.approx(29400.00)
    assert parse_number("Not found") is None


def test_deterministic_math_validator_and_xlsx_export(isolated_env):
    test_db, _ = isolated_env
    with db.get_conn(test_db) as conn:
        cur = conn.execute(
            "INSERT INTO projects (name, template_id, created_at) VALUES ('Test Audit', 'invoices', '2026-01-01')"
        )
        pid = int(cur.lastrowid)
        col_defs = [("Subtotal", "currency"), ("VAT", "currency"), ("Withholding", "currency"), ("Total", "currency")]
        col_ids = {}
        for pos, (name, dtype) in enumerate(col_defs):
            c_cur = conn.execute(
                "INSERT INTO columns (project_id, name, prompt, data_type, position) VALUES (?, ?, 'p', ?, ?)",
                (pid, name, dtype, pos),
            )
            col_ids[name] = int(c_cur.lastrowid)

        conn.execute(
            "INSERT INTO validation_rules (project_id, name, formula_expr, active) VALUES (?, 'Invoice Math Audit', 'subtotal + vat - withholding == total', 1)",
            (pid,),
        )

        # Valid invoice: 1600 + 336 - 240 == 1696
        d1 = int(
            conn.execute(
                "INSERT INTO documents (project_id, filename, filepath, sha256, page_count, parser_engine, status, created_at) "
                "VALUES (?, 'INV-OK.pdf', 'x', 'a', 1, 'pymupdf', 'ready', '2026-01-01')",
                (pid,),
            ).lastrowid
        )
        for name, val, num in [("Subtotal", "1600.00", 1600.0), ("VAT", "336.00", 336.0), ("Withholding", "240.00", 240.0), ("Total", "1696.00", 1696.0)]:
            conn.execute(
                "INSERT INTO cells (doc_id, col_id, value, normalized_number, confidence, quote, page_no, bbox_json, status, verified, validation_flag, validation_msg, updated_at) "
                "VALUES (?, ?, ?, ?, 'high', 'q', 1, '[]', 'done', 0, 'none', '', '2026-01-01')",
                (d1, col_ids[name], val, num),
            )

        # Bad invoice: 2000 + 420 - 300 = 2120, billed 2165 (+45)
        d2 = int(
            conn.execute(
                "INSERT INTO documents (project_id, filename, filepath, sha256, page_count, parser_engine, status, created_at) "
                "VALUES (?, 'INV-2026-004_MeridianDesign.pdf', 'y', 'b', 1, 'pymupdf', 'ready', '2026-01-01')",
                (pid,),
            ).lastrowid
        )
        for name, val, num in [("Subtotal", "2000.00", 2000.0), ("VAT", "420.00", 420.0), ("Withholding", "300.00", 300.0), ("Total", "2165.00", 2165.0)]:
            conn.execute(
                "INSERT INTO cells (doc_id, col_id, value, normalized_number, confidence, quote, page_no, bbox_json, status, verified, validation_flag, validation_msg, updated_at) "
                "VALUES (?, ?, ?, ?, 'high', 'q', 1, '[]', 'done', 0, 'none', '', '2026-01-01')",
                (d2, col_ids[name], val, num),
            )

        results = evaluate_project_validations(conn, pid)
        by_doc = {r["doc_id"]: r for r in results}
        assert by_doc[d1]["status"] == "ok"
        assert by_doc[d2]["status"] == "mismatch"
        assert by_doc[d2]["diff"] == pytest.approx(45.0)

        xlsx_bytes = export_project_xlsx(conn, pid)
        wb = load_workbook(io.BytesIO(xlsx_bytes))
        assert wb.sheetnames == ["Matrix", "Audit_Citations"]
        assert wb["Matrix"].max_row == 3


def test_api_crud_and_air_gap_block(isolated_env):
    client = TestClient(main.app)

    r_health = client.get("/api/health")
    assert r_health.status_code == 200
    assert r_health.json()["air_gap_mode"] is True

    # Blocking external endpoint under Air-Gap Mode
    r_block = client.put("/api/settings", json={"llm_base_url": "https://api.openai.com/v1"})
    assert r_block.status_code == 403

    # Create project and load demo pack
    r_proj = client.post("/api/projects", json={"name": "API Demo", "template_id": "invoices"})
    assert r_proj.status_code == 200
    pid = r_proj.json()["id"]

    r_demo = client.post(f"/api/projects/{pid}/demo/invoices")
    assert r_demo.status_code == 200
    assert len(r_demo.json()["ingested"]) == 5

    r_mat = client.get(f"/api/projects/{pid}/matrix")
    assert r_mat.status_code == 200
    data = r_mat.json()
    assert len(data["documents"]) == 5
    assert len(data["columns"]) == 8
    assert len(data["validation_rules"]) == 1

    # Export endpoints
    assert client.get(f"/api/projects/{pid}/export/xlsx").status_code == 200
    assert client.get(f"/api/projects/{pid}/export/csv").status_code == 200


def test_all_six_templates_available(isolated_env):
    client = TestClient(main.app)
    res = client.get("/api/templates")
    assert res.status_code == 200
    ids = {t["id"] for t in res.json()["templates"]}
    assert {"contracts", "invoices", "quotes", "resumes", "real_estate", "papers"} <= ids


def test_formula_syntax_security_and_rule_crud(isolated_env):
    from app.validator import validate_formula_syntax

    ok, _ = validate_formula_syntax("subtotal + vat - withholding == total")
    assert ok is True
    ok, _ = validate_formula_syntax("annual_value / 12 == monthly_payment")
    assert ok is True

    # Reject unsafe / malformed expressions
    for bad in [
        "",
        "subtotal + vat",
        "__import__('os').system('echo hi') == total",
        "a == b == c",
        "subtotal + vat == 100",
        "subtotal + == total",
    ]:
        valid, msg = validate_formula_syntax(bad)
        assert valid is False, f"Should reject unsafe/bad formula: {bad}"
        assert msg

    client = TestClient(main.app)
    pid = client.post("/api/projects", json={"name": "Rule CRUD", "template_id": "custom"}).json()["id"]

    # Reject unsafe rule via API
    r_bad = client.post(
        f"/api/projects/{pid}/rules",
        json={"name": "Evil", "formula_expr": "__import__('os').system('id') == total"},
    )
    assert r_bad.status_code == 400

    # Create valid rule
    r_add = client.post(
        f"/api/projects/{pid}/rules",
        json={"name": "Tax Check", "formula_expr": "subtotal + vat == total"},
    )
    assert r_add.status_code == 200
    rid = r_add.json()["rule"]["id"]

    # Toggle inactive
    r_patch = client.patch(f"/api/rules/{rid}", json={"active": False})
    assert r_patch.status_code == 200
    assert r_patch.json()["rule"]["active"] == 0

    # Delete
    r_del = client.delete(f"/api/rules/{rid}")
    assert r_del.status_code == 200
    assert r_del.json()["deleted"] == rid


def test_multiformat_docx_and_txt_ingestion(isolated_env, tmp_path):
    import zipfile

    docx_path = tmp_path / "sample_contract.docx"
    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        '<w:body>'
        '<w:p><w:r><w:t>Master Services Agreement - Orion Labs</w:t></w:r></w:p>'
        '<w:tbl><w:tr>'
        '<w:tc><w:p><w:r><w:t>Annual Fee</w:t></w:r></w:p></w:tc>'
        '<w:tc><w:p><w:r><w:t>EUR 18,000.00</w:t></w:r></w:p></w:tc>'
        '</w:tr></w:tbl>'
        '</w:body></w:document>'
    )
    with zipfile.ZipFile(docx_path, "w") as zf:
        zf.writestr("word/document.xml", doc_xml)

    client = TestClient(main.app)
    pid = client.post("/api/projects", json={"name": "MultiFormat", "template_id": "contracts"}).json()["id"]

    r_up = client.post(
        f"/api/projects/{pid}/documents",
        files=[
            ("files", ("sample_contract.docx", docx_path.read_bytes(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")),
            ("files", ("notes.txt", b"Header paragraph.\n\nTermination requires 30 days notice.", "text/plain")),
        ],
    )
    assert r_up.status_code == 200
    docs = r_up.json()["documents"]
    assert len(docs) == 2
    engines = {d["filename"]: d["parser_engine"] for d in docs}
    assert engines["sample_contract.docx"] == "docx"
    assert engines["notes.txt"] == "text"

    docx_id = next(d["id"] for d in docs if d["filename"] == "sample_contract.docx")
    blocks_res = client.get(f"/api/documents/{docx_id}/blocks")
    assert blocks_res.status_code == 200
    texts = [b["text"] for b in blocks_res.json()["blocks"]]
    assert any("Orion Labs" in t for t in texts)
    assert any("EUR 18,000.00" in t for t in texts)


def test_compare_api_and_template_pack_roundtrip(isolated_env):
    test_db, _ = isolated_env
    client = TestClient(main.app)
    pid = client.post("/api/projects", json={"name": "Compare Test", "template_id": "invoices"}).json()["id"]
    with db.get_conn(test_db) as conn:
        d1 = int(conn.execute(
            "INSERT INTO documents (project_id, filename, filepath, sha256, page_count, parser_engine, status, created_at) "
            "VALUES (?, 'A.pdf', 'a', '1', 1, 'pymupdf', 'ready', '2026-01-01')", (pid,)
        ).lastrowid)
        d2 = int(conn.execute(
            "INSERT INTO documents (project_id, filename, filepath, sha256, page_count, parser_engine, status, created_at) "
            "VALUES (?, 'B.pdf', 'b', '2', 1, 'pymupdf', 'ready', '2026-01-01')", (pid,)
        ).lastrowid)
        total_col = int(conn.execute(
            "SELECT id FROM columns WHERE project_id=? AND name='Total'", (pid,)
        ).fetchone()["id"])
        vendor_col = int(conn.execute(
            "SELECT id FROM columns WHERE project_id=? AND name='Vendor'", (pid,)
        ).fetchone()["id"])
        conn.execute(
            "INSERT INTO cells (doc_id, col_id, value, normalized_number, confidence, quote, page_no, bbox_json, status, verified, validation_flag, validation_msg, updated_at) "
            "VALUES (?, ?, '100.00', 100.0, 'high', 'q', 1, '[]', 'done', 0, 'none', '', '2026-01-01')",
            (d1, total_col),
        )
        conn.execute(
            "INSERT INTO cells (doc_id, col_id, value, normalized_number, confidence, quote, page_no, bbox_json, status, verified, validation_flag, validation_msg, updated_at) "
            "VALUES (?, ?, '250.00', 250.0, 'high', 'q', 1, '[]', 'done', 0, 'none', '', '2026-01-01')",
            (d2, total_col),
        )
        for did in (d1, d2):
            conn.execute(
                "INSERT INTO cells (doc_id, col_id, value, normalized_number, confidence, quote, page_no, bbox_json, status, verified, validation_flag, validation_msg, updated_at) "
                "VALUES (?, ?, 'SameVendor', NULL, 'high', 'q', 1, '[]', 'done', 0, 'none', '', '2026-01-01')",
                (did, vendor_col),
            )

    cmp_res = client.get(f"/api/projects/{pid}/compare?doc_ids={d1},{d2}")
    assert cmp_res.status_code == 200
    rows = {r["name"]: r for r in cmp_res.json()["rows"]}
    assert rows["Total"]["differs"] is True
    assert rows["Total"]["min_doc_id"] == d1
    assert rows["Total"]["max_doc_id"] == d2
    assert rows["Vendor"]["differs"] is False

    # Export template pack & re-import into fresh project
    exp = client.get(f"/api/projects/{pid}/template-pack")
    assert exp.status_code == 200
    pack = exp.json()
    assert len(pack["columns"]) == 8
    assert len(pack["validation_rules"]) == 1

    pid2 = client.post("/api/projects", json={"name": "Imported", "template_id": "custom"}).json()["id"]
    imp = client.post(f"/api/projects/{pid2}/template-pack", json={**pack, "mode": "replace"})
    assert imp.status_code == 200
    assert len(imp.json()["columns"]) == 8

    # Reject unsafe rule in imported template pack
    bad_pack = {
        **pack,
        "validation_rules": [{"name": "Bad", "formula_expr": "__import__('os') == total"}],
    }
    imp_bad = client.post(f"/api/projects/{pid2}/template-pack", json=bad_pack)
    assert imp_bad.status_code == 400


def test_parse_number_strict_signs_rates_and_ambiguity():
    from app.validator import parse_number_strict

    # Unicode minus & accounting parentheses (ES + EN)
    assert parse_number("\u221245,00 EUR") == pytest.approx(-45.0)
    assert parse_number("(45,00 EUR)") == pytest.approx(-45.0)
    assert parse_number("(100,00) EUR") == pytest.approx(-100.0)
    assert parse_number("($250.00)") == pytest.approx(-250.0)
    assert parse_number("-1,234.56 USD") == pytest.approx(-1234.56)

    # Space-grouped thousands & US/EU decimals
    assert parse_number("1 700,00 EUR") == pytest.approx(1700.0)
    assert parse_number("2 450.50 USD") == pytest.approx(2450.5)
    assert parse_number("1.234,56 EUR") == pytest.approx(1234.56)
    assert parse_number("1,234.56 EUR") == pytest.approx(1234.56)

    # Percentage rate ignored when monetary amount is present, still parsed standalone
    assert parse_number("IVA 21% 210,00 EUR") == pytest.approx(210.0)
    assert parse_number("VAT 20% $420.00") == pytest.approx(420.0)
    assert parse_number("21%") == pytest.approx(21.0)

    # Ambiguous multi-amount strings MUST return None instead of merging digits
    val, reason = parse_number_strict("10,00 / 20,00")
    assert val is None
    assert reason == "ambiguous_multiple_amounts"
    assert parse_number("100.00 or 120.00") is None

    # Pending / missing markers abstain cleanly
    for missing in ("Sin determinar", "Pending", "TBD", "To be confirmed", ""):
        assert parse_number(missing) is None


def test_pdf_block_line_ordering_preserves_minus_sign_left_to_right(tmp_path):
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen.canvas import Canvas

    pdf_path = tmp_path / "credit_note_en_es.pdf"
    c = Canvas(str(pdf_path), pagesize=A4)
    c.setFont("Helvetica-Bold", 12)
    c.drawString(50, 700, "Net adjustment")
    c.setFont("Helvetica-Bold", 14)
    # Slightly offset baseline to simulate real PDF kerning/font height differences
    c.drawRightString(520, 700, "\u2212185,50 EUR")
    c.setFont("Helvetica-Bold", 12)
    c.drawString(50, 660, "VAT 21%")
    c.setFont("Helvetica-Bold", 14)
    c.drawRightString(520, 660, "\u221238,96 EUR")
    c.setFont("Helvetica-Bold", 12)
    c.drawString(50, 620, "Credit total")
    c.setFont("Helvetica-Bold", 14)
    c.drawRightString(520, 620, "($224.46)")
    c.save()

    parsed = parse_pdf(pdf_path, engine="pypdfium2")
    texts = [b.text for b in parsed.blocks]
    joined = " | ".join(texts)
    assert any(t.startswith("Net adjustment") and "\u2212185,50" in t for t in texts), joined
    assert any(t.startswith("VAT 21%") and "\u221238,96" in t for t in texts), joined
    assert any(t.startswith("Credit total") and "($224.46)" in t for t in texts), joined


def test_irpf_signed_withholding_no_double_negation(isolated_env):
    test_db, _ = isolated_env
    with db.get_conn(test_db) as conn:
        pid = int(
            conn.execute(
                "INSERT INTO projects (name, template_id, created_at) VALUES ('IRPF Test', 'invoices', '2026-01-01')"
            ).lastrowid
        )
        col_ids = {}
        for pos, (name, dtype) in enumerate([("Subtotal", "currency"), ("VAT", "currency"), ("IRPF", "currency"), ("Total", "currency")]):
            col_ids[name] = int(
                conn.execute(
                    "INSERT INTO columns (project_id, name, prompt, data_type, position) VALUES (?, ?, 'p', ?, ?)",
                    (pid, name, dtype, pos),
                ).lastrowid
            )
        conn.execute(
            "INSERT INTO validation_rules (project_id, name, formula_expr, active) VALUES (?, 'ES Audit', 'subtotal + vat - irpf == total', 1)",
            (pid,),
        )
        # Signed negative IRPF (-150.00) must NOT double-negate into +150.00!
        # 1000 + 210 - 150 == 1060
        d1 = int(
            conn.execute(
                "INSERT INTO documents (project_id, filename, filepath, sha256, page_count, parser_engine, status, created_at) "
                "VALUES (?, 'ES_NEG_IRPF.pdf', 'x', '1', 1, 'pypdfium2', 'ready', '2026-01-01')",
                (pid,),
            ).lastrowid
        )
        for name, val, num in [("Subtotal", "1.000,00 EUR", 1000.0), ("VAT", "210,00 EUR", 210.0), ("IRPF", "-150,00 EUR", -150.0), ("Total", "1.060,00 EUR", 1060.0)]:
            conn.execute(
                "INSERT INTO cells (doc_id, col_id, value, normalized_number, confidence, quote, page_no, bbox_json, status, verified, validation_flag, validation_msg, updated_at) "
                "VALUES (?, ?, ?, ?, 'high', 'q', 1, '[]', 'done', 0, 'none', '', '2026-01-01')",
                (d1, col_ids[name], val, num),
            )
        # Multi-VAT positive IRPF: 1000 + (40+100+210=350) - 150 == 1200
        d2 = int(
            conn.execute(
                "INSERT INTO documents (project_id, filename, filepath, sha256, page_count, parser_engine, status, created_at) "
                "VALUES (?, 'ES_MULTI_VAT.pdf', 'y', '2', 1, 'pypdfium2', 'ready', '2026-01-01')",
                (pid,),
            ).lastrowid
        )
        for name, val, num in [("Subtotal", "1.000,00 EUR", 1000.0), ("VAT", "350,00 EUR", 350.0), ("IRPF", "150,00 EUR", 150.0), ("Total", "1.200,00 EUR", 1200.0)]:
            conn.execute(
                "INSERT INTO cells (doc_id, col_id, value, normalized_number, confidence, quote, page_no, bbox_json, status, verified, validation_flag, validation_msg, updated_at) "
                "VALUES (?, ?, ?, ?, 'high', 'q', 1, '[]', 'done', 0, 'none', '', '2026-01-01')",
                (d2, col_ids[name], val, num),
            )
        res = {r["doc_id"]: r for r in evaluate_project_validations(conn, pid)}
        assert res[d1]["status"] == "ok", res[d1]
        assert res[d2]["status"] == "ok", res[d2]

        # Credit note with negative subtotal & negative IRPF: -1000 + (-210) - (-150) == -1060
        d3 = int(
            conn.execute(
                "INSERT INTO documents (project_id, filename, filepath, sha256, page_count, parser_engine, status, created_at) "
                "VALUES (?, 'ES_CREDIT_IRPF.pdf', 'z', '3', 1, 'pypdfium2', 'ready', '2026-01-01')",
                (pid,),
            ).lastrowid
        )
        for name, val, num in [("Subtotal", "-1.000,00 EUR", -1000.0), ("VAT", "-210,00 EUR", -210.0), ("IRPF", "-EUR 150,00", -150.0), ("Total", "-1.060,00 EUR", -1060.0)]:
            conn.execute(
                "INSERT INTO cells (doc_id, col_id, value, normalized_number, confidence, quote, page_no, bbox_json, status, verified, validation_flag, validation_msg, updated_at) "
                "VALUES (?, ?, ?, ?, 'high', 'q', 1, '[]', 'done', 0, 'none', '', '2026-01-01')",
                (d3, col_ids[name], val, num),
            )
        assert parse_number("-EUR 150,00") == pytest.approx(-150.0)
        res3 = {r["doc_id"]: r for r in evaluate_project_validations(conn, pid)}
        assert res3[d3]["status"] == "ok", res3[d3]


def test_scanned_image_pdf_ocr_fallback(tmp_path):
    from io import BytesIO
    import numpy as np
    from PIL import Image
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen.canvas import Canvas
    from app.parser import ocr_available

    if not ocr_available():
        pytest.skip("RapidOCR optional extra not installed")

    # Render a clean digital invoice to a rotated noisy image-only PDF (0 embedded text chars!)
    src_pdf = tmp_path / "src_digital.pdf"
    c = Canvas(str(src_pdf), pagesize=A4)
    c.setFont("Helvetica-Bold", 18)
    c.drawString(60, 760, "FACTURA SCAN-2026-99")
    c.setFont("Helvetica", 13)
    c.drawString(60, 700, "Base Imponible: 1000,00 EUR")
    c.drawString(60, 670, "IVA 21%: 210,00 EUR")
    c.drawString(60, 640, "Total Factura: 1210,00 EUR")
    c.save()

    import pypdfium2 as pdfium
    doc = pdfium.PdfDocument(str(src_pdf))
    bmp = doc[0].render(scale=200.0 / 72.0)
    pil = bmp.to_pil().convert("RGB").rotate(2.6, resample=Image.Resampling.BICUBIC, fillcolor=(248, 246, 242))
    bmp.close()
    doc.close()

    # Add light scan noise
    rng = np.random.default_rng(42)
    noisy = np.clip(np.asarray(pil, dtype=np.float32) + rng.normal(0, 5.0, (pil.height, pil.width, 3)), 0, 255).astype(np.uint8)
    buf = BytesIO()
    Image.fromarray(noisy).save(buf, format="JPEG", quality=78)
    buf.seek(0)

    scan_pdf = tmp_path / "scanned_rotated.pdf"
    c2 = Canvas(str(scan_pdf), pagesize=A4)
    c2.drawImage(ImageReader(buf), 0, 0, width=A4[0], height=A4[1])
    c2.save()

    parsed = parse_pdf(scan_pdf, engine="auto")
    assert parsed.parser_engine == "pypdfium2+rapidocr"
    joined = " ".join(b.text for b in parsed.blocks)
    assert "1210" in joined.replace(".", "").replace(",", "").replace(" ", "") or "1210" in joined, joined
    assert all(0.0 <= b.x0 <= b.x1 <= 1.0 and 0.0 <= b.y0 <= b.y1 <= 1.0 for b in parsed.blocks)




