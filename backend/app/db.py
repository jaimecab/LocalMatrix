"""SQLite persistence layer (WAL mode, FTS5 full-text index, foreign keys ON)."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

from .config import DEFAULT_AIR_GAP, DEFAULT_OLLAMA_URL, DB_PATH, ensure_dirs

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS projects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    template_id TEXT NOT NULL DEFAULT 'custom',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL,
    filename TEXT NOT NULL,
    filepath TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    page_count INTEGER NOT NULL DEFAULT 1,
    parser_engine TEXT NOT NULL DEFAULT 'pypdfium2',
    status TEXT NOT NULL DEFAULT 'ready',
    created_at TEXT NOT NULL,
    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS blocks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_id INTEGER NOT NULL,
    page_no INTEGER NOT NULL,
    block_idx INTEGER NOT NULL,
    text TEXT NOT NULL,
    x0 REAL NOT NULL,
    y0 REAL NOT NULL,
    x1 REAL NOT NULL,
    y1 REAL NOT NULL,
    FOREIGN KEY (doc_id) REFERENCES documents(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_blocks_doc_page ON blocks(doc_id, page_no, block_idx);

CREATE VIRTUAL TABLE IF NOT EXISTS blocks_fts USING fts5(
    text,
    block_id UNINDEXED,
    doc_id UNINDEXED
);

CREATE TABLE IF NOT EXISTS columns (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    prompt TEXT NOT NULL,
    data_type TEXT NOT NULL DEFAULT 'text',
    position INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS cells (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_id INTEGER NOT NULL,
    col_id INTEGER NOT NULL,
    value TEXT NOT NULL DEFAULT '',
    normalized_number REAL,
    confidence TEXT NOT NULL DEFAULT 'pending',
    quote TEXT NOT NULL DEFAULT '',
    page_no INTEGER,
    bbox_json TEXT NOT NULL DEFAULT '[]',
    status TEXT NOT NULL DEFAULT 'pending',
    verified INTEGER NOT NULL DEFAULT 0,
    validation_flag TEXT NOT NULL DEFAULT 'none',
    validation_msg TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL,
    UNIQUE(doc_id, col_id),
    FOREIGN KEY (doc_id) REFERENCES documents(id) ON DELETE CASCADE,
    FOREIGN KEY (col_id) REFERENCES columns(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS validation_rules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    formula_expr TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1,
    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def init_db(db_path: Path = DB_PATH) -> None:
    if db_path == DB_PATH:
        ensure_dirs()
    else:
        db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), timeout=30.0)
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        conn.executescript(SCHEMA_SQL)
        defaults = {
            "air_gap_mode": "true" if DEFAULT_AIR_GAP else "false",
            "llm_provider": "ollama",
            "llm_base_url": DEFAULT_OLLAMA_URL,
            "llm_model": "gemma3:4b",
            "llm_api_key": "",
            "parser_engine": "auto",
        }
        for k, v in defaults.items():
            conn.execute(
                "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (k, v)
            )
        conn.commit()
    finally:
        conn.close()


@contextmanager
def get_conn(db_path: Path = DB_PATH) -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(str(db_path), timeout=30.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_settings(conn: sqlite3.Connection) -> dict[str, object]:
    rows = conn.execute("SELECT key, value FROM settings").fetchall()
    raw = {r["key"]: r["value"] for r in rows}
    return {
        "air_gap_mode": raw.get("air_gap_mode", "true").lower() == "true",
        "llm_provider": raw.get("llm_provider", "ollama"),
        "llm_base_url": raw.get("llm_base_url", DEFAULT_OLLAMA_URL),
        "llm_model": raw.get("llm_model", "gemma3:4b"),
        "llm_api_key": raw.get("llm_api_key", ""),
        "parser_engine": raw.get("parser_engine", "auto"),
    }


def update_settings(conn: sqlite3.Connection, updates: dict[str, object]) -> dict[str, object]:
    allowed = {
        "air_gap_mode",
        "llm_provider",
        "llm_base_url",
        "llm_model",
        "llm_api_key",
        "parser_engine",
    }
    for key, value in updates.items():
        if key not in allowed:
            continue
        if isinstance(value, bool):
            stored = "true" if value else "false"
        else:
            stored = str(value)
        conn.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, stored),
        )
    return get_settings(conn)


def parse_bbox_json(bbox_json: str) -> list[dict[str, float]]:
    if not bbox_json:
        return []
    try:
        data = json.loads(bbox_json)
        if isinstance(data, list):
            return [
                b for b in data
                if isinstance(b, dict) and {"x0", "y0", "x1", "y1"} <= set(b.keys())
            ]
        return []
    except json.JSONDecodeError:
        return []
