from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field


class RawLine(BaseModel):
    description: str
    quantity: str | None = None
    unit: str | None = None
    unit_price: str | None = None
    tax_rate: str | None = None
    amount: str


class RawTaxBracket(BaseModel):
    rate: str
    base: str | None = None
    tax: str


class Annotation(BaseModel):
    text: str
    kind: Literal["handwriting", "stamp", "note"]
    affects_field: Literal["due_date", "issue_date", "total_amount", "bank_account", "invoice_number", "other"] | None = None
    interpretation: str | None = None
    suggested_value: str | None = None


class RawExtraction(BaseModel):
    """Values exactly as printed. Parsing and arithmetic happen in code, never in the model."""

    is_invoice: bool = True
    supplier_name: str | None = None
    customer_name: str | None = None
    supplier_registration_number: str | None = None
    supplier_address: str | None = None
    invoice_number: str | None = None
    issue_date: str | None = None
    due_date: str | None = None
    currency: str | None = "USD"
    lines: list[RawLine] = Field(default_factory=list)
    subtotal: str | None = None
    tax_brackets: list[RawTaxBracket] = Field(default_factory=list)
    total: str | None = None
    header_total: str | None = None
    annotations: list[Annotation] = Field(default_factory=list)
    low_confidence_fields: list[str] = Field(default_factory=list)


class Line(BaseModel):
    description: str
    quantity: int | None = None
    unit: str
    unit_price: int | None = None
    amount: int
    tax_code: str = "T10"


class Draft(BaseModel):
    partner_code: str | None = None
    supplier_name: str | None = None
    customer_name: str | None = None
    registration_number: str | None = None
    invoice_number: str | None = None
    issue_date: str | None = None
    due_date: str | None = None
    currency: str = "USD"
    lines: list[Line] = Field(default_factory=list)
    subtotal: int | None = None
    tax_amount: int | None = None
    total_amount: int | None = None


class Printed(BaseModel):
    subtotal: int | None = None
    tax_by_code: dict[str, int] = Field(default_factory=dict)
    total: int | None = None
    header_total: int | None = None
    issue_date: str | None = None
    due_date: str | None = None


class CheckLevel(str, Enum):
    passed = "pass"
    info = "info"
    warn = "warn"
    fail = "fail"


class Check(BaseModel):
    id: str
    label: str
    level: CheckLevel
    message: str
    fields: list[str] = Field(default_factory=list)


class Status(str, Enum):
    queued = "queued"
    processing = "processing"
    ready = "ready"
    needs_review = "needs_review"
    blocked = "blocked"
    duplicate = "duplicate"
    held = "held"
    rejected = "rejected"
    registered = "registered"
    error = "error"


class AnnotationState(Annotation):
    resolution: Literal["applied", "dismissed"] | None = None


class InvoiceSummary(BaseModel):
    id: str
    filename: str
    mime_type: str
    doc_kind: Literal["pdf", "image", "spreadsheet"] = "pdf"
    page_count: int
    sheet_count: int = 0
    status: Status
    reason: str | None = None
    supplier_name: str | None = None
    customer_name: str | None = None
    partner_code: str | None = None
    invoice_number: str | None = None
    issue_date: str | None = None
    total_amount: int | None = None
    checks_passed: int = 0
    checks_total: int = 0
    extractor: str | None = None
    accounting_id: str | None = None
    created_at: datetime
    updated_at: datetime


class Invoice(InvoiceSummary):
    sha256: str
    draft: Draft | None = None
    printed: Printed | None = None
    raw: RawExtraction | None = None
    checks: list[Check] = Field(default_factory=list)
    annotations: list[AnnotationState] = Field(default_factory=list)
    has_text_layer: bool = False
    extracted_text: str | None = None
    sheets: list[dict] = Field(default_factory=list)
    hold_reason: str | None = None
    api_error: dict | None = None
    duplicate_of: str | None = None
    usage: dict | None = None


class SearchHit(BaseModel):
    invoice: InvoiceSummary
    score: float
    match_type: Literal["keyword", "semantic", "hybrid"]
    snippet: str | None = None


class CrossVerifyFieldDiff(BaseModel):
    field: str
    source_value: str | int | None = None
    target_value: str | int | None = None
    status: Literal["match", "mismatch", "missing"]
    delta: int | None = None


class CrossVerifyRowResult(BaseModel):
    key: str
    status: Literal["matched", "mismatch", "only_in_source", "only_in_target"]
    source_amount: int | None = None
    target_amount: int | None = None
    delta: int | None = None
    detail: str


class CrossVerifyReport(BaseModel):
    mode: Literal["pdf_to_pdf", "pdf_to_spreadsheet", "spreadsheet_to_spreadsheet"]
    source_id: str
    source_filename: str
    target_id: str
    target_filename: str
    overall_status: Literal["matched", "discrepancy"]
    summary: str
    field_diffs: list[CrossVerifyFieldDiff] = Field(default_factory=list)
    row_results: list[CrossVerifyRowResult] = Field(default_factory=list)


class ActivityEntry(BaseModel):
    id: int
    invoice_id: str | None
    at: datetime
    actor: str
    action: str
    detail: dict | None = None
