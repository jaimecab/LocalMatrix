# LocalMatrix

> **The open-source, 100% air-gapped alternative to Hebbia Matrix & Legora Tabular Review.**
> Turn folders of messy PDFs into a verifiable Excel-like matrix with **exact yellow bounding-box citations** and **deterministic math audits** — running entirely on your own machine with Wi-Fi OFF.

![License](https://img.shields.io/badge/license-Apache--2.0-blue)
![Air-Gapped](https://img.shields.io/badge/privacy-100%25%20Air--Gapped-10b981)
![Ollama](https://img.shields.io/badge/LLM-Ollama%20%7C%20llama.cpp%20%7C%20BYOK-f59e0b)
![Zero Cloud](https://img.shields.io/badge/cloud%20cost-%240-slate)

![LocalMatrix — Air-Gapped Tabular Document Review with Exact PDF Bounding-Box Citations](assets/hero-demo.png)

> **Observed local benchmark (RTX 5060 8 GB VRAM, `gemma3:4b`, Wi-Fi off):** 5 vendor invoices × 8 columns = **40 cells extracted in ~52s (1.30s/cell)**, **100% bounding-box citation coverage (40/40)**, **0 errors**, **0 cloud calls** — automatically catching the deliberate **+45.00 € billing mismatch** in `INV-2026-004_MeridianDesign.pdf`.

---

## Why LocalMatrix?

Chatting with one PDF at a time doesn't scale when you have **50 contracts, 120 vendor invoices, or 80 RFPs** to audit. Enterprise "tabular review" tools (Hebbia Matrix, Legora, Harvey) charge **$200–$2,000/month** and require uploading confidential client documents to third-party clouds.

**LocalMatrix gives you the spreadsheet-to-PDF workflow locally, free, and air-gapped:**

1. **Drop a folder of PDFs** (contracts, invoices, quotes, resumes).
2. **Define typed columns** (or load a 1-click template: *Contract Review*, *Invoice Audit*, *Quote Comparison*, *Candidate Screening*).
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
    PDF["Local PDFs\n(Contracts, Invoices, RFPs)"] --> PARSER["Fast Parser\nPyMuPDF + Optional Docling OCR\n(Normalized 0..1 BBoxes)"]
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

## Quickstart (2 Minutes)

### Prerequisites
- [Ollama](https://ollama.com) running locally with a small structured model (4 GB VRAM or CPU works fine):
  ```bash
  ollama pull gemma3:4b
  ```
- Python 3.11+ and Node.js 20+ (only needed on first run to build `frontend/dist`).

### Windows (PowerShell)
```powershell
git clone https://github.com/jaimecab/LocalMatrix.git
cd LocalMatrix
.\start.ps1
```

### macOS / Linux
```bash
git clone https://github.com/jaimecab/LocalMatrix.git
cd LocalMatrix
chmod +x start.sh && ./start.sh
```

### Docker (connects to host Ollama)
```bash
docker compose up --build
```

Open **http://127.0.0.1:8420** and click **Load Demo → 5 Vendor Invoices (Math Audit)** → **Run Extraction**.

Watch `INV-2026-004_MeridianDesign.pdf` light up in **red** for an intentional €45.00 billing discrepancy (`2,000.00 + 420.00 - 300.00 = 2,120.00`, billed `2,165.00`).

---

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
- [ ] Tauri v2 one-click signed desktop installers (`.exe` / `.dmg`)
- [ ] Custom visual formula builder for cross-column validation rules
- [ ] Multi-document batch diff & side-by-side clause redlining
- [ ] Embedded `llama-server` auto-managed binary for zero-Ollama onboarding

---

## Contributing & License

Pull requests, templates (legal, finance, procurement, HR, academic), and bug reports are welcome!

Licensed under the [Apache License 2.0](LICENSE).

---

*Built with care for privacy-first document intelligence. If LocalMatrix saved you hours of manual PDF review or SaaS fees, consider giving it a ⭐ on GitHub.*
