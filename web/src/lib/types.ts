export type Status =
  | "queued"
  | "processing"
  | "ready"
  | "needs_review"
  | "blocked"
  | "duplicate"
  | "held"
  | "rejected"
  | "registered"
  | "error";

export type CheckLevel = "pass" | "info" | "warn" | "fail";

export type AnnotationField =
  | "due_date"
  | "issue_date"
  | "total_amount"
  | "bank_account"
  | "invoice_number"
  | "other";

export interface RawLine {
  description: string;
  quantity: string | null;
  unit: string | null;
  unit_price: string | null;
  tax_rate: string | null;
  amount: string;
}

export interface RawTaxBracket {
  rate: string;
  base: string | null;
  tax: string;
}

export interface Annotation {
  text: string;
  kind: "handwriting" | "stamp" | "note";
  affects_field: AnnotationField | null;
  interpretation: string | null;
  suggested_value: string | null;
}

export interface AnnotationState extends Annotation {
  resolution: "applied" | "dismissed" | null;
}

export interface RawExtraction {
  is_invoice: boolean;
  supplier_name: string | null;
  customer_name: string | null;
  supplier_registration_number: string | null;
  supplier_address: string | null;
  invoice_number: string | null;
  issue_date: string | null;
  due_date: string | null;
  currency: string | null;
  lines: RawLine[];
  subtotal: string | null;
  tax_brackets: RawTaxBracket[];
  total: string | null;
  header_total: string | null;
  annotations: Annotation[];
  low_confidence_fields: string[];
}

export interface Line {
  description: string;
  quantity: number | null;
  unit: string;
  unit_price: number | null;
  amount: number;
  tax_code: string;
}

export interface Draft {
  partner_code: string | null;
  supplier_name: string | null;
  customer_name: string | null;
  registration_number: string | null;
  invoice_number: string | null;
  issue_date: string | null;
  due_date: string | null;
  currency: string;
  lines: Line[];
  subtotal: number | null;
  tax_amount: number | null;
  total_amount: number | null;
}

export interface Printed {
  subtotal: number | null;
  tax_by_code: Record<string, number>;
  total: number | null;
  header_total: number | null;
  issue_date: string | null;
  due_date: string | null;
}

export interface Check {
  id: string;
  label: string;
  level: CheckLevel;
  message: string;
  fields: string[];
}

export interface SheetData {
  name: string;
  columns: string[];
  row_count: number;
  rows: Record<string, string | number | null>[];
}

export interface InvoiceSummary {
  id: string;
  filename: string;
  mime_type: string;
  doc_kind: "pdf" | "image" | "spreadsheet";
  page_count: number;
  sheet_count: number;
  status: Status;
  reason: string | null;
  supplier_name: string | null;
  customer_name: string | null;
  partner_code: string | null;
  invoice_number: string | null;
  issue_date: string | null;
  total_amount: number | null;
  checks_passed: number;
  checks_total: number;
  extractor: string | null;
  accounting_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface Invoice extends InvoiceSummary {
  sha256: string;
  draft: Draft | null;
  printed: Printed | null;
  raw: RawExtraction | null;
  checks: Check[];
  annotations: AnnotationState[];
  has_text_layer: boolean;
  extracted_text: string | null;
  sheets: SheetData[];
  hold_reason: string | null;
  api_error: Record<string, unknown> | null;
  duplicate_of: string | null;
  usage: Record<string, unknown> | null;
}

export interface SearchHit {
  invoice: InvoiceSummary;
  score: number;
  match_type: "keyword" | "semantic" | "hybrid";
  snippet: string | null;
}

export interface CrossVerifyFieldDiff {
  field: string;
  source_value: string | number | null;
  target_value: string | number | null;
  status: "match" | "mismatch" | "missing";
  delta: number | null;
}

export interface CrossVerifyRowResult {
  key: string;
  status: "matched" | "mismatch" | "only_in_source" | "only_in_target";
  source_amount: number | null;
  target_amount: number | null;
  delta: number | null;
  detail: string;
}

export interface CrossVerifyReport {
  mode: "pdf_to_pdf" | "pdf_to_spreadsheet" | "spreadsheet_to_spreadsheet";
  source_id: string;
  source_filename: string;
  target_id: string;
  target_filename: string;
  overall_status: "matched" | "discrepancy";
  summary: string;
  field_diffs: CrossVerifyFieldDiff[];
  row_results: CrossVerifyRowResult[];
}

export interface ActivityEntry {
  id: number;
  invoice_id: string | null;
  at: string;
  actor: string;
  action: string;
  detail: Record<string, unknown> | null;
}

export interface Partner {
  partner_code: string;
  name: string;
  aliases: string[];
  registration_no: string;
}

export interface PartnerRequest {
  supplier_name: string | null;
  registration_number: string | null;
  address: string | null;
  invoice_ids: string[];
}

export interface PartnersResponse {
  partners: Partner[];
  requests: PartnerRequest[];
}

export interface AccountingRecord {
  accounting_id: string;
  partner_code: string;
  invoice_number: string;
  issue_date: string;
  due_date: string;
  subtotal: number;
  tax_amount: number;
  total_amount: number;
  line_count: number;
}

export interface LedgerResponse {
  invoices: AccountingRecord[];
  unmatched_local: string[];
}

export interface TaxCode {
  tax_code: string;
  rate: number;
  label: string;
}

export interface Health {
  accounting_api: boolean;
  extractor: "gemini" | "replay";
  model: string | null;
  live_ai: boolean;
}

export interface Usage {
  calls: number;
  input_tokens: number;
  output_tokens: number;
  est_cost_usd: number;
}

export interface Stats {
  by_status: Partial<Record<Status, number>>;
  amount_by_status: Partial<Record<Status, number>>;
  total: number;
  registered_amount: number;
  usage: Usage;
}

export interface RegisterReadyResult {
  registered: Invoice[];
  failed: Invoice[];
}

export type LiveEvent = { type: "invoice"; invoice: InvoiceSummary } | { type: "reset" };
