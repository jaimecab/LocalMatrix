# Contributing to LocalMatrix

Thanks for your interest in contributing to **LocalMatrix**! Contributions of extraction templates, parser improvements, UI polish, documentation, and bug fixes are very welcome.

## Development Setup

### Prerequisites
- Python 3.11+
- Node.js 20+
- [Ollama](https://ollama.com) running locally (recommended: `ollama pull gemma3:4b`)

### Backend
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
pytest tests/test_pipeline.py -v
uvicorn app.main:app --host 127.0.0.1 --port 8420 --reload
```

### Frontend
```bash
cd frontend
npm install
npm run dev
```

Vite dev server runs at `http://localhost:5173` and proxies `/api` requests to `http://127.0.0.1:8420`.

## Adding a Built-In Extraction Template
1. Open `backend/app/templates.py`.
2. Add an entry to `TEMPLATES` with `id`, `name`, `description`, `columns` (`name`, `data_type`, `prompt`), and optional `validation_rules`.
3. Add or update unit tests in `backend/tests/test_pipeline.py`.
4. Submit a Pull Request describing the domain use case.

## Security & Privacy Rules
- **Air-Gap Integrity:** Never introduce outbound network calls or CDN assets (fonts, scripts, PDF workers) into default execution paths.
- **No `eval()`:** Any new validation rule operator must be added to the safe AST evaluator in `backend/app/validator.py`.

## Pull Requests
- Keep PRs focused and small.
- Run `pytest` and `npm run build` before opening a PR.
- Include screenshots for UI changes.
