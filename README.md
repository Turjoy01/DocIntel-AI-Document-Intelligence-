# DocIntel AI — AI-Powered Document Intelligence System

Automated multi-format business document processing, structured AI extraction, deterministic financial validation, PDF↔PDF & PDF↔Excel cross-verification, and hybrid keyword + semantic search.

## Quick Start

```bash
python start.py
```

`start.py` builds the React frontend (`web/dist`) if missing, starts the FastAPI server on `http://localhost:8000`, and opens the web interface.

### Optional: Configure AI Providers (`.env`)

Copy `.env.example` to `.env` and set any combination of providers:

```env
OPENAI_API_KEY=
OPENAI_MODEL=gpt-4o-mini

GEMINI_API_KEY=
GEMINI_MODEL=gemini-flash-lite-latest

# Optional local vLLM / Ollama OpenAI-compatible VLM server
LOCAL_LLM_URL=
LOCAL_LLM_MODEL=qwen2.5vl:7b
```

Extraction runs through a **fast tiered failover chain** with strict 15-second timeouts:
`SHA-256 Cache → OpenAI → Gemini → Local vLLM/Ollama → Offline PDF/OCR/Fixture Fallback`.

## Features

- **Multi-Format Ingestion:** Digital PDFs (including large ~1,000-page PDFs via streaming text extraction and visual page capping), scanned PDFs, JPG/PNG/WEBP/TIFF images, multi-sheet Excel (`.xlsx`, `.xls`), and CSV files, with graceful handling of corrupted files.
- **Structured AI Extraction:** Extracts invoice number, dates, supplier name, customer name, currency, line items, subtotal, tax, total, and handwritten annotations without inventing missing values.
- **Deterministic Financial Validation:** Verifies line-item math (`qty × unit_price`), subtotal sums, tax calculation, grand total consistency, date ordering, and multi-layer duplicate detection (file hash, invoice number, 7-day fuzzy window).
- **Cross-Document Verification (`/cross-verify`):** Side-by-side **PDF ↔ PDF** and **PDF ↔ Excel/CSV** reconciliation highlighting exact matches, amount/tax deltas, and missing rows.
- **Hybrid Keyword & Semantic Search (`/search`):** Combines keyword/range filtering with 384-dim L2-normalized vector cosine similarity across extracted fields, PDF text layers, and spreadsheet rows.
- **Interactive Light-Theme Review UI:** Multi-file drag-and-drop upload, live SSE processing progress, split-pane PDF/Image & multi-sheet Spreadsheet viewer, inline field/line-item editor, approval workflow, and immutable audit log.

## Documentation & Evaluation

- [Architecture & Database Schema](docs/ARCHITECTURE.md)
- [Evaluation Report](docs/EVALUATION_REPORT.md)
- [AI Prompts & Disclosure](docs/PROMPTS_AND_AI_DISCLOSURE.md)
- [API Reference](docs/API.md)

## Running Tests & Evaluation

```bash
# Automated test suite
pytest -v

# Labeled dataset evaluation (accuracy, latency, success/failure rate)
python scripts/eval.py
```
