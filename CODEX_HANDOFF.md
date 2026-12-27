# Codex Handoff — `LocalMatrix` (`v0.3.0`)

Repository: `https://github.com/jaimecab/LocalMatrix`  
Local path: `C:\workspace\LocalMatrix`  
License: **Apache-2.0**

## Verified Current State
- **Backend (`backend/app/`):** FastAPI `0.3.0`, Air-Gap guard (`HTTP 403` on non-localhost), PyMuPDF + optional Docling OCR, pure-stdlib `.docx`/`.txt`/`.md` parsing, SQLite WAL + FTS5 retrieval, Ollama strict JSON schema (`temp=0.0`), safe AST math validator CRUD, `/compare`, `/template-pack`, `.xlsx` (`Matrix` + `Audit_Citations`) & `.csv` export.
- **Frontend (`frontend/src/`):** React 19 + TanStack Table + zero-CDN bundled PDF.js worker, non-PDF block viewer, `RulesModal`, `CompareModal`, `TemplatePackModal`, filters, search, sticky `SUM` footer, single-cell `Retry`.
- **Desktop (`src-tauri/`):** Tauri v2 wrapper compiled cleanly to `src-tauri/target/release/localmatrix-desktop.exe` (8.62 MB, `rustc 1.94.0` with `cargo-platform@0.3.2`).
- **Tests:** `backend\.venv\Scripts\pytest.exe backend\tests\test_pipeline.py -v` → **9/9 PASSED**.
- **Frontend Build:** `cd frontend && npm run build` → **0 errors**.
- **Live RTX 5060 Benchmarks (`backend/scripts/benchmark_models.py`):**
  - `gemma3:4b`: **75 cells, 121.46s (1.62s/cell), 65/65 (100.0%) accuracy, 75/75 (100%) bbox, 5/5 math audit PASS**
  - `qwen2.5-coder:7b`: **75 cells, 110.06s (1.47s/cell), 61/65 (93.8%) accuracy, 73/75 (97%) bbox, 5/5 math audit PASS**

## Next Tasks for Codex (Requires Extra Auth / External Access)
1. **Enable GitHub Actions CI:**
   ```bash
   gh auth refresh -s workflow
   mkdir -p .github/workflows
   cp docs/ci.yml.example .github/workflows/ci.yml
   git add .github/workflows/ci.yml && git commit -m "ci: enable GitHub Actions workflow" && git push
   ```
2. **Build & Attach Signed `.msi` / `.dmg` Installers (Closes Issue #4):**
   Extend `docs/ci.yml.example` with a `tauri-apps/tauri-action` matrix on `windows-latest` and `macos-latest`, bundling sidecar/PyInstaller backend if targeting zero-Python end users.
3. **Publish Docker Image to GHCR:**
   ```bash
   docker build -t ghcr.io/jaimecab/localmatrix:0.3.0 -t ghcr.io/jaimecab/localmatrix:latest .
   docker push ghcr.io/jaimecab/localmatrix:0.3.0
   docker push ghcr.io/jaimecab/localmatrix:latest
   ```
4. **Launch Sequence:** Use `LAUNCH_KIT.md` + `assets/demo.gif` + `assets/compare-demo.png` on Show HN, `r/LocalLLaMA`, `r/selfhosted`, X, and LinkedIn.
5. **Apply for OSS Credits once traction grows:**
   - Anthropic *Claude for Open Source*: `https://claude.com/contact-sales/claude-for-oss`
   - OpenAI *Codex for Open Source*: OpenAI developer portal application form.
