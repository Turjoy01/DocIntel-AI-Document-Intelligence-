import re

from ..schemas import RawExtraction, RawLine, RawTaxBracket
from .documents import Document, render_page

_INV_NO = re.compile(r"(?:請求書番号|Invoice\s*(?:No\.?|#))\s*[:：]?\s*([A-Za-z0-9_-]+)", re.I)
_REG_NO = re.compile(r"(?:登録番号|T)\s*[:：]?\s*(T\d{13})")
_ISSUE = re.compile(r"(?:発行日|請求日|Issue\s*Date)\s*[:：]?\s*([^\n]+)", re.I)
_DUE = re.compile(r"(?:お支払期日|支払期限|Due\s*Date)\s*[:：]?\s*([^\n]+)", re.I)
_SUBTOTAL = re.compile(r"(?:小計|Subtotal)\s*[:：]?\s*([¥￥△▲\-−0-9,]+)", re.I)
_TOTAL = re.compile(r"(?:合計|御請求金額(?:（税込）)?|Total)\s*[:：]?\s*\n?\s*([¥￥△▲\-−0-9,]+)", re.I)
_TAX = re.compile(r"消費税\s*(\d+%)(?:（対象\s*([0-9,]+)）)?\s*\n?\s*([¥￥0-9,]+)")


def _ocr_image_bytes(png_bytes: bytes) -> str:
    try:
        from rapidocr_onnxruntime import RapidOCR

        engine = RapidOCR()
        result, _ = engine(png_bytes)
        if result:
            return "\n".join(row[1] for row in result if len(row) > 1)
    except Exception:
        pass
    try:
        import io
        import pytesseract
        from PIL import Image

        return pytesseract.image_to_string(Image.open(io.BytesIO(png_bytes)), lang="jpn+eng")
    except Exception:
        return ""


def extract_text_locally(document: Document) -> tuple[str, str]:
    if document.text_layer:
        return document.text_layer, "local:pdf-text"
    chunks = [_ocr_image_bytes(render_page(document.path, p)) for p in range(1, document.page_count + 1)]
    text = "\n".join(c for c in chunks if c.strip())
    return text, "local:ocr"


def parse_invoice_text(text: str) -> RawExtraction:
    lines_raw = [ln.strip() for ln in text.splitlines() if ln.strip()]
    inv_no = m.group(1) if (m := _INV_NO.search(text)) else None
    reg_no = m.group(1) if (m := _REG_NO.search(text)) else None
    issue = m.group(1).strip() if (m := _ISSUE.search(text)) else None
    due = m.group(1).strip() if (m := _DUE.search(text)) else None
    subtotal = m.group(1) if (m := _SUBTOTAL.search(text)) else None
    total = m.group(1) if (m := _TOTAL.search(text)) else None

    supplier = None
    for ln in lines_raw:
        if any(k in ln for k in ("株式会社", "有限会社", "合同会社", "製作所", "商店")) and "サンプル商事" not in ln and "御中" not in ln:
            supplier = ln
            break

    brackets = [RawTaxBracket(rate=m.group(1), base=m.group(2), tax=m.group(3)) for m in _TAX.finditer(text)]

    items: list[RawLine] = []
    amount_re = re.compile(r"^[¥￥△▲\-−]?[0-9]{1,3}(?:,[0-9]{3})+$")
    for i, ln in enumerate(lines_raw):
        if amount_re.match(ln) and i > 0:
            prev = lines_raw[i - 1]
            if not any(k in prev for k in ("小計", "消費税", "合計", "御請求金額")):
                items.append(RawLine(description=prev, amount=ln))

    return RawExtraction(
        is_invoice=True,
        supplier_name=supplier,
        supplier_registration_number=reg_no,
        invoice_number=inv_no,
        issue_date=issue,
        due_date=due,
        currency="JPY",
        lines=items,
        subtotal=subtotal,
        tax_brackets=brackets,
        total=total,
        header_total=total,
        low_confidence_fields=["lines", "subtotal", "total"],
    )
