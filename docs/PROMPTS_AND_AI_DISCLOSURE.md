# AI Prompts & AI-Assisted Development Disclosure

## 1. Extraction System Prompt

Defined in [backend/app/extraction/prompt.py](file:///c:/Users/Khabab/Downloads/take-home%20(1)/backend/app/extraction/prompt.py), enforced with Pydantic `RawExtraction` JSON Schema and `temperature = 0`:

```text
You extract structured financial data from business documents (invoices, receipts, statements, scanned PDFs, and images) for an enterprise Document Intelligence System.

Rules:
- Copy every printed value verbatim. Do not calculate, correct, or invent missing values. Use null when a field is not present.
- supplier_name: the issuing vendor/company. customer_name: the billed-to recipient/client.
- invoice_number, issue_date, due_date, currency (3-letter ISO code like USD, EUR, GBP, JPY).
- lines: one entry per line item across all pages, in order. Include discounts with their printed sign. Exclude subtotal/tax/total summary rows.
- tax_brackets: one entry per printed tax line (rate, taxable base if shown, tax amount).
- total: the final grand total. header_total: any summary total box at the top of the document.
- annotations: handwritten notes, stamps, or manual edits. Identify affects_field, interpretation, and suggested_value when a handwritten mark modifies a field.
- low_confidence_fields: names of any blurry, occluded, or ambiguous fields.
- is_invoice: false if the document is clearly not a financial invoice/receipt/statement.
```

## 2. AI-Assisted Development Disclosure

- **AI tools used:** AI coding assistant inside the IDE was used to accelerate boilerplate scaffolding, React/Tailwind UI components, and test case authoring.
- **Verification & ownership:** All architectural decisions, prompt constraints (zero LLM arithmetic), deterministic validation checks, cross-verification logic, hybrid vector search, and failure handling were reviewed, tested empirically via `pytest`, `scripts/eval.py`, and production frontend builds.
