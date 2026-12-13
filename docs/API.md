# Backend API (served at `http://localhost:8000/api`)

Schemas live in `backend/app/schemas.py`. Every response is plain JSON (no envelope). Errors use `{"detail": "..."}` with 4xx.

| Method | Path | Body | Returns |
|---|---|---|---|
| GET | `/health` | | `{accounting_api: bool, extractor: "gemini"\|"replay", model: str\|null, live_ai: bool}` |
| GET | `/stats` | | `{by_status: {status: count}, amount_by_status: {status: yen}, total: int, registered_amount: int, usage: {calls, input_tokens, output_tokens, est_cost_usd}}` |
| GET | `/invoices?status=` | | `InvoiceSummary[]` newest first |
| POST | `/invoices` | multipart `files` (pdf/jpg/png/webp, many) | `InvoiceSummary[]`; processing continues in background |
| POST | `/invoices/samples` | | ingests the bundled `invoices/` folder, `InvoiceSummary[]` |
| GET | `/invoices/{id}` | | `Invoice` |
| GET | `/invoices/{id}/pages/{n}` | | PNG of page `n` (1-based), works for PDFs and images |
| GET | `/invoices/{id}/file` | | original file |
| PUT | `/invoices/{id}/draft` | `Draft` | `Invoice` (re-verified; edits audited) |
| POST | `/invoices/{id}/annotations/{index}` | `{action: "apply"\|"dismiss"}` | `Invoice` |
| POST | `/invoices/{id}/reextract` | | `Invoice` |
| POST | `/invoices/{id}/hold` | `{reason: str}` | `Invoice` |
| POST | `/invoices/{id}/release` | | `Invoice` |
| POST | `/invoices/{id}/reject` | `{reason: str}` | `Invoice` |
| GET | `/invoices/{id}/payload` | | exact JSON that would be POSTed to the accounting API |
| POST | `/invoices/{id}/register` | | `Invoice` (status `registered` with `accounting_id`, or with `api_error`) |
| POST | `/invoices/register-ready` | | `{registered: Invoice[], failed: Invoice[]}` |
| DELETE | `/invoices/{id}` | | `204` |
| GET | `/invoices/{id}/activity` | | `ActivityEntry[]` |
| GET | `/activity?limit=` | | `ActivityEntry[]` |
| GET | `/partners` | | `{partners: Partner[], requests: PartnerRequest[]}` where `PartnerRequest = {supplier_name, registration_number, address, invoice_ids}` |
| POST | `/partners/refresh` | | re-fetches master, re-verifies blocked invoices, `{partners, requests}` |
| GET | `/ledger` | | `{invoices: AccountingRecord[], unmatched_local: string[]}` |
| GET | `/tax-codes` | | `[{tax_code, rate, label}]` |
| POST | `/reset` | | clears local data and the accounting API |
| GET | `/events` | | SSE stream; each event `data: {"type":"invoice","invoice": InvoiceSummary}` or `{"type":"reset"}` |

Status values: `queued, processing, ready, needs_review, blocked, duplicate, held, rejected, registered, error`.
`reason` on a summary is a short human sentence explaining a non-ready status.
Check levels: `pass, info, warn, fail`. Any `fail` disables Register; `warn` needs a human glance.
