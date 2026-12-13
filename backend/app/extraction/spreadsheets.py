import math
from pathlib import Path
from typing import Any

import pandas as pd

from ..schemas import RawExtraction, RawLine, RawTaxBracket

COLUMN_ALIASES: dict[str, tuple[str, ...]] = {
    "invoice_number": ("invoice_number", "invoice_no", "invoice#", "inv_no", "請求書番号", "伝票番号"),
    "supplier_name": ("supplier", "supplier_name", "vendor", "vendor_name", "取引先", "仕入先", "発行元"),
    "customer_name": ("customer", "customer_name", "client", "bill_to", "顧客", "請求先"),
    "registration_no": ("registration_no", "tax_id", "登録番号"),
    "issue_date": ("issue_date", "invoice_date", "date", "発行日", "請求日"),
    "due_date": ("due_date", "payment_due", "お支払期日", "支払期日"),
    "description": ("description", "item", "product", "品名", "品名・摘要", "摘要"),
    "quantity": ("quantity", "qty", "数量"),
    "unit": ("unit", "単位"),
    "unit_price": ("unit_price", "price", "rate", "単価"),
    "tax_rate": ("tax_rate", "税率"),
    "tax": ("tax", "tax_amount", "vat", "消費税"),
    "subtotal": ("subtotal", "net", "小計"),
    "amount": ("amount", "line_amount", "line_total", "金額"),
    "total": ("total", "total_amount", "grand_total", "合計", "御請求金額"),
    "currency": ("currency", "通貨"),
}

MAX_STORED_ROWS = 500


def _clean_cell(val: Any) -> Any:
    if val is None:
        return None
    if isinstance(val, float) and math.isnan(val):
        return None
    if hasattr(val, "isoformat"):
        return val.isoformat()[:10]
    text = str(val).strip()
    return text if text and text.lower() != "nan" else None


def _match_column(columns: list[str], field: str) -> str | None:
    aliases = COLUMN_ALIASES[field]
    lower_map = {c.lower().replace(" ", "_"): c for c in columns}
    for alias in aliases:
        if alias in lower_map:
            return lower_map[alias]
    for col in columns:
        cl = col.lower()
        if any(alias in cl for alias in aliases):
            return col
    return None


def load_spreadsheet(path: Path) -> tuple[list[dict[str, Any]], str]:
    suffix = path.suffix.lower()
    sheets: list[dict[str, Any]] = []
    text_parts: list[str] = []

    if suffix == ".csv":
        df = None
        for enc in ("utf-8-sig", "utf-8", "cp932", "latin-1"):
            try:
                df = pd.read_csv(path, encoding=enc)
                break
            except UnicodeDecodeError:
                continue
        if df is None:
            raise ValueError("Could not decode CSV file")
        frames = {"Sheet1": df}
    else:
        engine = "xlrd" if suffix == ".xls" else "openpyxl"
        frames = pd.read_excel(path, sheet_name=None, engine=engine)

    for sheet_name, df in frames.items():
        if df.empty and len(df.columns) == 0:
            continue
        cols = [str(c).strip() for c in df.columns]
        df.columns = cols
        rows = [
            {col: _clean_cell(row[col]) for col in cols}
            for _, row in df.head(MAX_STORED_ROWS).iterrows()
        ]
        rows = [r for r in rows if any(v is not None for v in r.values())]
        sheets.append({
            "name": str(sheet_name),
            "columns": cols,
            "row_count": len(df),
            "rows": rows,
        })
        text_parts.append(f"=== Sheet: {sheet_name} ({len(df)} rows) ===")
        text_parts.append(" | ".join(cols))
        for r in rows[:200]:
            text_parts.append(" | ".join(str(r.get(c) or "") for c in cols))

    if not sheets:
        raise ValueError("Spreadsheet contains no readable sheets or rows")
    return sheets, "\n".join(text_parts)


def spreadsheet_to_extraction(sheets: list[dict[str, Any]], filename: str) -> RawExtraction:
    primary = sheets[0]
    cols = primary["columns"]
    rows = primary["rows"]
    col_map = {field: _match_column(cols, field) for field in COLUMN_ALIASES}

    def first_val(field: str) -> str | None:
        c = col_map.get(field)
        if not c:
            return None
        for r in rows:
            if r.get(c) is not None:
                return str(r[c])
        return None

    lines: list[RawLine] = []
    amount_col = col_map["amount"] or col_map["total"] or col_map["subtotal"]
    desc_col = col_map["description"] or col_map["invoice_number"] or (cols[0] if cols else None)

    subtotal_sum = 0
    tax_sum = 0
    has_tax_col = bool(col_map["tax"])

    for i, r in enumerate(rows):
        amt_raw = r.get(amount_col) if amount_col else None
        if amt_raw is None:
            continue
        desc = str(r.get(desc_col) or f"Row {i + 1}")
        if col_map["invoice_number"] and desc_col != col_map["invoice_number"] and r.get(col_map["invoice_number"]):
            desc = f"{r[col_map['invoice_number']]} — {desc}"
        lines.append(
            RawLine(
                description=desc,
                quantity=str(r[col_map["quantity"]]) if col_map["quantity"] and r.get(col_map["quantity"]) is not None else None,
                unit=str(r[col_map["unit"]]) if col_map["unit"] and r.get(col_map["unit"]) is not None else "unit",
                unit_price=str(r[col_map["unit_price"]]) if col_map["unit_price"] and r.get(col_map["unit_price"]) is not None else None,
                tax_rate=str(r[col_map["tax_rate"]]) if col_map["tax_rate"] and r.get(col_map["tax_rate"]) is not None else None,
                amount=str(amt_raw),
            )
        )
        try:
            subtotal_sum += int(round(float(str(amt_raw).replace(",", "").replace("¥", ""))))
        except ValueError:
            pass
        if has_tax_col and r.get(col_map["tax"]) is not None:
            try:
                tax_sum += int(round(float(str(r[col_map["tax"]]).replace(",", "").replace("¥", ""))))
            except ValueError:
                pass

    tax_brackets = [RawTaxBracket(rate="10%", base=str(subtotal_sum), tax=str(tax_sum))] if has_tax_col else []
    total_val = str(subtotal_sum + tax_sum) if lines else first_val("total")

    return RawExtraction(
        is_invoice=True,
        supplier_name=first_val("supplier_name") or filename,
        customer_name=first_val("customer_name"),
        supplier_registration_number=first_val("registration_no"),
        invoice_number=first_val("invoice_number") or Path(filename).stem,
        issue_date=first_val("issue_date"),
        due_date=first_val("due_date") or first_val("issue_date"),
        currency=(first_val("currency") or "USD").upper(),
        lines=lines,
        subtotal=str(subtotal_sum) if lines else first_val("subtotal"),
        tax_brackets=tax_brackets,
        total=total_val,
        header_total=total_val,
    )
