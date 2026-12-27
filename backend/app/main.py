"""LocalMatrix FastAPI server — 100% local, air-gap-first document matrix engine."""

from __future__ import annotations

import asyncio
import json
import re
import shutil
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .config import (
    DEMO_DIR,
    FRONTEND_DIST,
    UPLOAD_DIR,
    assert_url_allowed,
    ensure_dirs,
    is_local_url,
)
from .db import (
    get_conn,
    get_settings,
    init_db,
    parse_bbox_json,
    update_settings,
    utc_now,
)
from .exporter import export_project_csv, export_project_xlsx
from .llm import extract_cell, list_ollama_models
from .parser import docling_available, parse_pdf
from .retrieval import select_relevant_blocks
from .templates import get_template, list_templates
from .validator import evaluate_project_validations, parse_number, validate_formula_syntax


@asynccontextmanager
async def lifespan(_app: FastAPI):
    ensure_dirs()
    init_db()
    yield


app = FastAPI(
    title="LocalMatrix",
    version="0.2.0",
    description="Open-source, air-gapped tabular document review with exact visual PDF citations.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:8420",
        "http://127.0.0.1:8420",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ------------------------- Pydantic Schemas ------------------------- #

class SettingsPatch(BaseModel):
    air_gap_mode: bool | None = None
    llm_provider: str | None = None
    llm_base_url: str | None = None
    llm_model: str | None = None
    llm_api_key: str | None = None
    parser_engine: str | None = None


class ProjectCreate(BaseModel):
    name: str
    template_id: str = "contracts"


class ColumnCreate(BaseModel):
    name: str
    prompt: str
    data_type: str = "text"


class ColumnUpdate(BaseModel):
    name: str | None = None
    prompt: str | None = None
    data_type: str | None = None


class CellPatch(BaseModel):
    value: str | None = None
    verified: bool | None = None


class ValidationRuleCreate(BaseModel):
    name: str
    formula_expr: str


class ValidationRuleUpdate(BaseModel):
    name: str | None = None
    formula_expr: str | None = None
    active: bool | None = None


# ------------------------- Internal Helpers ------------------------- #

def _safe_filename(name: str) -> str:
    base = Path(name).name
    cleaned = re.sub(r"[^a-zA-Z0-9._\- ]+", "_", base).strip()
    return cleaned or "document.pdf"


def _ingest_pdf(conn, project_id: int, filename: str, dest_path: Path, parser_engine: str) -> dict[str, Any]:
    parsed = parse_pdf(dest_path, engine=parser_engine)
    now = utc_now()
    cur = conn.execute(
        "INSERT INTO documents (project_id, filename, filepath, sha256, page_count, parser_engine, status, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, 'ready', ?)",
        (
            project_id,
            filename,
            str(dest_path),
            parsed.sha256,
            parsed.page_count,
            parsed.parser_engine,
            now,
        ),
    )
    doc_id = int(cur.lastrowid)
    for b in parsed.blocks:
        bcur = conn.execute(
            "INSERT INTO blocks (doc_id, page_no, block_idx, text, x0, y0, x1, y1) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (doc_id, b.page_no, b.block_idx, b.text, b.x0, b.y0, b.x1, b.y1),
        )
        bid = int(bcur.lastrowid)
        conn.execute(
            "INSERT INTO blocks_fts (text, block_id, doc_id) VALUES (?, ?, ?)",
            (b.text, bid, doc_id),
        )
    return {
        "id": doc_id,
        "project_id": project_id,
        "filename": filename,
        "page_count": parsed.page_count,
        "parser_engine": parsed.parser_engine,
        "block_count": len(parsed.blocks),
        "status": "ready",
        "created_at": now,
    }


def _apply_template_if_needed(conn, project_id: int, template_id: str, force: bool = False) -> None:
    tpl = get_template(template_id)
    if not tpl:
        return
    existing_cols = conn.execute(
        "SELECT COUNT(*) AS c FROM columns WHERE project_id=?", (project_id,)
    ).fetchone()["c"]
    if existing_cols == 0 or force:
        if force and existing_cols > 0:
            conn.execute("DELETE FROM columns WHERE project_id=?", (project_id,))
            conn.execute("DELETE FROM validation_rules WHERE project_id=?", (project_id,))
        for pos, col in enumerate(tpl["columns"]):
            conn.execute(
                "INSERT INTO columns (project_id, name, prompt, data_type, position) VALUES (?, ?, ?, ?, ?)",
                (project_id, col["name"], col["prompt"], col["data_type"], pos),
            )
        for rule in tpl.get("validation_rules", []):
            conn.execute(
                "INSERT INTO validation_rules (project_id, name, formula_expr, active) VALUES (?, ?, ?, 1)",
                (project_id, rule["name"], rule["formula_expr"]),
            )


def _serialize_cell(row) -> dict[str, Any]:
    return {
        "id": int(row["id"]),
        "doc_id": int(row["doc_id"]),
        "col_id": int(row["col_id"]),
        "value": str(row["value"]),
        "normalized_number": row["normalized_number"],
        "confidence": str(row["confidence"]),
        "quote": str(row["quote"]),
        "page_no": row["page_no"],
        "bboxes": parse_bbox_json(str(row["bbox_json"])),
        "status": str(row["status"]),
        "verified": bool(row["verified"]),
        "validation_flag": str(row["validation_flag"]),
        "validation_msg": str(row["validation_msg"]),
        "updated_at": str(row["updated_at"]),
    }


def _public_settings(s: dict[str, object]) -> dict[str, object]:
    # Never expose raw API keys back to frontend
    out = dict(s)
    raw_key = str(out.get("llm_api_key", ""))
    out["has_api_key"] = bool(raw_key)
    out["llm_api_key"] = ""
    out["is_local_endpoint"] = is_local_url(str(out.get("llm_base_url", "")))
    return out


# ------------------------- Health & Settings ------------------------- #

@app.get("/api/health")
async def health():
    with get_conn() as conn:
        settings = get_settings(conn)
    reachable, models = await list_ollama_models(
        str(settings["llm_base_url"]),
        air_gap_mode=bool(settings["air_gap_mode"]),
    )
    return {
        "status": "ok",
        "version": app.version,
        "air_gap_mode": bool(settings["air_gap_mode"]),
        "llm_provider": settings["llm_provider"],
        "llm_model": settings["llm_model"],
        "ollama_reachable": reachable,
        "ollama_models": models,
        "docling_available": docling_available(),
    }


@app.get("/api/settings")
async def api_get_settings():
    with get_conn() as conn:
        s = get_settings(conn)
    reachable, models = await list_ollama_models(
        str(s["llm_base_url"]), air_gap_mode=bool(s["air_gap_mode"])
    )
    return {
        **_public_settings(s),
        "ollama_reachable": reachable,
        "ollama_models": models,
        "docling_available": docling_available(),
    }


@app.put("/api/settings")
async def api_put_settings(payload: SettingsPatch):
    updates = payload.model_dump(exclude_none=True)
    # Keep existing API key if UI sends empty placeholder string
    if updates.get("llm_api_key") == "":
        updates.pop("llm_api_key", None)

    with get_conn() as conn:
        current = get_settings(conn)
        next_air_gap = bool(updates.get("air_gap_mode", current["air_gap_mode"]))
        next_url = str(updates.get("llm_base_url", current["llm_base_url"]))
        try:
            assert_url_allowed(next_url, next_air_gap)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        saved = update_settings(conn, updates)

    reachable, models = await list_ollama_models(
        str(saved["llm_base_url"]), air_gap_mode=bool(saved["air_gap_mode"])
    )
    return {
        **_public_settings(saved),
        "ollama_reachable": reachable,
        "ollama_models": models,
        "docling_available": docling_available(),
    }


@app.get("/api/templates")
def api_templates():
    return {"templates": list_templates()}


# ------------------------- Projects ------------------------- #

@app.get("/api/projects")
def api_list_projects():
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT p.id, p.name, p.template_id, p.created_at,
                   (SELECT COUNT(*) FROM documents d WHERE d.project_id = p.id) AS doc_count,
                   (SELECT COUNT(*) FROM columns c WHERE c.project_id = p.id) AS col_count
            FROM projects p
            ORDER BY p.id DESC
            """
        ).fetchall()
    return {"projects": [dict(r) for r in rows]}


@app.post("/api/projects")
def api_create_project(payload: ProjectCreate):
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Project name is required.")
    with get_conn() as conn:
        now = utc_now()
        cur = conn.execute(
            "INSERT INTO projects (name, template_id, created_at) VALUES (?, ?, ?)",
            (name, payload.template_id, now),
        )
        pid = int(cur.lastrowid)
        _apply_template_if_needed(conn, pid, payload.template_id)
        row = conn.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()
    return dict(row)


@app.delete("/api/projects/{project_id}")
def api_delete_project(project_id: int):
    with get_conn() as conn:
        docs = conn.execute(
            "SELECT filepath FROM documents WHERE project_id=?", (project_id,)
        ).fetchall()
        cur = conn.execute("DELETE FROM projects WHERE id=?", (project_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Project not found.")
    for d in docs:
        try:
            fp = Path(d["filepath"])
            if fp.exists() and UPLOAD_DIR in fp.parents:
                fp.unlink()
        except OSError:
            pass
    return {"deleted": project_id}


@app.get("/api/projects/{project_id}/matrix")
def api_get_matrix(project_id: int):
    with get_conn() as conn:
        project = conn.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone()
        if not project:
            raise HTTPException(status_code=404, detail="Project not found.")
        docs = conn.execute(
            "SELECT id, project_id, filename, page_count, parser_engine, status, created_at "
            "FROM documents WHERE project_id=? ORDER BY id ASC",
            (project_id,),
        ).fetchall()
        cols = conn.execute(
            "SELECT id, project_id, name, prompt, data_type, position "
            "FROM columns WHERE project_id=? ORDER BY position ASC, id ASC",
            (project_id,),
        ).fetchall()
        cell_rows = conn.execute(
            "SELECT c.* FROM cells c JOIN documents d ON d.id = c.doc_id WHERE d.project_id=?",
            (project_id,),
        ).fetchall()
        rules = conn.execute(
            "SELECT id, project_id, name, formula_expr, active FROM validation_rules WHERE project_id=?",
            (project_id,),
        ).fetchall()
    return {
        "project": dict(project),
        "documents": [dict(d) for d in docs],
        "columns": [dict(c) for c in cols],
        "cells": [_serialize_cell(r) for r in cell_rows],
        "validation_rules": [dict(r) for r in rules],
    }


# ------------------------- Demo Pack & Documents ------------------------- #

@app.post("/api/projects/{project_id}/demo/{pack}")
def api_load_demo(project_id: int, pack: str):
    if pack not in {"contracts", "invoices"}:
        raise HTTPException(status_code=400, detail="Unknown demo pack. Use 'contracts' or 'invoices'.")
    pack_dir = DEMO_DIR / pack
    if not pack_dir.exists():
        raise HTTPException(status_code=404, detail=f"Demo pack directory not found: {pack_dir}")
    pdf_files = sorted(pack_dir.glob("*.pdf"))
    if not pdf_files:
        raise HTTPException(status_code=404, detail=f"No PDF files found in demo pack '{pack}'.")

    with get_conn() as conn:
        project = conn.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone()
        if not project:
            raise HTTPException(status_code=404, detail="Project not found.")
        settings = get_settings(conn)
        parser_engine = str(settings.get("parser_engine", "auto"))

        # Seed matching template columns & validation rules if project has no docs yet
        existing_docs = conn.execute(
            "SELECT COUNT(*) AS c FROM documents WHERE project_id=?", (project_id,)
        ).fetchone()["c"]
        if existing_docs == 0:
            conn.execute("UPDATE projects SET template_id=? WHERE id=?", (pack, project_id))
            _apply_template_if_needed(conn, project_id, pack, force=True)

        existing_names = {
            r["filename"]
            for r in conn.execute("SELECT filename FROM documents WHERE project_id=?", (project_id,)).fetchall()
        }
        ingested = []
        for src in pdf_files:
            if src.name in existing_names:
                continue
            dest = UPLOAD_DIR / f"{project_id}_{uuid.uuid4().hex[:8]}_{_safe_filename(src.name)}"
            shutil.copy2(src, dest)
            ingested.append(_ingest_pdf(conn, project_id, src.name, dest, parser_engine))

    return {"pack": pack, "ingested": ingested}


@app.post("/api/projects/{project_id}/documents")
async def api_upload_documents(project_id: int, files: list[UploadFile] = File(...)):
    with get_conn() as conn:
        project = conn.execute("SELECT id FROM projects WHERE id=?", (project_id,)).fetchone()
        if not project:
            raise HTTPException(status_code=404, detail="Project not found.")
        settings = get_settings(conn)
        parser_engine = str(settings.get("parser_engine", "auto"))

    ingested = []
    for f in files:
        if not f.filename or not f.filename.lower().endswith(".pdf"):
            continue
        safe = _safe_filename(f.filename)
        dest = UPLOAD_DIR / f"{project_id}_{uuid.uuid4().hex[:8]}_{safe}"
        data = await f.read()
        dest.write_bytes(data)
        with get_conn() as conn:
            ingested.append(_ingest_pdf(conn, project_id, safe, dest, parser_engine))

    if not ingested:
        raise HTTPException(status_code=400, detail="Please upload at least one valid PDF file.")
    return {"documents": ingested}


@app.delete("/api/documents/{doc_id}")
def api_delete_document(doc_id: int):
    with get_conn() as conn:
        row = conn.execute("SELECT filepath FROM documents WHERE id=?", (doc_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Document not found.")
        conn.execute("DELETE FROM blocks_fts WHERE doc_id=?", (doc_id,))
        conn.execute("DELETE FROM documents WHERE id=?", (doc_id,))
    try:
        fp = Path(row["filepath"])
        if fp.exists() and UPLOAD_DIR in fp.parents:
            fp.unlink()
    except OSError:
        pass
    return {"deleted": doc_id}


@app.get("/api/documents/{doc_id}/pdf")
def api_serve_pdf(doc_id: int):
    with get_conn() as conn:
        row = conn.execute("SELECT filepath, filename FROM documents WHERE id=?", (doc_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Document not found.")
    fp = Path(row["filepath"])
    if not fp.exists():
        raise HTTPException(status_code=404, detail="PDF file missing on disk.")
    return FileResponse(
        path=str(fp),
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{row["filename"]}"'},
    )


# ------------------------- Columns & Rules ------------------------- #

@app.post("/api/projects/{project_id}/columns")
def api_add_column(project_id: int, payload: ColumnCreate):
    with get_conn() as conn:
        if not conn.execute("SELECT id FROM projects WHERE id=?", (project_id,)).fetchone():
            raise HTTPException(status_code=404, detail="Project not found.")
        max_pos = conn.execute(
            "SELECT COALESCE(MAX(position), -1) AS m FROM columns WHERE project_id=?",
            (project_id,),
        ).fetchone()["m"]
        cur = conn.execute(
            "INSERT INTO columns (project_id, name, prompt, data_type, position) VALUES (?, ?, ?, ?, ?)",
            (project_id, payload.name.strip(), payload.prompt.strip(), payload.data_type, int(max_pos) + 1),
        )
        row = conn.execute("SELECT * FROM columns WHERE id=?", (int(cur.lastrowid),)).fetchone()
    return dict(row)


@app.put("/api/columns/{col_id}")
def api_update_column(col_id: int, payload: ColumnUpdate):
    updates = payload.model_dump(exclude_none=True)
    if not updates:
        raise HTTPException(status_code=400, detail="No fields to update.")
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM columns WHERE id=?", (col_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Column not found.")
        sets = ", ".join(f"{k}=?" for k in updates)
        conn.execute(f"UPDATE columns SET {sets} WHERE id=?", (*updates.values(), col_id))
        updated = conn.execute("SELECT * FROM columns WHERE id=?", (col_id,)).fetchone()
    return dict(updated)


@app.delete("/api/columns/{col_id}")
def api_delete_column(col_id: int):
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM columns WHERE id=?", (col_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Column not found.")
    return {"deleted": col_id}


@app.post("/api/projects/{project_id}/rules")
def api_add_rule(project_id: int, payload: ValidationRuleCreate):
    name = payload.name.strip()
    formula = payload.formula_expr.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Rule name is required.")
    ok, err = validate_formula_syntax(formula)
    if not ok:
        raise HTTPException(status_code=400, detail=err)
    with get_conn() as conn:
        if not conn.execute("SELECT id FROM projects WHERE id=?", (project_id,)).fetchone():
            raise HTTPException(status_code=404, detail="Project not found.")
        cur = conn.execute(
            "INSERT INTO validation_rules (project_id, name, formula_expr, active) VALUES (?, ?, ?, 1)",
            (project_id, name, formula),
        )
        rule = dict(conn.execute("SELECT * FROM validation_rules WHERE id=?", (int(cur.lastrowid),)).fetchone())
        results = evaluate_project_validations(conn, project_id)
        cell_rows = conn.execute(
            "SELECT c.* FROM cells c JOIN documents d ON d.id = c.doc_id WHERE d.project_id=?",
            (project_id,),
        ).fetchall()
    return {"rule": rule, "results": results, "cells": [_serialize_cell(r) for r in cell_rows]}


@app.patch("/api/rules/{rule_id}")
def api_update_rule(rule_id: int, payload: ValidationRuleUpdate):
    updates = payload.model_dump(exclude_none=True)
    if not updates:
        raise HTTPException(status_code=400, detail="No fields to update.")
    if "formula_expr" in updates:
        formula = str(updates["formula_expr"]).strip()
        ok, err = validate_formula_syntax(formula)
        if not ok:
            raise HTTPException(status_code=400, detail=err)
        updates["formula_expr"] = formula
    if "name" in updates:
        updates["name"] = str(updates["name"]).strip()
        if not updates["name"]:
            raise HTTPException(status_code=400, detail="Rule name cannot be empty.")
    if "active" in updates:
        updates["active"] = 1 if updates["active"] else 0

    with get_conn() as conn:
        row = conn.execute("SELECT * FROM validation_rules WHERE id=?", (rule_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Validation rule not found.")
        project_id = int(row["project_id"])
        sets = ", ".join(f"{k}=?" for k in updates)
        conn.execute(f"UPDATE validation_rules SET {sets} WHERE id=?", (*updates.values(), rule_id))
        rule = dict(conn.execute("SELECT * FROM validation_rules WHERE id=?", (rule_id,)).fetchone())
        results = evaluate_project_validations(conn, project_id)
        cell_rows = conn.execute(
            "SELECT c.* FROM cells c JOIN documents d ON d.id = c.doc_id WHERE d.project_id=?",
            (project_id,),
        ).fetchall()
    return {"rule": rule, "results": results, "cells": [_serialize_cell(r) for r in cell_rows]}


@app.delete("/api/rules/{rule_id}")
def api_delete_rule(rule_id: int):
    with get_conn() as conn:
        row = conn.execute("SELECT project_id FROM validation_rules WHERE id=?", (rule_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Validation rule not found.")
        project_id = int(row["project_id"])
        conn.execute("DELETE FROM validation_rules WHERE id=?", (rule_id,))
        results = evaluate_project_validations(conn, project_id)
        cell_rows = conn.execute(
            "SELECT c.* FROM cells c JOIN documents d ON d.id = c.doc_id WHERE d.project_id=?",
            (project_id,),
        ).fetchall()
    return {"deleted": rule_id, "results": results, "cells": [_serialize_cell(r) for r in cell_rows]}


# ------------------------- Cells & Validation ------------------------- #

@app.patch("/api/cells/{cell_id}")
def api_patch_cell(cell_id: int, payload: CellPatch):
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM cells WHERE id=?", (cell_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Cell not found.")
        new_value = str(payload.value) if payload.value is not None else str(row["value"])
        new_verified = int(payload.verified) if payload.verified is not None else int(row["verified"])
        new_num = parse_number(new_value) if payload.value is not None else row["normalized_number"]
        now = utc_now()
        conn.execute(
            "UPDATE cells SET value=?, normalized_number=?, verified=?, updated_at=? WHERE id=?",
            (new_value, new_num, new_verified, now, cell_id),
        )
        # Re-run project math validation when a cell value is edited
        doc = conn.execute("SELECT project_id FROM documents WHERE id=?", (int(row["doc_id"]),)).fetchone()
        if doc and payload.value is not None:
            evaluate_project_validations(conn, int(doc["project_id"]))
        updated = conn.execute("SELECT * FROM cells WHERE id=?", (cell_id,)).fetchone()
    return _serialize_cell(updated)


@app.post("/api/projects/{project_id}/validate")
def api_validate_project(project_id: int):
    with get_conn() as conn:
        results = evaluate_project_validations(conn, project_id)
        cell_rows = conn.execute(
            "SELECT c.* FROM cells c JOIN documents d ON d.id = c.doc_id WHERE d.project_id=?",
            (project_id,),
        ).fetchall()
    return {"results": results, "cells": [_serialize_cell(r) for r in cell_rows]}


# ------------------------- SSE Extraction Stream ------------------------- #

def _sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@app.get("/api/projects/{project_id}/run")
async def api_run_extraction(
    project_id: int,
    force: bool = Query(default=False),
    doc_id: int | None = Query(default=None),
    col_id: int | None = Query(default=None),
):
    with get_conn() as conn:
        project = conn.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone()
        if not project:
            raise HTTPException(status_code=404, detail="Project not found.")
        settings = get_settings(conn)
        try:
            assert_url_allowed(str(settings["llm_base_url"]), bool(settings["air_gap_mode"]))
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

        docs_q = "SELECT * FROM documents WHERE project_id=?"
        docs_params: list[Any] = [project_id]
        if doc_id is not None:
            docs_q += " AND id=?"
            docs_params.append(doc_id)
        docs_q += " ORDER BY id ASC"
        docs = [dict(r) for r in conn.execute(docs_q, docs_params).fetchall()]

        cols_q = "SELECT * FROM columns WHERE project_id=?"
        cols_params: list[Any] = [project_id]
        if col_id is not None:
            cols_q += " AND id=?"
            cols_params.append(col_id)
        cols_q += " ORDER BY position ASC, id ASC"
        cols = [dict(r) for r in conn.execute(cols_q, cols_params).fetchall()]

        existing = {
            (int(r["doc_id"]), int(r["col_id"])): str(r["status"])
            for r in conn.execute(
                "SELECT c.doc_id, c.col_id, c.status FROM cells c "
                "JOIN documents d ON d.id = c.doc_id WHERE d.project_id=?",
                (project_id,),
            ).fetchall()
        }

    # Build work queue
    tasks: list[tuple[dict, dict]] = []
    for d in docs:
        for c in cols:
            key = (int(d["id"]), int(c["id"]))
            if not force and existing.get(key) == "done":
                continue
            tasks.append((d, c))

    async def event_stream():
        total = len(tasks)
        yield _sse("run_started", {"project_id": project_id, "total": total, "model": settings["llm_model"]})

        completed = 0
        for d, c in tasks:
            d_id = int(d["id"])
            c_id = int(c["id"])
            yield _sse("cell_started", {"doc_id": d_id, "col_id": c_id, "completed": completed, "total": total})

            try:
                with get_conn() as conn:
                    blocks = select_relevant_blocks(conn, d_id, str(c["name"]), str(c["prompt"]))

                res = await extract_cell(
                    doc_filepath=Path(str(d["filepath"])),
                    blocks=blocks,
                    col_name=str(c["name"]),
                    col_prompt=str(c["prompt"]),
                    data_type=str(c["data_type"]),
                    provider=str(settings["llm_provider"]),
                    base_url=str(settings["llm_base_url"]),
                    model=str(settings["llm_model"]),
                    api_key=str(settings["llm_api_key"]),
                    air_gap_mode=bool(settings["air_gap_mode"]),
                )
                now = utc_now()
                with get_conn() as conn:
                    conn.execute(
                        """
                        INSERT INTO cells (doc_id, col_id, value, normalized_number, confidence, quote, page_no, bbox_json, status, verified, validation_flag, validation_msg, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'done', 0, 'none', '', ?)
                        ON CONFLICT(doc_id, col_id) DO UPDATE SET
                            value=excluded.value,
                            normalized_number=excluded.normalized_number,
                            confidence=excluded.confidence,
                            quote=excluded.quote,
                            page_no=excluded.page_no,
                            bbox_json=excluded.bbox_json,
                            status='done',
                            updated_at=excluded.updated_at
                        """,
                        (
                            d_id,
                            c_id,
                            res.value,
                            res.normalized_number,
                            res.confidence,
                            res.quote,
                            res.page_no,
                            json.dumps(res.bboxes),
                            now,
                        ),
                    )
                    row = conn.execute(
                        "SELECT * FROM cells WHERE doc_id=? AND col_id=?", (d_id, c_id)
                    ).fetchone()
                    cell_payload = _serialize_cell(row)
                completed += 1
                yield _sse(
                    "cell_updated",
                    {"cell": cell_payload, "completed": completed, "total": total},
                )
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                now = utc_now()
                err_msg = str(exc)[:300]
                with get_conn() as conn:
                    conn.execute(
                        """
                        INSERT INTO cells (doc_id, col_id, value, normalized_number, confidence, quote, page_no, bbox_json, status, verified, validation_flag, validation_msg, updated_at)
                        VALUES (?, ?, ?, NULL, 'low', '', NULL, '[]', 'error', 0, 'none', ?, ?)
                        ON CONFLICT(doc_id, col_id) DO UPDATE SET
                            value=excluded.value,
                            confidence='low',
                            status='error',
                            validation_msg=excluded.validation_msg,
                            updated_at=excluded.updated_at
                        """,
                        (d_id, c_id, f"Error: {err_msg}", err_msg, now),
                    )
                    row = conn.execute(
                        "SELECT * FROM cells WHERE doc_id=? AND col_id=?", (d_id, c_id)
                    ).fetchone()
                    cell_payload = _serialize_cell(row)
                completed += 1
                yield _sse(
                    "cell_updated",
                    {"cell": cell_payload, "completed": completed, "total": total, "error": err_msg},
                )

        # Deterministic post-run math validation
        with get_conn() as conn:
            val_results = evaluate_project_validations(conn, project_id)
            all_cells = [
                _serialize_cell(r)
                for r in conn.execute(
                    "SELECT c.* FROM cells c JOIN documents d ON d.id = c.doc_id WHERE d.project_id=?",
                    (project_id,),
                ).fetchall()
            ]
        yield _sse("validation_done", {"results": val_results, "cells": all_cells})
        yield _sse("run_complete", {"project_id": project_id, "completed": completed, "total": total})

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


# ------------------------- Exports ------------------------- #

@app.get("/api/projects/{project_id}/export/xlsx")
def api_export_xlsx(project_id: int):
    with get_conn() as conn:
        project = conn.execute("SELECT name FROM projects WHERE id=?", (project_id,)).fetchone()
        if not project:
            raise HTTPException(status_code=404, detail="Project not found.")
        xlsx_bytes = export_project_xlsx(conn, project_id)
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", str(project["name"])).strip("_") or "matrix"
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="LocalMatrix_{slug}.xlsx"'},
    )


@app.get("/api/projects/{project_id}/export/csv")
def api_export_csv(project_id: int):
    with get_conn() as conn:
        project = conn.execute("SELECT name FROM projects WHERE id=?", (project_id,)).fetchone()
        if not project:
            raise HTTPException(status_code=404, detail="Project not found.")
        csv_text = export_project_csv(conn, project_id)
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", str(project["name"])).strip("_") or "matrix"
    return Response(
        content=csv_text.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="LocalMatrix_{slug}.csv"'},
    )


# ------------------------- Static Frontend Serving ------------------------- #

if FRONTEND_DIST.exists():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API endpoint not found.")
        candidate = FRONTEND_DIST / full_path
        if full_path and candidate.is_file():
            return FileResponse(str(candidate))
        return FileResponse(str(FRONTEND_DIST / "index.html"))
