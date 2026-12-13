from dataclasses import dataclass, field

from ..schemas import Check, CheckLevel, Draft, Line, Printed, RawExtraction
from .parsing import parse_amount, parse_date, parse_quantity, parse_rate

DEFAULT_UNIT = "unit"
DEFAULT_TAX_RATES = {"T10": 0.10, "T08": 0.08, "T00": 0.00}
RATE_TO_CODE = {0.10: "T10", 0.08: "T08", 0.0: "T00"}


@dataclass
class Normalized:
    draft: Draft
    printed: Printed
    issues: list[Check] = field(default_factory=list)


class _Collector:
    def __init__(self) -> None:
        self.issues: list[Check] = []

    def run(self, field_name: str, fn, *args):
        try:
            return fn(*args)
        except ValueError as exc:
            self.issues.append(Check(id=f"parse:{field_name}", label="Readable value", level=CheckLevel.fail,
                                     message=f"Could not interpret {field_name}: {exc}", fields=[field_name]))
            return None


def _code_for(rate: float | None) -> str | None:
    if rate is None:
        return None
    return next((code for r, code in RATE_TO_CODE.items() if abs(r - rate) < 1e-9), f"T{round(rate * 100):02d}")


def normalize_extraction(raw: RawExtraction) -> Normalized:
    c = _Collector()
    printed_tax: dict[str, int] = {}
    for bracket in raw.tax_brackets:
        code = _code_for(c.run("tax rate", parse_rate, bracket.rate))
        tax = c.run("tax amount", parse_amount, bracket.tax)
        if code and tax is not None:
            printed_tax[code] = printed_tax.get(code, 0) + tax
    sole_code = next(iter(printed_tax)) if len(printed_tax) == 1 else None

    lines: list[Line] = []
    for i, raw_line in enumerate(raw.lines):
        key = f"lines[{i}]"
        amount = c.run(f"{key}.amount", parse_amount, raw_line.amount)
        code = _code_for(c.run(f"{key}.tax_rate", parse_rate, raw_line.tax_rate)) or sole_code or "T10"
        lines.append(Line(
            description=(raw_line.description or "").strip() or f"Line {i + 1}",
            quantity=c.run(f"{key}.quantity", parse_quantity, raw_line.quantity),
            unit=(raw_line.unit or "").strip() or DEFAULT_UNIT,
            unit_price=c.run(f"{key}.unit_price", parse_amount, raw_line.unit_price),
            amount=amount if amount is not None else 0,
            tax_code=code,
        ))

    issue = c.run("issue_date", parse_date, raw.issue_date)
    due = c.run("due_date", parse_date, raw.due_date, issue.year if issue else None)
    subtotal = c.run("subtotal", parse_amount, raw.subtotal)
    total = c.run("total", parse_amount, raw.total)
    header_total = c.run("header_total", parse_amount, raw.header_total)

    draft = Draft(
        supplier_name=raw.supplier_name,
        customer_name=raw.customer_name,
        registration_number=raw.supplier_registration_number,
        invoice_number=(raw.invoice_number or "").strip() or None,
        issue_date=issue.isoformat() if issue else None,
        due_date=due.isoformat() if due else None,
        currency=(raw.currency or "USD").upper(),
        lines=lines,
        subtotal=subtotal,
        tax_amount=sum(printed_tax.values()) if printed_tax else 0,
        total_amount=total if total is not None else header_total,
    )
    printed = Printed(
        subtotal=subtotal,
        tax_by_code=printed_tax,
        total=total,
        header_total=header_total,
        issue_date=raw.issue_date,
        due_date=raw.due_date,
    )
    return Normalized(draft, printed, c.issues)
