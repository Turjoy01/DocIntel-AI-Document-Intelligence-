from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import pymupdf

from .spreadsheets import load_spreadsheet

NATIVE_IMAGE_TYPES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}
CONVERTIBLE_TYPES = {".tif", ".tiff", ".bmp", ".gif"}
SPREADSHEET_TYPES = {
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".xls": "application/vnd.ms-excel",
    ".csv": "text/csv",
}
SUPPORTED_SUFFIXES = {".pdf", *NATIVE_IMAGE_TYPES, *CONVERTIBLE_TYPES, *SPREADSHEET_TYPES}
MIN_TEXT_LAYER_CHARS = 30
MAX_AI_VISUAL_PAGES = 10
MAX_TEXT_LAYER_CHARS = 80_000


class UnsupportedDocument(ValueError):
    pass


@dataclass(frozen=True)
class Document:
    path: Path
    mime_type: str
    page_count: int
    text_layer: str | None
    doc_kind: Literal["pdf", "image", "spreadsheet"] = "pdf"
    sheet_count: int = 0
    sheets: list[dict[str, Any]] = field(default_factory=list)

    def ai_parts(self) -> list[tuple[bytes, str]]:
        if self.doc_kind == "spreadsheet":
            return []
        if self.mime_type == "application/pdf" and self.page_count > MAX_AI_VISUAL_PAGES:
            # For large PDFs (e.g. 1,000 pages), send first N-2 and last 2 pages visually; full text layer is sent separately.
            page_nums = [*range(1, MAX_AI_VISUAL_PAGES - 1), self.page_count - 1, self.page_count]
            return [(render_page(self.path, n, dpi=110), "image/png") for n in dict.fromkeys(page_nums)]
        if self.mime_type in {"application/pdf", *NATIVE_IMAGE_TYPES.values()}:
            return [(self.path.read_bytes(), self.mime_type)]
        return [(render_page(self.path, n), "image/png") for n in range(1, min(self.page_count, MAX_AI_VISUAL_PAGES) + 1)]


def load_document(path: Path) -> Document:
    suffix = path.suffix.lower()
    if suffix not in SUPPORTED_SUFFIXES:
        raise UnsupportedDocument(f"Unsupported file type {suffix or '(none)'}. Use PDF, JPG, PNG, TIFF, XLSX, XLS, or CSV.")
    if suffix in SPREADSHEET_TYPES:
        try:
            sheets, text = load_spreadsheet(path)
        except Exception as exc:
            raise UnsupportedDocument(f"Spreadsheet could not be parsed (possibly corrupted): {exc}") from exc
        return Document(
            path=path,
            mime_type=SPREADSHEET_TYPES[suffix],
            page_count=len(sheets),
            text_layer=text[:MAX_TEXT_LAYER_CHARS],
            doc_kind="spreadsheet",
            sheet_count=len(sheets),
            sheets=sheets,
        )
    try:
        with pymupdf.open(path) as doc:
            page_count = doc.page_count
            if page_count == 0:
                raise UnsupportedDocument("The document has no pages.")
            chunks: list[str] = []
            total_chars = 0
            if suffix == ".pdf":
                for page in doc:
                    page_text = page.get_text()
                    if page_text:
                        chunks.append(page_text)
                        total_chars += len(page_text)
                    if total_chars >= MAX_TEXT_LAYER_CHARS:
                        break
            text = "\n".join(chunks)[:MAX_TEXT_LAYER_CHARS]
    except UnsupportedDocument:
        raise
    except Exception as exc:
        raise UnsupportedDocument(f"File could not be opened (possibly corrupted): {exc}") from exc

    mime = "application/pdf" if suffix == ".pdf" else NATIVE_IMAGE_TYPES.get(suffix, "image/tiff")
    kind: Literal["pdf", "image"] = "pdf" if suffix == ".pdf" else "image"
    return Document(path, mime, page_count, text if len(text.strip()) >= MIN_TEXT_LAYER_CHARS else None, doc_kind=kind)


def render_page(path: Path, page: int, dpi: int = 144) -> bytes:
    with pymupdf.open(path) as doc:
        if not 1 <= page <= doc.page_count:
            raise IndexError(page)
        return doc[page - 1].get_pixmap(dpi=dpi).tobytes("png")
