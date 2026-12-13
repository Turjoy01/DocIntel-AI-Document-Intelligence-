import math
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date

from ..schemas import AnnotationState, Check, CheckLevel, Draft, Printed
from .parsing import normalize

PASS, INFO, WARN, FAIL = CheckLevel.passed, CheckLevel.info, CheckLevel.warn, CheckLevel.fail


@dataclass
class DuplicateHit:
    invoice_id: str
    filename: str
    reason: str


@dataclass
class Context:
    tax_rates: dict[str, float] = field(default_factory=lambda: {"T10": 0.10, "T08": 0.08, "T00": 0.00})
    is_invoice: bool = True
    duplicate: DuplicateHit | None = None
    possible_duplicate: DuplicateHit | None = None
    annotations: list[AnnotationState] = field(default_factory=list)
    low_confidence_fields: list[str] = field(default_factory=list)
    text_layer: str | None = None
    today: date = field(default_factory=date.today)


def fmt_amt(value: int | None, currency: str = "USD") -> str:
    if value is None:
        return "—"
    return f"{currency} {value:,}"


def tax_by_code(draft: Draft, rates: dict[str, float]) -> dict[str, int]:
    bases: dict[str, int] = defaultdict(int)
    for line in draft.lines:
        bases[line.tax_code] += line.amount
    return {code: math.floor(base * rates.get(code, 0.10)) for code, base in bases.items()}


def _check(id_: str, label: str, level: CheckLevel, message: str, *fields: str) -> Check:
    return Check(id=id_, label=label, level=level, message=message, fields=list(fields))


def _document(d: Draft, ctx: Context) -> Check:
    if not ctx.is_invoice:
        return _check("document", "Document type", FAIL, "This file does not appear to be a financial invoice or receipt.")
    return _check("document", "Document type", PASS, "Recognised as a financial business document.")


def _required(d: Draft, ctx: Context) -> Check:
    missing = [name for name in ("supplier_name", "invoice_number", "issue_date", "subtotal", "total_amount")
               if getattr(d, name) in (None, "")]
    if not d.lines:
        missing.append("lines")
    if missing:
        return _check("required", "Required fields", FAIL, f"Missing required field(s): {', '.join(missing)}.", *missing)
    return _check("required", "Required fields", PASS, "Supplier, invoice number, date, line items, and totals are present.")


def _line_math(d: Draft, ctx: Context) -> Check:
    bad = [
        f"line {i + 1}: {l.quantity} × {l.unit_price:,} = {l.quantity * l.unit_price:,}, printed {l.amount:,}"
        for i, l in enumerate(d.lines)
        if l.quantity is not None and l.unit_price is not None and l.quantity * l.unit_price != l.amount
    ]
    if bad:
        return _check("line_math", "Quantity × unit price", FAIL, "; ".join(bad), "lines")
    return _check("line_math", "Quantity × unit price", PASS, "All priced line items multiply accurately.")


def _subtotal(d: Draft, ctx: Context) -> Check:
    expected = sum(l.amount for l in d.lines)
    if d.subtotal != expected:
        return _check(
            "subtotal",
            "Lines sum to subtotal",
            FAIL,
            f"Lines sum to {fmt_amt(expected, d.currency)} but subtotal is {fmt_amt(d.subtotal, d.currency)}.",
            "subtotal",
            "lines",
        )
    return _check("subtotal", "Lines sum to subtotal", PASS, f"{len(d.lines)} line(s) sum to {fmt_amt(expected, d.currency)}.")


def _tax(d: Draft, ctx: Context) -> Check:
    by_code = tax_by_code(d, ctx.tax_rates)
    expected = sum(by_code.values())
    if d.tax_amount is None or d.tax_amount == 0:
        return _check("tax", "Tax calculation", INFO, "No tax line present or tax-exempt document.")
    if d.tax_amount != expected:
        return _check(
            "tax",
            "Tax calculation",
            WARN,
            f"Computed tax is {fmt_amt(expected, d.currency)} vs extracted {fmt_amt(d.tax_amount, d.currency)}.",
            "tax_amount",
        )
    return _check("tax", "Tax calculation", PASS, f"Tax matches per-rate calculation ({fmt_amt(expected, d.currency)}).")


def _total(d: Draft, ctx: Context, printed: Printed) -> Check:
    if d.subtotal is None:
        return _check("total", "Total amount", FAIL, "Cannot verify total without subtotal.", "total_amount")
    expected = d.subtotal + (d.tax_amount or 0)
    if d.total_amount == expected:
        return _check("total", "Total amount", PASS, f"Subtotal + tax = {fmt_amt(expected, d.currency)}.")
    delta = (d.total_amount or 0) - expected
    return _check(
        "total",
        "Total amount",
        FAIL,
        f"Subtotal + tax = {fmt_amt(expected, d.currency)} but document total is {fmt_amt(d.total_amount, d.currency)} (Δ {delta:+,}).",
        "total_amount",
    )


def _dates(d: Draft, ctx: Context) -> Check:
    if not d.issue_date:
        return _check("dates", "Dates", FAIL, "Issue date is required.", "issue_date")
    issue = date.fromisoformat(d.issue_date)
    if d.due_date:
        due = date.fromisoformat(d.due_date)
        if due < issue:
            return _check("dates", "Dates", FAIL, f"Due date {due} precedes issue date {issue}.", "due_date")
        return _check("dates", "Dates", PASS, f"Issued {issue}, due {due} ({(due - issue).days} days).")
    return _check("dates", "Dates", PASS, f"Issued {issue}.")


def _duplicate(d: Draft, ctx: Context) -> Check:
    if ctx.duplicate:
        return _check("duplicate", "Duplicate detection", FAIL, f"{ctx.duplicate.reason} ({ctx.duplicate.filename}).", "invoice_number")
    if ctx.possible_duplicate:
        return _check("duplicate", "Duplicate detection", WARN, f"Possible duplicate: {ctx.possible_duplicate.reason} ({ctx.possible_duplicate.filename}).", "invoice_number")
    return _check("duplicate", "Duplicate detection", PASS, "No duplicate file or invoice number found.")


def _annotations(d: Draft, ctx: Context) -> Check:
    relevant = [a for a in ctx.annotations if a.affects_field]
    open_ = [a for a in relevant if not a.resolution]
    if open_:
        notes = "; ".join(f"“{a.text}”" for a in open_)
        return _check("annotations", "Handwritten notes", WARN, f"Handwriting may alter fields: {notes}. Confirm before approving.")
    if ctx.annotations:
        return _check("annotations", "Handwritten notes", INFO, f"Stamps/notes detected: {', '.join(a.text for a in ctx.annotations)}.")
    return _check("annotations", "Handwritten notes", PASS, "No field-altering handwriting detected.")


def _confidence(d: Draft, ctx: Context) -> Check:
    if ctx.low_confidence_fields:
        return _check("confidence", "AI confidence", WARN, f"Uncertain fields flagged for review: {', '.join(ctx.low_confidence_fields)}.", *ctx.low_confidence_fields)
    return _check("confidence", "AI confidence", PASS, "All extracted fields reported high confidence.")


def _text_layer(d: Draft, ctx: Context, printed: Printed) -> Check | None:
    if not ctx.text_layer:
        return None
    text = normalize(ctx.text_layer).replace(",", "")
    values = {abs(v) for v in (printed.subtotal, printed.total) if v is not None}
    missing = sorted(v for v in values if str(v) not in text)
    if missing:
        return _check("text_layer", "PDF text cross-check", WARN, f"Values not verbatim in text layer: {', '.join(str(v) for v in missing)}.")
    return _check("text_layer", "PDF text cross-check", PASS, "Extracted totals verified against embedded document text.")


def run_checks(draft: Draft, printed: Printed, ctx: Context) -> list[Check]:
    checks = [
        _document(draft, ctx),
        _required(draft, ctx),
        _duplicate(draft, ctx),
        _line_math(draft, ctx),
        _subtotal(draft, ctx),
        _tax(draft, ctx),
        _total(draft, ctx, printed),
        _dates(draft, ctx),
        _annotations(draft, ctx),
        _confidence(draft, ctx),
        _text_layer(draft, ctx, printed),
    ]
    return [c for c in checks if c is not None]
