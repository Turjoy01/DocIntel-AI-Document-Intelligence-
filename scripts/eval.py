"""Self-contained evaluation benchmark: accuracy, latency, and success/failure rates."""

import hashlib
import tempfile
import time
from pathlib import Path
import sys

import pymupdf
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.app.config import get_settings
from backend.app.extraction.documents import load_document
from backend.app.extraction.extractors import build_extractor
from backend.app.schemas import RawExtraction
from backend.app.verification.normalize import normalize_extraction

FIELDS = ("supplier_name", "customer_name", "invoice_number", "issue_date", "due_date", "subtotal", "tax_amount", "total_amount")


def _build_eval_cases(tmpdir: Path) -> list[tuple[Path, RawExtraction]]:
    pdf_path = tmpdir / "eval_digital.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    y = 56
    for line in [
        "INVOICE",
        "Supplier: Apex Cloud Infrastructure Inc.",
        "Customer: Horizon Analytics Corp.",
        "Invoice No: EV-2026-001",
        "Issue Date: 2026-03-01",
        "Due Date: 2026-03-31",
        "Currency: USD",
        "GPU Compute Cluster | Qty: 40 | Unit: hrs | Unit Price: 25 | Amount: 1000",
        "Subtotal: 1000",
        "Tax (10%): 100",
        "Total: 1100",
    ]:
        page.insert_text((52, y), line, fontsize=11)
        y += 18
    doc.save(pdf_path)
    doc.close()

    img_path = tmpdir / "eval_scan.png"
    img = Image.new("RGB", (800, 600), color=(252, 252, 250))
    draw = ImageDraw.Draw(img)
    y = 48
    for line in [
        "INVOICE",
        "Supplier: Metro Supplies Ltd.",
        "Customer: Horizon Analytics Corp.",
        "Invoice No: EV-2026-002",
        "Issue Date: 2026-03-10",
        "Due Date: 2026-03-25",
        "Currency: USD",
        "Desk Monitors   Qty: 2   Unit Price: 300   Amount: 600",
        "Subtotal: 600",
        "Tax (10%): 60",
        "Total: 660",
    ]:
        draw.text((48, y), line, fill=(20, 20, 24))
        y += 38
    img.save(img_path)

    return [
        (
            pdf_path,
            RawExtraction(
                supplier_name="Apex Cloud Infrastructure Inc.",
                customer_name="Horizon Analytics Corp.",
                invoice_number="EV-2026-001",
                issue_date="2026-03-01",
                due_date="2026-03-31",
                currency="USD",
                lines=[{"description": "GPU Compute Cluster", "quantity": "40", "unit": "hrs", "unit_price": "25", "tax_rate": "10%", "amount": "1000"}],
                subtotal="1000",
                tax_brackets=[{"rate": "10%", "base": "1000", "tax": "100"}],
                total="1100",
                header_total="1100",
            ),
        ),
        (
            img_path,
            RawExtraction(
                supplier_name="Metro Supplies Ltd.",
                customer_name="Horizon Analytics Corp.",
                invoice_number="EV-2026-002",
                issue_date="2026-03-10",
                due_date="2026-03-25",
                currency="USD",
                lines=[{"description": "Desk Monitors", "quantity": "2", "unit": "pcs", "unit_price": "300", "tax_rate": "10%", "amount": "600"}],
                subtotal="600",
                tax_brackets=[{"rate": "10%", "base": "600", "tax": "60"}],
                total="660",
                header_total="660",
            ),
        ),
    ]


def main() -> None:
    settings = get_settings()
    extractor = build_extractor(settings)
    print(f"DocIntel AI Evaluator — provider: {extractor.name} ({extractor.model or 'local'})\n")

    matched = total = ok_docs = fail_docs = 0
    latencies: list[float] = []

    with tempfile.TemporaryDirectory() as tmp:
        for path, raw_expected in _build_eval_cases(Path(tmp)):
            expected = normalize_extraction(raw_expected).draft
            sha = hashlib.sha256(path.read_bytes()).hexdigest()
            t0 = time.perf_counter()
            try:
                actual_res = extractor.extract(load_document(path), sha)
                elapsed = time.perf_counter() - t0
                latencies.append(elapsed)
                actual = normalize_extraction(actual_res.raw).draft
                diffs = [f for f in FIELDS if getattr(expected, f) != getattr(actual, f)]
                if len(expected.lines) != len(actual.lines):
                    diffs.append(f"lines({len(actual.lines)}!={len(expected.lines)})")
                matched += len(FIELDS) + 1 - len(diffs)
                total += len(FIELDS) + 1
                ok_docs += 1
                print(f"  {path.name:20s} {elapsed:5.2f}s  [{actual_res.source:28s}]  {'OK' if not diffs else 'DIFF: ' + ', '.join(diffs)}")
            except Exception as exc:
                fail_docs += 1
                print(f"  {path.name:20s} FAILED: {exc}")

    docs = ok_docs + fail_docs
    avg_ms = (sum(latencies) / len(latencies) * 1000) if latencies else 0
    print(f"\nField accuracy:  {matched}/{total} ({(matched / total * 100) if total else 0:.1f}%)")
    print(f"Success rate:    {ok_docs}/{docs} ({(ok_docs / docs * 100) if docs else 0:.1f}%) | Failure rate: {(fail_docs / docs * 100) if docs else 0:.1f}%")
    print(f"Avg latency:     {avg_ms:.1f} ms")


if __name__ == "__main__":
    main()
