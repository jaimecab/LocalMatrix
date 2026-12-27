# LocalMatrix

> **The open-source, 100% air-gapped alternative to Hebbia Matrix & Legora Tabular Review.**
> Turn folders of messy PDFs into a verifiable Excel-like matrix with **exact yellow bounding-box citations** and **deterministic math audits** — running entirely on your own machine with Wi-Fi OFF.

![License](https://img.shields.io/badge/license-Apache--2.0-blue)
![Release](https://img.shields.io/badge/release-v0.5.0-amber)
![Air-Gapped](https://img.shields.io/badge/privacy-100%25%20Air--Gapped-10b981)
![Ollama](https://img.shields.io/badge/LLM-Ollama%20%7C%20llama.cpp%20%7C%20BYOK-f59e0b)
![Zero Cloud](https://img.shields.io/badge/cloud%20cost-%240-slate)

![LocalMatrix Live Demo — Click any cell to jump straight to exact amber PDF bounding-box citations](assets/demo.gif)

> **Observed local benchmark (RTX 5060 8 GB VRAM, `gemma3:4b`, Wi-Fi off):**
> - **Invoices Pack (5 PDFs × 8 cols = 40 cells):** **44.4s (1.11s/cell)** · **40/40 exact bbox citations (100%)** · **0 errors** · catches deliberate **+45.00 € billing mismatch** in `INV-2026-004_MeridianDesign.pdf`
> - **Contracts Pack (5 multi-page PDFs × 7 cols = 35 cells):** **49.2s (1.41s/cell)** · **35/35 exact bbox citations (100%)** · **0 errors** · jumps straight to Page 2 auto-renewal traps & termination penalties

## Hostile 10-Document Stress Benchmark (`v0.5.0`, RTX 5060 8 GB VRAM)

Real-world documents aren't clean digital PDFs. `v0.5.0` adds an **Apache-2.0 per-page OCR fallback (`rapidocr` `PP-OCRv6` on `onnxruntime` + `±4°` deskew)**, **signed-withholding IRPF double-negation guard**, **final-page totals retrieval boost**, and **general cross-label semantic guards**. Tested via:

```bash
python backend/scripts/benchmark_hostile.py --model qwen2.5-coder:7b
```

Corpus (`10` PDFs, `40` extracted fields): **4 rotated/noisy image-only scans** (`±2.1°..±3.8°`, `0` embedded text chars), **3 Spanish/EU multi-VAT invoices** (`4% + 10% + 21% + IRPF`, 1 intentional `+40 €` error, 1 missing combined VAT total), and **3 two-page split-table invoices** (incl. 1 scanned 2-page split table with Page 1 distractor subtotals).

| Model | Field Accuracy | Math Audit | False Alerts | Avg Sec/Doc | Real Failure Modes Observed |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **`qwen2.5-coder:7b`** *(best on hostile corpus)* | **40/40 (100.0%)** | **10/10** | **0** | **7.20s** | None on this 10-doc set *(see honest limitations below)* |
| `gemma3:4b` *(default 4B, post-guards)* | **36/40 (90.0%)** | **7/10** | **3** | **7.47s** | Confused `Subtotal página 1` on `H08–H10` *(making `H09` mismatch trigger by `+1,050` instead of the real `+50`)* & `Total Factura` on `H05` *(improved from `34/40`, `6/10` pre-guards)* |

> **Honest limitations (read before production use):**
> - **Scanned PDF realism:** `H01–H04` and `H10` were cleanly typeset layouts rasterized, rotated `±2.1°..±3.8°`, contrast-washed, JPEG-compressed, and Gaussian-noised. **Not yet benchmarked** on crumpled phone photos, handwritten totals, thermal receipts, or dense skewed stamps/watermarks.
> - **4B vs 7B model split:** `gemma3:4b` excelled on the clean international hold-out corpus (`25/26`, `96.2%`), while `qwen2.5-coder:7b` decisively won the hostile multi-page / multi-VAT corpus (`40/40`, `10/10` vs `36/40`, `7/10`). Always keep human verification on flagged/low-confidence cells.
> - **Optional OCR extra:** `rapidocr` (`PP-OCRv6`, Apache-2.0) is bundled in `pip install ".[ocr]"`. Without it, image-only PDFs return empty text unless Docling is installed.

## Verified Unseen Hold-Out Benchmark (RTX 5060 8 GB VRAM, Wi-Fi OFF)

Starting in **`v0.4.0`**, LocalMatrix uses **pure Apache-2.0 / BSD-3-Clause `pypdfium2`** (AGPL-3.0 `PyMuPDF` fully removed!), de-leaked generic templates (zero demo party names/phrases), and strict word-boundary/numeric scoring on an **unseen 4-document international hold-out corpus** (UK GBP invoice, US USD invoice with deliberate +\$100 math error, Tokyo MSA, Zurich warehouse lease):

```bash
python backend/scripts/benchmark_unseen.py --models gemma3:4b qwen2.5-coder:7b
```

| Model | Cells (4 Unseen Docs) | Total Time | Sec/Cell | Strict Hold-Out Accuracy | BBox Coverage | Math Audit |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **`gemma3:4b`** *(recommended)* | 30 | 42.77s | 1.43s | **25/26 (96.2%)** | **30/30 (100%)** | **2/2 PASS** |
| `qwen2.5-coder:7b` | 30 | 42.46s | 1.42s | **20/26 (76.9%)** | 27/30 (90%) | **2/2 PASS** |

*(Only miss for `gemma3:4b`: picked Tenant `Alpine Distribution GmbH` instead of Landlord `Helvetia` on the Zurich lease — real, uninflated hold-out accuracy.)*

*(To also run the built-in 10-document demo pack check: `python backend/scripts/benchmark_models.py --models gemma3:4b qwen2.5-coder:7b`.)*

### Side-by-Side Document Comparison (`DIFF` + `LOW`/`HIGH` Badges)
![Side-by-Side Contract Comparison — Diff Detection & Source Jump](assets/compare-demo.png)

### Multi-Page Contract Audit (Page 2 Clause Highlighting)
![Multi-Page Contract Audit — Auto-Renewal Trap Highlighted on Page 2](assets/contracts-demo.png)

### Invoice Audit + Deterministic Math Checker + Live `SUM` Footer
![Invoice Audit — Math Mismatch Flagged with Exact Amber Bounding Boxes](assets/hero-demo.png)

---

## Why LocalMatrix?

Chatting with one PDF at a time doesn't scale when you have **50 contracts, 120 vendor invoices, or 80 RFPs** to audit. Enterprise "tabular review" tools (Hebbia Matrix, Legora, Harvey) charge **$200–$2,000/month** and require uploading confidential client documents to third-party clouds.

**LocalMatrix gives you the spreadsheet-to-PDF workflow locally, free, and air-gapped:**

1. **Drop a folder of documents** (`.pdf`, `.docx`, `.txt`, or `.md` — contracts, invoices, quotes, resumes, real estate leases, research papers).
2. **Define typed columns** (or load 1 of 6 built-in templates: *Contract Review*, *Invoice Audit*, *Real Estate Lease & Mortgage Audit*, *Scientific Paper Review*, *Quote Comparison*, *Candidate Screening*).
3. **Run Extraction locally** via Ollama (or `llama.cpp` / vLLM / optional BYOK). Watch cells stream in live via SSE.
4. **Click any cell** → the embedded offline PDF viewer jumps straight to the exact page and **highlights the verbatim source quote in glowing amber bounding boxes**.
5. **Catch silent math errors deterministically** — safe AST rules (e.g. `subtotal + vat - withholding == total`) flag overcharges in bright red before you pay a bill.
6. **Export styled `.xlsx`** with two sheets: `Matrix` (conditional formatting) and `Audit_Citations` (verbatim quote + page number + verification status).

---

## Comparison

| Capability | **LocalMatrix (OSS)** | Hebbia / Legora | AnythingLLM / Chat UIs | ChatGPT / Claude Web |
| :--- | :---: | :---: | :---: | :---: |
| **100% Air-Gapped / Offline** | ✅ Hard-enforced guard | ❌ Cloud SaaS | ✅ | ❌ Cloud |
| **High-Density Matrix Grid** | ✅ | ✅ | ❌ Chat-only | ❌ Chat-only |
| **Click Cell → Exact PDF BBox Highlight** | ✅ | ✅ | ⚠️ Text snippet only | ❌ |
| **Deterministic Math Audit (`Subtotal+VAT-IRPF==Total`)** | ✅ Safe AST engine | ⚠️ Limited | ❌ | ❌ Hallucinates math |
| **Zero-CDN Bundled PDF.js Worker** | ✅ | N/A | N/A | N/A |
| **Cost** | **Free (Apache-2.0)** | $200–$2,000+/mo | Free | $20–$200/mo |

---

## Architecture

```mermaid
flowchart LR
    PDF["Local PDFs\n(Contracts, Invoices, RFPs)"] --> PARSER["Fast Parser\npypdfium2 (Apache-2.0/BSD-3)\n+ Optional Docling OCR"]
    PARSER --> DB[("SQLite + FTS5\nBlocks & Provenance")]
    DB --> RET["Hybrid Retriever\n(FTS5 + Lexical Windowing\nfor 8 GB VRAM GPUs)"]
    RET --> GUARD{"Air-Gap Guard\n(Blocks non-localhost)"}
    GUARD --> LLM["Ollama / llama.cpp\nStrict JSON Schema\n(temp = 0.0)"]
    LLM --> LOC["Exact Quote BBox\nRefiner"]
    LOC --> VAL["Deterministic AST\nMath Validator"]
    VAL --> UI["React + TanStack Table\n+ Offline PDF.js Overlay"]
    VAL --> XLSX["Styled .xlsx\nMatrix + Audit_Citations"]
```

---

## Quickstart (60 Seconds — Choose 1 Path)

### Prerequisites
- [Ollama](https://ollama.com) running locally (4 GB VRAM or CPU works; use `qwen2.5-coder:7b` on 8 GB VRAM for multi-page/multi-VAT accuracy):
  ```bash
  ollama pull qwen2.5-coder:7b
  # or lighter default:
  ollama pull gemma3:4b
  ```

### Option A — Full Web App (Fastest 1-Command Launcher)
**Windows (PowerShell):**
```powershell
git clone https://github.com/jaimecab/LocalMatrix.git
cd LocalMatrix
.\start.ps1
```
*(Automatically skips the Microsoft Store `WindowsApps` stub, creates `backend/.venv`, builds `frontend/dist`, generates demo PDFs, and opens `http://127.0.0.1:8420`.)*

**macOS / Linux:**
```bash
git clone https://github.com/jaimecab/LocalMatrix.git
cd LocalMatrix
chmod +x start.sh && ./start.sh
```

**Docker Compose** *(syntax verified via `docker compose config`; requires running Docker daemon):*
```bash
docker compose up --build
```

### Option B — Installable CLI / API (`pip`, verified in clean venv)
```bash
pip install ".[ocr]"   # includes Apache-2.0 RapidOCR fallback
localmatrix --check    # prints JSON self-check (Python, OCR, Ollama, Air-Gap)
localmatrix            # starts local server on http://127.0.0.1:8420
```
*(Note: the Python wheel serves the FastAPI backend & CLI; `start.ps1` / `start.sh` / `docker compose up` build and serve the React SPA frontend.)*

Open **http://127.0.0.1:8420** and click **Load Demo → 5 Vendor Invoices (Math Audit)** → **Run Extraction**.

Watch `INV-2026-004_MeridianDesign.pdf` light up in **red** for an intentional €45.00 billing discrepancy (`2,000.00 + 420.00 - 300.00 = 2,120.00`, billed `2,165.00`).

---

## Shareable Template Packs (`.localmatrix.json`)

Export your project's columns and safe AST validation rules (ZERO private document contents) as a single JSON file via **Templates → Download `.localmatrix.json`**. Ready-to-use community packs live in `templates_community/`:
- `es_autonomos_trimestre.localmatrix.json` — Spanish quarterly expense/invoice audit (`Base Imponible + IVA - IRPF == Total`).
- `nda_red_flags.localmatrix.json` — NDA trap detector (Mutual vs One-Way, Residuals, Non-Solicit, Survival Term).

## Windows Desktop Launcher (Tauri v2)

A lightweight Tauri v2 Windows launcher (`localmatrix-launcher-win64.exe`, 8.64 MB) is attached to the [v0.5.0 Release](https://github.com/jaimecab/LocalMatrix/releases/tag/v0.5.0). **Note:** It is a *launcher* (not a self-contained Python bundle) — place it inside the cloned `LocalMatrix` directory after running `.\start.ps1`. If launched without a local backend, it immediately displays a setup screen with exact commands. To build from source:
```bash
cd src-tauri
cargo build --release
```

## Optional Deep OCR (`Docling`)

For scanned PDFs or complex multi-column tables, install the optional IBM Research [Docling](https://github.com/DS4SD/docling) extra:

```bash
pip install -r backend/requirements-docling.txt
```

LocalMatrix automatically detects Docling and exposes it in **Engine & Air-Gap Security Settings**.

---

## Air-Gap Security Design

- **Backend guard (`backend/app/config.py`)**: While `Air-Gap Mode` is enabled (default `true`), every outbound HTTP request validates against `{localhost, 127.0.0.1, ::1, host.docker.internal}` and raises `PermissionError` (`HTTP 403`) on any external URL.
- **Zero-CDN frontend**: The `pdf.worker.min.mjs` worker is bundled locally by Vite inside `frontend/dist/assets/`. Disconnect your Wi-Fi — everything still renders and extracts.
- **Local storage**: All uploaded PDFs, FTS5 indexes, citations, and audit flags live inside `./data/` (SQLite WAL).

---

## Roadmap

- [x] Air-gapped FastAPI + SQLite FTS5 backend with strict URL guard
- [x] TanStack Table high-density matrix + offline PDF.js bounding-box highlight viewer
- [x] Real-time SSE cell streaming + safe AST arithmetic validation engine
- [x] Built-in demo packs (5 Commercial Contracts + 5 Vendor Invoices with intentional discrepancy)
- [x] Styled `.xlsx` (`Matrix` + `Audit_Citations`) and `.csv` export
- [x] Visual Audit Formula Rule Builder UI (`POST`/`PATCH`/`DELETE` with safe AST validation)
- [x] 6 built-in extraction templates (`contracts`, `invoices`, `quotes`, `resumes`, `real_estate`, `papers`)
- [x] Live row filtering (`All` / `Mismatches` / `Low Conf` / `Unverified`), search, sticky `SUM` footer, and single-cell retry
- [x] Multi-format ingestion (`.pdf`, `.docx`, `.txt`, `.md`) + side-by-side **Compare** diff modal
- [x] Shareable `.localmatrix.json` template packs + reproducible 2-model RTX 5060 benchmark harness
- [x] Native Tauri v2 desktop wrapper (`src-tauri/`, Windows release binary compiled)
- [ ] Signed `.msi` / macOS `.dmg` desktop installers via GitHub Actions CI (`docs/ci.yml.example`)
- [ ] Embedded `llama-server` auto-managed binary for zero-Ollama onboarding

---

## Contributing & License

Pull requests, templates (legal, finance, procurement, HR, academic), and bug reports are welcome!

Licensed under the [Apache License 2.0](LICENSE).

---

*Built with care for privacy-first document intelligence. If LocalMatrix saved you hours of manual PDF review or SaaS fees, consider giving it a ⭐ on GitHub.*
