"""One-command CLI launcher & environment self-check for LocalMatrix."""

from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import webbrowser
from pathlib import Path

import uvicorn

from .config import DEFAULT_OLLAMA_URL, FRONTEND_DIST, ensure_dirs
from .parser import docling_available


def _check_ollama(url: str) -> dict:
    try:
        import httpx

        with httpx.Client(timeout=2.0) as client:
            r = client.get(f"{url.rstrip('/')}/api/tags")
            if r.status_code == 200:
                models = [m.get("name", "") for m in r.json().get("models", []) if isinstance(m, dict)]
                return {"reachable": True, "url": url, "models": models}
    except Exception:
        pass
    return {"reachable": False, "url": url, "models": []}


def _check_ocr() -> dict:
    try:
        from .parser import ocr_engine_name

        eng = ocr_engine_name()
        return {"available": eng is not None, "engine": eng}
    except Exception:
        return {"available": False, "engine": None}


def _check_pypdfium() -> bool:
    try:
        import pypdfium2  # noqa: F401
        return True
    except Exception:
        return False


def build_check_report() -> dict:
    from .config import DATA_DIR

    return {
        "version": "0.5.0",
        "python": sys.version.split()[0],
        "data_dir": str(DATA_DIR),
        "frontend_dist_exists": (FRONTEND_DIST / "index.html").exists(),
        "pypdfium2": _check_pypdfium(),
        "ocr": _check_ocr(),
        "docling_available": docling_available(),
        "ollama": _check_ollama(os.environ.get("OLLAMA_BASE_URL", DEFAULT_OLLAMA_URL)),
        "air_gap_default": os.environ.get("LOCALMATRIX_AIR_GAP", "true").lower() != "false",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="localmatrix",
        description="LocalMatrix — 100% local, air-gapped tabular document review.",
    )
    parser.add_argument("--host", default="127.0.0.1", help="Bind address (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8420, help="Port to serve on (default: 8420)")
    parser.add_argument("--no-browser", action="store_true", help="Do not auto-open browser")
    parser.add_argument("--check", action="store_true", help="Print environment self-check JSON and exit")
    args = parser.parse_args(argv)

    ensure_dirs()
    if args.check:
        print(json.dumps(build_check_report(), indent=2))
        return 0

    if not (1 <= args.port <= 65535):
        print(f"Error: --port must be between 1 and 65535 (got {args.port})", file=sys.stderr)
        return 2

    url = f"http://{args.host}:{args.port}"
    has_ui = (FRONTEND_DIST / "index.html").exists()
    print(f"=== LocalMatrix v0.5.0 | {url} | Air-Gap ON by default ===", flush=True)
    if args.host == "0.0.0.0":
        print("WARNING: Binding to 0.0.0.0 exposes an unauthenticated local API to your network.", file=sys.stderr, flush=True)
    if not has_ui:
        print(f"API-only mode (frontend/dist not bundled in wheel). Open {url}/docs for Swagger UI.", flush=True)
    if not args.no_browser:
        open_url = url if has_ui else f"{url}/docs"
        threading.Timer(1.2, lambda: webbrowser.open(open_url)).start()

    uvicorn.run("app.main:app", host=args.host, port=args.port, log_level="info")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
