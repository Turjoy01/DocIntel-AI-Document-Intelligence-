# DocIntel AI — Architecture & Database Schema

## 1. System Architecture

```mermaid
flowchart LR
  subgraph Client["React + TypeScript + Tailwind UI (:8000)"]
    UI["Dashboard · Documents · Review · Search · Cross-Verify · Activity · Settings"]
  end

  subgraph Backend["FastAPI Document Intelligence Backend"]
    API["REST + SSE Router"]
    ING["Document Loader (PyMuPDF + pandas/openpyxl/xlrd)"]
    EXT["Resilient Extractor Chain"]
    VER["Deterministic Validation & Cross-Verify Engine"]
    SRCH["Hybrid Keyword + Vector Semantic Search"]
    DB[("SQLite WAL Store (Metadata, Text, Sheets, Vectors, Audit Log)")]
  end

  subgraph Providers["Tiered AI / OCR Providers"]
    CLOUD["OpenAI (gpt-4o-mini) / Gemini (gemini-flash-lite-latest)"]
    LOCALVLM["Local vLLM / Ollama (OpenAI-compatible)"]
    LOCALOCR["Offline PDF Text / Local OCR / SHA-256 Cache"]
  end

  UI <-->|"REST + SSE"| API
  API --> ING --> EXT
  EXT --> CLOUD
  EXT -.->|"Fast failover"| LOCALVLM
  EXT -.->|"Zero-hang fallback"| LOCALOCR
  EXT --> VER --> DB
  API --> SRCH --> DB
```

## 2. Database Schema (SQLite WAL / PostgreSQL-ready)

```mermaid
erDiagram
  INVOICES {
    TEXT id PK
    TEXT filename
    TEXT file_path
    TEXT mime_type
    TEXT doc_kind "pdf | image | spreadsheet"
    INTEGER page_count
    INTEGER sheet_count
    TEXT sha256
    INTEGER has_text_layer
    TEXT extracted_text
    TEXT sheets_json
    TEXT embedding_json "384-dim L2-normalized vector"
    TEXT status
    TEXT reason
    TEXT extractor
    TEXT draft_json
    TEXT printed_json
    TEXT raw_json
    TEXT checks_json
    TEXT annotations_json
    TEXT hold_reason
    TEXT duplicate_of
    TEXT accounting_id "DOC-XXXX approval ID"
    TEXT usage_json
    TEXT created_at
    TEXT updated_at
  }

  ACTIVITY {
    INTEGER id PK
    TEXT invoice_id FK
    TEXT at
    TEXT actor "user | ai | system"
    TEXT action
    TEXT detail_json
  }

  INVOICES ||--o{ ACTIVITY : "audit trail"
```

## 3. Scalability, Performance & Security

- **Large PDFs (~1,000 pages):** Streaming page-by-page text extraction capped at `MAX_TEXT_LAYER_CHARS = 80,000`, visual LLM payload capped at `MAX_AI_VISUAL_PAGES = 10` (first N−2 + last 2 pages), and on-demand single-page rendering for the UI viewer.
- **High Volume (thousands of docs/day):** Async background ingestion with `asyncio.Semaphore` concurrency, SSE live status push, and SHA-256 response caching. Production scale-up path: PostgreSQL + `pgvector`, S3/GCS object storage, and Redis/Celery or BullMQ worker queues.
- **Security:** Environment secrets excluded via `.gitignore`, strict file/corruption validation before processing, and immutable audit logging for every extraction, manual edit, cross-check, and approval.
