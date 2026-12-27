# LocalMatrix Launch Kit

Ready-to-paste launch assets designed to maximize GitHub stars, technical credibility, and eligibility for **Anthropic's Claude for Open Source** and **OpenAI's Codex for Open Source** programs.

---

## 1. 30-Second Viral Demo Recording Script (Record BEFORE Posting!)

Turn off Wi-Fi (or toggle Airplane Mode) on screen so viewers see it's truly offline.

1. **0:00–0:04**: Show the dark-slate `LocalMatrix` UI with the green **Air-Gapped · 100% Local** pill visible.
2. **0:04–0:08**: Click **Load Demo → 5 Vendor Invoices (Math Audit)**.
3. **0:08–0:18**: Click **Run Extraction** (speed up 1.5x–2x in edit if desired). Show cells streaming in live and `INV-2026-004_MeridianDesign.pdf` flipping **red** with `MATH MISMATCH: expected 2,120.00, billed 2,165.00 (diff +45.00)`.
4. **0:18–0:25**: Click the red `Total` cell → PDF jumps straight to `EUR 2,165.00` highlighted in glowing amber. Then click `Subtotal` and `IRPF` to show instant bbox jumping.
5. **0:25–0:30**: Click **Export .xlsx** and briefly flash the clean 2-sheet Excel output (`Matrix` + `Audit_Citations`).

`assets/demo.gif` (539 KB, 9-frame animated walkthrough), `assets/hero-demo.png`, and `assets/contracts-demo.png` are already captured from live local `gemma3:4b` runs on an RTX 5060 and embedded in `README.md`. Attach `assets/demo.gif` directly to your X/Reddit/LinkedIn posts! Optional extended video flow:

---

## 2. Hacker News (`Show HN`)

**Title:**
> Show HN: LocalMatrix – Open-source, air-gapped alternative to Hebbia Matrix

**Body:**
> Hey HN,
>
> I got frustrated seeing how every "tabular document review" tool (Hebbia Matrix, Legora, Harvey) charges $200–$2,000/month and requires uploading NDAs, contracts, and bank/invoice PDFs to the cloud—while local OSS tools are mostly just chat boxes over PDFs.
>
> So I built **LocalMatrix** (Apache-2.0): an Excel-like extraction matrix that runs 100% locally with Ollama (or llama.cpp / vLLM / optional BYOK) and links every extracted cell to exact amber bounding boxes inside an offline PDF.js viewer.
>
> Highlights:
> - **Hard air-gap guard**: Blocks non-localhost URLs at the backend (`HTTP 403`) when enabled; PDF.js worker is bundled locally (zero CDN calls).
> - **Exact provenance**: Extracts normalized `[0..1]` block coordinates via PyMuPDF (with optional Docling OCR fallback), then refines quotes tightly using substring/phrase search.
> - **Deterministic math audits**: Safe AST evaluator (no `eval()`) checks cross-column rules like `subtotal + vat - withholding == total` and flags billing discrepancies in red.
> - **Built-in 1-click demos**: 5 commercial contracts + 5 vendor invoices (with an intentional €45 overcharge in `INV-2026-004`).
> - **Styled `.xlsx` export**: Outputs both a formatted `Matrix` tab and an `Audit_Citations` tab.
>
> Tested on an RTX 5060 (8 GB VRAM) using `gemma3:4b`. Repo: https://github.com/jaimecab/LocalMatrix
>
> Would love feedback on FTS5 retrieval tuning for 100+ page contracts and Docling OCR layouts!

---

## 3. Reddit (`r/LocalLLaMA` & `r/selfhosted`)

**Title:**
> I built an open-source, 100% air-gapped alternative to Hebbia Matrix (PDF → Excel Grid with glowing bounding-box citations + deterministic math audits, runs on 8GB VRAM)

**Post:**
> Most local PDF tools just give you a chat window. When you're reviewing 40 contracts or 100 invoices, you don't want to chat—you want a **spreadsheet matrix** where clicking any cell highlights the exact quote on the PDF page.
>
> I open-sourced **LocalMatrix** (Apache-2.0) to run this entirely offline using Ollama (`gemma3:4b` on my 8GB RTX 5060):
> - Hard-enforced Air-Gap mode (blocks non-localhost calls, zero-CDN PDF.js worker)
> - Real-time SSE matrix extraction with strict JSON schema
> - Click any cell → jumps to the exact page & amber highlight box
> - Deterministic AST math checker catches invoice overcharges automatically (`INV-2026-004` demo has an intentional €45 error)
> - Exports styled `.xlsx` with `Matrix` + `Audit_Citations` sheets
> - Docker + Windows `start.ps1` + macOS/Linux `start.sh` included
>
> GitHub: https://github.com/jaimecab/LocalMatrix

---

## 4. X / Twitter Launch Thread

**Tweet 1 (attach 30s demo video):**
> Enterprise "tabular review" tools like Hebbia Matrix & Legora charge $200–$2,000/mo and force you to upload confidential PDFs to the cloud.
>
> So I built **LocalMatrix** — an open-source (Apache-2.0), 100% air-gapped alternative running on an 8GB GPU with Wi-Fi OFF.
>
> Click any cell → exact amber PDF highlight. Auto-catches math errors. Exports styled Excel. 🧵

**Tweet 2:**
> Tech stack (zero cloud, $0 server):
> • PyMuPDF (+ optional Docling OCR) for `[0..1]` bbox extraction
> • SQLite + FTS5 hybrid retriever (fits 8GB VRAM)
> • Ollama strict JSON schema (`temp=0`)
> • Safe AST math validator (`subtotal + vat - withholding == total`)
> • React + TanStack Table + zero-CDN bundled PDF.js

**Tweet 3:**
> Ships with 2 built-in demo packs (5 commercial contracts + 5 invoices with a sneaky €45 overcharge), Docker Compose, and 1-command launchers.
>
> Try it free & star on GitHub:
> https://github.com/jaimecab/LocalMatrix

---

## 5. Path to Anthropic & OpenAI Open-Source Credits

- **Anthropic — Claude for Open Source** (6 months Claude Max + Claude Code):
  Apply once you have active commits over the past 3 months + strong adoption (stars, external PRs, or ecosystem impact):
  `https://claude.com/contact-sales/claude-for-oss`
- **OpenAI — Codex for Open Source** (6 months ChatGPT Pro + Codex + API credits):
  Apply once the public repo has active issues/PRs/releases and visible real-world usage.
- **How to convert launch traffic into sustained stars & contributors:**
  1. Open 5 beginner-friendly `good first issue` tickets right after launch (e.g., new templates for Real Estate Leases, Scientific Papers, Spanish Modelo 303 Export, custom dark/light theme, CSV column importer).
  2. Respond to every Hacker News / Reddit comment within the first 4 hours.
  3. Ship a `v0.2` release within 2 weeks incorporating top community feedback (shows active maintenance!).
