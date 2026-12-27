"""Configuration, filesystem paths, and air-gap URL security guards."""

from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import urlparse

BASE_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = BASE_DIR / "backend"
_IS_REPO_CHECKOUT = (BASE_DIR / "pyproject.toml").exists()
_DEFAULT_DATA_DIR = (BASE_DIR / "data") if _IS_REPO_CHECKOUT else (Path.home() / ".localmatrix" / "data")
DATA_DIR = Path(os.environ.get("LOCALMATRIX_DATA_DIR", str(_DEFAULT_DATA_DIR)))
UPLOAD_DIR = DATA_DIR / "uploads"
DEMO_DIR = BASE_DIR / "demo_docs"
DB_PATH = DATA_DIR / "localmatrix.db"
FRONTEND_DIST = BASE_DIR / "frontend" / "dist"

DEFAULT_OLLAMA_URL = os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
DEFAULT_AIR_GAP = os.environ.get("LOCALMATRIX_AIR_GAP", "true").lower() in {"1", "true", "yes"}

ALLOWED_LOCAL_HOSTS = {
    "localhost",
    "127.0.0.1",
    "::1",
    "host.docker.internal",
}


def ensure_dirs() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


def is_local_url(url: str) -> bool:
    """Return True strictly if URL points to a loopback / local container host."""
    try:
        parsed = urlparse(url.strip())
    except ValueError:
        return False
    if parsed.scheme not in {"http", "https"}:
        return False
    hostname = (parsed.hostname or "").lower().rstrip(".")
    return hostname in ALLOWED_LOCAL_HOSTS


def assert_url_allowed(url: str, air_gap_mode: bool) -> None:
    """Raise PermissionError if air-gap mode is active and URL is external."""
    if air_gap_mode and not is_local_url(url):
        raise PermissionError(
            f"Air-Gap Mode blocked outbound connection to non-local host: {url}"
        )
