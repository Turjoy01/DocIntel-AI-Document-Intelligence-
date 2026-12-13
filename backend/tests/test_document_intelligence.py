from datetime import date, datetime, timezone
from pathlib import Path

import pandas as pd
import pymupdf
import pytest
from fastapi.testclient import TestClient

from backend.app.config import Settings
from backend.app.db import Store
from backend.app.extraction.documents import MAX_AI_VISUAL_PAGES, UnsupportedDocument, load_document
from backend.app.extraction.extractors import RecordedExtractions, ResilientExtractor
from backend.app.extraction.spreadsheets import spreadsheet_to_extraction
from backend.app.main import create_app
from backend.app.schemas import CheckLevel, Draft, Invoice, Line, RawExtraction, Status
from backend.app.search import embed_text, search_documents
from backend.app.service import DocumentService
from backend.app.verification.checks import Context, DuplicateHit, run_checks
from backend.app.verification.cross_verify import cross_verify
from backend.app.verification.normalize import normalize_extraction
from backend.app.verification.parsing import parse_amount, parse_date, parse_rate


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("$1,650.00", 1650), ("€450.00", 450), ("(500)", -500), ("-250", -250), ("10,000", 10000), ("-", None)],
)
def test_parse_amount(raw, expected):
    assert parse_amount(raw) == expected


@pytest.mark.parametrize(
    ("raw", "ref_year", "expected"),
    [("2026-03-01", None, date(2026, 3, 1)), ("2026/03/15", None, date(2026, 3, 15)), ("3/25", 2026, date(2026, 3, 25))],
)
def test_parse_date(raw, ref_year, expected):
    assert parse_date(raw, ref_year) == expected


def test_parse_rate():
    assert parse_rate("10%") == 0.10
    assert parse_rate("8%") == 0.08


def test_validation_catches_math_mismatch_and_duplicates():
    raw = RawExtraction(
        supplier_name="Northstar Logistics LLC",
        customer_name="Horizon Analytics Corp.",
        invoice_number="INV-2026-1002",
        issue_date="2026-03-05",
        due_date="2026-04-04",
        currency="USD",
        lines=[
            {"description": "Express Freight", "quantity": "4", "unit": "pkg", "unit_price": "120", "amount": "480"},
            {"description": "Handling", "quantity": "1", "unit": "lot", "unit_price": "70", "amount": "70"},
        ],
        subtotal="550",
        tax_brackets=[{"rate": "10%", "base": "550", "tax": "55"}],
        total="610",
        header_total="610",
    )
    norm = normalize_extraction(raw)
    checks = {c.id: c for c in run_checks(norm.draft, norm.printed, Context())}
    assert checks["total"].level == CheckLevel.fail
    assert checks["subtotal"].level == CheckLevel.passed

    dup_checks = {
        c.id: c
        for c in run_checks(norm.draft, norm.printed, Context(duplicate=DuplicateHit("d1", "orig.pdf", "Duplicate invoice")))
    }
    assert dup_checks["duplicate"].level == CheckLevel.fail


def test_excel_multisheet_and_csv_parsing(tmp_path: Path):
    xlsx = tmp_path / "ledger.xlsx"
    df1 = pd.DataFrame([
        {"invoice_number": "INV-2026-1001", "supplier_name": "Apex Cloud", "subtotal": 1500, "tax": 150, "total": 1650},
        {"invoice_number": "INV-2026-1002", "supplier_name": "Northstar", "subtotal": 550, "tax": 55, "total": 605},
    ])
    df2 = pd.DataFrame([{"note": "Monthly reconciliation"}])
    with pd.ExcelWriter(xlsx, engine="openpyxl") as writer:
        df1.to_excel(writer, sheet_name="Invoices", index=False)
        df2.to_excel(writer, sheet_name="Notes", index=False)

    doc = load_document(xlsx)
    assert doc.doc_kind == "spreadsheet"
    assert doc.sheet_count == 2
    raw = spreadsheet_to_extraction(doc.sheets, xlsx.name)
    assert raw.invoice_number == "INV-2026-1001"
    assert len(raw.lines) == 2

    csv_path = tmp_path / "expenses.csv"
    csv_path.write_text("invoice_number,supplier_name,description,amount,tax\nEXP-1,CloudDNS,DNS Hosting,300,30\n", encoding="utf-8")
    cdoc = load_document(csv_path)
    assert cdoc.doc_kind == "spreadsheet" and cdoc.sheet_count == 1
    assert spreadsheet_to_extraction(cdoc.sheets, csv_path.name).subtotal == "300"


def test_corrupted_and_unsupported_files_fail_gracefully(tmp_path: Path):
    for name, data in [("corrupt.pdf", b"not-a-pdf"), ("corrupt.xlsx", b"bad-zip"), ("tool.exe", b"MZ")]:
        p = tmp_path / name
        p.write_bytes(data)
        with pytest.raises(UnsupportedDocument):
            load_document(p)


def test_large_pdf_caps_visual_pages(tmp_path: Path):
    pdf_path = tmp_path / "large.pdf"
    doc = pymupdf.open()
    for i in range(40):
        doc.new_page().insert_text((72, 72), f"Invoice page {i + 1} amount 1,000 USD")
    doc.save(pdf_path)
    doc.close()

    loaded = load_document(pdf_path)
    assert loaded.page_count == 40
    assert len(loaded.ai_parts()) <= MAX_AI_VISUAL_PAGES


def test_cross_verify_pdf_to_pdf_and_pdf_to_excel():
    now = datetime.now(timezone.utc)
    inv_a = Invoice(
        id="a", filename="INV-2026-1001.pdf", mime_type="application/pdf", doc_kind="pdf", page_count=2,
        status=Status.ready, sha256="1", created_at=now, updated_at=now,
        draft=Draft(
            supplier_name="Apex Cloud Infrastructure Inc.", customer_name="Horizon Analytics Corp.",
            invoice_number="INV-2026-1001", issue_date="2026-03-01", due_date="2026-03-31", currency="USD",
            lines=[Line(description="GPU Compute Cluster", quantity=40, unit="hrs", unit_price=25, amount=1000)],
            subtotal=1000, tax_amount=100, total_amount=1100,
        ),
    )
    inv_b = inv_a.model_copy(update={"id": "b", "filename": "INV-2026-1001_copy.pdf"})
    assert cross_verify(inv_a, inv_b).overall_status == "matched"

    sheet_doc = Invoice(
        id="s", filename="monthly_ledger.xlsx",
        mime_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        doc_kind="spreadsheet", page_count=1, sheet_count=1, status=Status.ready, sha256="2",
        created_at=now, updated_at=now,
        sheets=[{
            "name": "Invoices",
            "columns": ["invoice_number", "supplier_name", "subtotal", "tax", "total"],
            "row_count": 1,
            "rows": [{"invoice_number": "INV-2026-1001", "supplier_name": "Apex Cloud Infrastructure Inc.", "subtotal": 1000, "tax": 100, "total": 1150}],
        }],
    )
    rep = cross_verify(inv_a, sheet_doc)
    assert rep.mode == "pdf_to_spreadsheet"
    assert rep.overall_status == "discrepancy"
    assert rep.row_results[0].delta == -50


def test_semantic_and_keyword_search():
    now = datetime.now(timezone.utc)
    s1 = Invoice(
        id="1", filename="cloud.pdf", mime_type="application/pdf", doc_kind="pdf", page_count=1,
        status=Status.ready, supplier_name="Apex Cloud", invoice_number="INV-1001",
        total_amount=1650, sha256="a", created_at=now, updated_at=now,
    )
    s2 = Invoice(
        id="2", filename="freight.pdf", mime_type="application/pdf", doc_kind="pdf", page_count=1,
        status=Status.ready, supplier_name="Northstar Logistics", invoice_number="INV-1002",
        total_amount=610, sha256="b", created_at=now, updated_at=now,
    )
    r1 = {"filename": "cloud.pdf", "extracted_text": "GPU Compute Cluster Managed Vector Storage"}
    r2 = {"filename": "freight.pdf", "extracted_text": "Express Freight Shipment Cold-Chain Handling"}
    d1 = {"supplier_name": s1.supplier_name, "invoice_number": s1.invoice_number, "total_amount": s1.total_amount, "lines": []}
    d2 = {"supplier_name": s2.supplier_name, "invoice_number": s2.invoice_number, "total_amount": s2.total_amount, "lines": []}
    bundle = [(r1, d1, s1, embed_text(r1["extracted_text"])), (r2, d2, s2, embed_text(r2["extracted_text"]))]

    hits = search_documents(bundle, query="GPU Compute", mode="hybrid")
    assert hits and hits[0].invoice.id == "1"
    filtered = search_documents(bundle, query="", min_amount=1000)
    assert len(filtered) == 1 and filtered[0].invoice.id == "1"


def test_api_endpoints_end_to_end(tmp_path: Path):
    cfg = Settings(data_dir=tmp_path / "data", openai_api_key=None, gemini_api_key=None, local_llm_url=None)
    store = Store(cfg.db_path)
    records = RecordedExtractions(cfg.cache_dir, cfg.golden_dir)
    svc = DocumentService(cfg, store, extractor=ResilientExtractor([], records))
    client = TestClient(create_app(cfg, svc))

    assert client.get("/api/health").status_code == 200
    assert client.post("/api/invoices", files=[("files", ("bad.pdf", b"corrupt", "application/pdf"))]).status_code == 400

    csv_bytes = b"invoice_number,supplier_name,customer_name,issue_date,description,amount,tax\nEXP-001,CloudDNS,Horizon,2026-03-12,DNS Zone,300,30\n"
    up = client.post("/api/invoices", files=[("files", ("expenses.csv", csv_bytes, "text/csv"))])
    assert up.status_code == 200
    doc_id = up.json()[0]["id"]
    svc._process_sync(doc_id)

    assert len(client.get(f"/api/invoices/{doc_id}/sheets").json()["sheets"]) == 1
    assert "EXP-001" in client.get(f"/api/invoices/{doc_id}/text").json()["extracted_text"]
    assert len(client.get("/api/search", params={"q": "CloudDNS", "mode": "hybrid"}).json()) == 1
    assert client.post("/api/cross-verify", json={"source_id": doc_id, "target_id": doc_id}).json()["overall_status"] == "matched"
    assert client.post(f"/api/invoices/{doc_id}/register").json()["status"] == "registered"
