from typing import Any

from ..schemas import CrossVerifyFieldDiff, CrossVerifyReport, CrossVerifyRowResult, Invoice
from .parsing import normalize, parse_amount


def _to_int(val: Any) -> int | None:
    if val is None:
        return None
    if isinstance(val, int) and not isinstance(val, bool):
        return val
    try:
        return parse_amount(str(val))
    except ValueError:
        try:
            return int(round(float(str(val).replace(",", ""))))
        except ValueError:
            return None


def _compare_field(name: str, a: str | int | None, b: str | int | None) -> CrossVerifyFieldDiff:
    if a is None and b is None:
        return CrossVerifyFieldDiff(field=name, source_value=a, target_value=b, status="match")
    if a is None or b is None:
        return CrossVerifyFieldDiff(field=name, source_value=a, target_value=b, status="missing")
    if isinstance(a, int) and isinstance(b, int):
        delta = a - b
        return CrossVerifyFieldDiff(
            field=name, source_value=a, target_value=b, status="match" if delta == 0 else "mismatch", delta=delta
        )
    same = normalize(str(a)).lower() == normalize(str(b)).lower()
    return CrossVerifyFieldDiff(field=name, source_value=a, target_value=b, status="match" if same else "mismatch")


def _pdf_to_pdf(source: Invoice, target: Invoice) -> CrossVerifyReport:
    sd, td = source.draft, target.draft
    fields = ("invoice_number", "supplier_name", "customer_name", "issue_date", "due_date", "subtotal", "tax_amount", "total_amount")
    diffs = [_compare_field(f, getattr(sd, f, None) if sd else None, getattr(td, f, None) if td else None) for f in fields]

    src_lines = {normalize(l.description): l.amount for l in (sd.lines if sd else [])}
    tgt_lines = {normalize(l.description): l.amount for l in (td.lines if td else [])}
    rows: list[CrossVerifyRowResult] = []
    for key in dict.fromkeys([*src_lines.keys(), *tgt_lines.keys()]):
        sa, ta = src_lines.get(key), tgt_lines.get(key)
        if sa is not None and ta is not None:
            delta = sa - ta
            rows.append(CrossVerifyRowResult(
                key=key,
                status="matched" if delta == 0 else "mismatch",
                source_amount=sa,
                target_amount=ta,
                delta=delta,
                detail="Exact line amount match" if delta == 0 else f"Line amount differs by {delta:+,} JPY",
            ))
        elif sa is not None:
            rows.append(CrossVerifyRowResult(key=key, status="only_in_source", source_amount=sa, detail="Missing in target document"))
        else:
            rows.append(CrossVerifyRowResult(key=key, status="only_in_target", target_amount=ta, detail="Extra line in target document"))

    discrepancies = sum(1 for d in diffs if d.status != "match") + sum(1 for r in rows if r.status != "matched")
    overall = "matched" if discrepancies == 0 else "discrepancy"
    summary = "All header fields and line items match." if overall == "matched" else f"Found {discrepancies} discrepancy(ies) between {source.filename} and {target.filename}."
    return CrossVerifyReport(
        mode="pdf_to_pdf",
        source_id=source.id,
        source_filename=source.filename,
        target_id=target.id,
        target_filename=target.filename,
        overall_status=overall,
        summary=summary,
        field_diffs=diffs,
        row_results=rows,
    )


def _find_sheet_col(columns: list[str], candidates: tuple[str, ...]) -> str | None:
    lower = {c.lower().replace(" ", "_"): c for c in columns}
    for cand in candidates:
        if cand in lower:
            return lower[cand]
    for col in columns:
        if any(cand in col.lower() for cand in candidates):
            return col
    return None


def _pdf_to_spreadsheet(doc: Invoice, sheet_doc: Invoice) -> CrossVerifyReport:
    sd = doc.draft
    sheet = sheet_doc.sheets[0] if sheet_doc.sheets else {"columns": [], "rows": []}
    cols: list[str] = sheet.get("columns", [])
    srows: list[dict[str, Any]] = sheet.get("rows", [])

    inv_col = _find_sheet_col(cols, ("invoice_number", "invoice_no", "inv_no", "請求書番号"))
    total_col = _find_sheet_col(cols, ("total", "total_amount", "amount", "合計", "金額"))
    sub_col = _find_sheet_col(cols, ("subtotal", "小計"))
    tax_col = _find_sheet_col(cols, ("tax", "tax_amount", "消費税"))
    sup_col = _find_sheet_col(cols, ("supplier", "supplier_name", "vendor", "取引先"))
    desc_col = _find_sheet_col(cols, ("description", "item", "品名", "品名・摘要"))

    field_diffs: list[CrossVerifyFieldDiff] = []
    row_results: list[CrossVerifyRowResult] = []

    if inv_col and sd and sd.invoice_number:
        target_inv_no = normalize(sd.invoice_number).lower()
        matched_row = next((r for r in srows if r.get(inv_col) and normalize(str(r[inv_col])).lower() == target_inv_no), None)
        if matched_row:
            if sup_col:
                field_diffs.append(_compare_field("supplier_name", sd.supplier_name, matched_row.get(sup_col)))
            if sub_col:
                field_diffs.append(_compare_field("subtotal", sd.subtotal, _to_int(matched_row.get(sub_col))))
            if tax_col:
                field_diffs.append(_compare_field("tax_amount", sd.tax_amount, _to_int(matched_row.get(tax_col))))
            if total_col:
                field_diffs.append(_compare_field("total_amount", sd.total_amount, _to_int(matched_row.get(total_col))))
            sheet_total = _to_int(matched_row.get(total_col)) if total_col else None
            delta = (sd.total_amount - sheet_total) if (sd.total_amount is not None and sheet_total is not None) else None
            row_results.append(CrossVerifyRowResult(
                key=sd.invoice_number,
                status="matched" if delta == 0 else "mismatch",
                source_amount=sd.total_amount,
                target_amount=sheet_total,
                delta=delta,
                detail="Invoice found in spreadsheet and totals match" if delta == 0 else f"Total differs from spreadsheet by {delta:+,} JPY",
            ))
        else:
            row_results.append(CrossVerifyRowResult(
                key=sd.invoice_number,
                status="only_in_source",
                source_amount=sd.total_amount,
                detail=f"Invoice {sd.invoice_number} not found in spreadsheet column '{inv_col}'",
            ))
    else:
        src_lines = {normalize(l.description): l.amount for l in (sd.lines if sd else [])}
        tgt_lines = {
            normalize(str(r.get(desc_col) or f"Row {i + 1}")): _to_int(r.get(total_col))
            for i, r in enumerate(srows)
            if total_col and r.get(total_col) is not None
        }
        for key in dict.fromkeys([*src_lines.keys(), *tgt_lines.keys()]):
            sa, ta = src_lines.get(key), tgt_lines.get(key)
            if sa is not None and ta is not None:
                delta = sa - ta
                row_results.append(CrossVerifyRowResult(
                    key=key,
                    status="matched" if delta == 0 else "mismatch",
                    source_amount=sa,
                    target_amount=ta,
                    delta=delta,
                    detail="Matched spreadsheet row" if delta == 0 else f"Differs by {delta:+,} JPY",
                ))
            elif sa is not None:
                row_results.append(CrossVerifyRowResult(key=key, status="only_in_source", source_amount=sa, detail="Missing in spreadsheet"))
            else:
                row_results.append(CrossVerifyRowResult(key=key, status="only_in_target", target_amount=ta, detail="Extra row in spreadsheet"))

    discrepancies = sum(1 for d in field_diffs if d.status != "match") + sum(1 for r in row_results if r.status != "matched")
    overall = "matched" if discrepancies == 0 else "discrepancy"
    summary = (
        f"{doc.filename} reconciles cleanly against {sheet_doc.filename}."
        if overall == "matched"
        else f"Found {discrepancies} discrepancy(ies) reconciling {doc.filename} against {sheet_doc.filename}."
    )
    return CrossVerifyReport(
        mode="pdf_to_spreadsheet",
        source_id=doc.id,
        source_filename=doc.filename,
        target_id=sheet_doc.id,
        target_filename=sheet_doc.filename,
        overall_status=overall,
        summary=summary,
        field_diffs=field_diffs,
        row_results=row_results,
    )


def cross_verify(source: Invoice, target: Invoice) -> CrossVerifyReport:
    if source.doc_kind == "spreadsheet" and target.doc_kind != "spreadsheet":
        return _pdf_to_spreadsheet(target, source)
    if target.doc_kind == "spreadsheet" and source.doc_kind != "spreadsheet":
        return _pdf_to_spreadsheet(source, target)
    report = _pdf_to_pdf(source, target)
    if source.doc_kind == "spreadsheet" and target.doc_kind == "spreadsheet":
        report.mode = "spreadsheet_to_spreadsheet"
    return report
