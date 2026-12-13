import asyncio
import hashlib
import json
import shutil
import uuid
from datetime import date
from pathlib import Path
from typing import Any

from .config import Settings
from .db import Store, _dump, _load
from .extraction.documents import load_document, render_page
from .extraction.extractors import ExtractionUnavailable, Extractor, build_extractor
from .schemas import (
    AnnotationState,
    Check,
    CheckLevel,
    CrossVerifyReport,
    Draft,
    Invoice,
    InvoiceSummary,
    Printed,
    RawExtraction,
    SearchHit,
    Status,
)
from .search import document_corpus_text, embed_text, search_documents
from .verification.checks import Context, DuplicateHit, run_checks
from .verification.cross_verify import cross_verify as run_cross_verify
from .verification.normalize import DEFAULT_TAX_RATES, normalize_extraction
from .verification.parsing import parse_amount, parse_date


class EventBus:
    def __init__(self) -> None:
        self._subscribers: set[asyncio.Queue] = set()

    def subscribe(self) -> asyncio.Queue:
        queue: asyncio.Queue = asyncio.Queue(maxsize=100)
        self._subscribers.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue) -> None:
        self._subscribers.discard(queue)

    def publish(self, event: dict[str, Any]) -> None:
        for queue in list(self._subscribers):
            try:
                queue.put_nowait(event)
            except asyncio.QueueFull:
                pass


class DocumentService:
    def __init__(self, settings: Settings, store: Store, extractor: Extractor | None = None):
        self.settings = settings
        self.store = store
        self.extractor = extractor or build_extractor(settings)
        self.events = EventBus()
        self._semaphore = asyncio.Semaphore(settings.max_concurrent_extractions)
        settings.uploads_dir.mkdir(parents=True, exist_ok=True)

    def health(self) -> dict[str, Any]:
        return {
            "status": "ok",
            "extractor": self.extractor.name,
            "model": self.extractor.model,
            "live_ai": self.extractor.name in {"gemini", "openai", "local-vlm"},
        }

    def stats(self) -> dict[str, Any]:
        rows = self.store.list_rows()
        by_status: dict[str, int] = {}
        amount_by_status: dict[str, int] = {}
        calls = input_tokens = output_tokens = 0
        est_cost = 0.0
        for row in rows:
            st = row["status"]
            by_status[st] = by_status.get(st, 0) + 1
            draft = _load(row["draft_json"]) or {}
            amt = draft.get("total_amount") or 0
            amount_by_status[st] = amount_by_status.get(st, 0) + amt
            usage = _load(row["usage_json"]) or {}
            if usage.get("input_tokens"):
                calls += 1
                input_tokens += usage.get("input_tokens", 0)
                output_tokens += usage.get("output_tokens", 0)
                est_cost += float(usage.get("cost_usd", 0.0))
        return {
            "by_status": by_status,
            "amount_by_status": amount_by_status,
            "total": len(rows),
            "registered_amount": amount_by_status.get(Status.registered.value, 0),
            "usage": {
                "calls": calls,
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "est_cost_usd": round(est_cost, 6),
            },
        }

    def ingest_bytes(self, filename: str, content: bytes) -> InvoiceSummary:
        invoice_id = uuid.uuid4().hex[:12]
        safe_name = Path(filename).name
        dest = self.settings.uploads_dir / f"{invoice_id}_{safe_name}"
        dest.write_bytes(content)
        try:
            doc = load_document(dest)
        except Exception:
            try:
                dest.unlink(missing_ok=True)
            except OSError:
                pass
            raise
        sha256 = hashlib.sha256(content).hexdigest()
        self.store.create_invoice({
            "id": invoice_id,
            "filename": safe_name,
            "file_path": str(dest),
            "mime_type": doc.mime_type,
            "doc_kind": doc.doc_kind,
            "page_count": doc.page_count,
            "sheet_count": doc.sheet_count,
            "sha256": sha256,
            "has_text_layer": doc.text_layer is not None,
            "extracted_text": doc.text_layer,
            "sheets": doc.sheets,
            "status": Status.queued.value,
            "reason": "Waiting for extraction",
        })
        self.store.log("user", "uploaded", invoice_id, {"filename": safe_name, "kind": doc.doc_kind, "pages": doc.page_count})
        summary = self._summary(invoice_id)
        self._emit(summary)
        return summary

    async def process_invoice(self, invoice_id: str, force: bool = False) -> Invoice:
        async with self._semaphore:
            return await asyncio.to_thread(self._process_sync, invoice_id, force)

    def _process_sync(self, invoice_id: str, force: bool = False) -> Invoice:
        row = self.store.get_row(invoice_id)
        if not row:
            raise KeyError(invoice_id)
        self.store.update_invoice(invoice_id, status=Status.processing.value, reason="Extracting structured data")
        self._emit(self._summary(invoice_id))

        try:
            doc = load_document(Path(row["file_path"]))
            result = self.extractor.extract(doc, row["sha256"], force=force)
            norm = normalize_extraction(result.raw)
            annotations = [AnnotationState(**a.model_dump()) for a in result.raw.annotations]
            corpus = document_corpus_text({**row, "extracted_text": doc.text_layer or row.get("extracted_text")}, norm.draft.model_dump())
            self.store.update_invoice(
                invoice_id,
                extractor=result.source,
                draft_json=_dump(norm.draft),
                printed_json=_dump(norm.printed),
                raw_json=_dump(result.raw),
                annotations_json=_dump(annotations),
                embedding_json=_dump(embed_text(corpus)),
                usage_json=_dump(result.usage) if result.usage else None,
                api_error_json=None,
            )
            self.store.log("ai", "extracted", invoice_id, {"source": result.source, "usage": result.usage})
            return self.reverify(invoice_id, parse_issues=norm.issues, doc_text=doc.text_layer)
        except ExtractionUnavailable as exc:
            self.store.update_invoice(invoice_id, status=Status.error.value, reason=str(exc))
            self.store.log("system", "extraction_unavailable", invoice_id, {"error": str(exc)})
            inv = self.store.get(invoice_id)
            assert inv
            self._emit(inv)
            return inv
        except Exception as exc:
            self.store.update_invoice(invoice_id, status=Status.error.value, reason=f"Extraction failed: {exc}")
            self.store.log("system", "extraction_failed", invoice_id, {"error": str(exc)})
            inv = self.store.get(invoice_id)
            assert inv
            self._emit(inv)
            return inv

    def reverify(self, invoice_id: str, parse_issues: list[Check] | None = None, doc_text: str | None = None) -> Invoice:
        row = self.store.get_row(invoice_id)
        if not row or not row["draft_json"]:
            raise KeyError(invoice_id)
        draft = Draft.model_validate(_load(row["draft_json"]))
        printed = Printed.model_validate(_load(row["printed_json"])) if row["printed_json"] else Printed()
        raw = RawExtraction.model_validate(_load(row["raw_json"])) if row["raw_json"] else RawExtraction()
        annotations = [AnnotationState.model_validate(a) for a in (_load(row["annotations_json"]) or [])]

        if doc_text is None and row["has_text_layer"]:
            doc_text = row.get("extracted_text")

        dup, possible_dup = self._find_duplicates(invoice_id, row["sha256"], draft)
        resolved_fields = {a.affects_field for a in annotations if a.affects_field and a.resolution}
        low_conf = [f for f in raw.low_confidence_fields if f not in resolved_fields]

        ctx = Context(
            tax_rates=DEFAULT_TAX_RATES,
            is_invoice=raw.is_invoice,
            duplicate=dup,
            possible_duplicate=possible_dup,
            annotations=annotations,
            low_confidence_fields=low_conf,
            text_layer=doc_text if row.get("doc_kind") == "pdf" else None,
        )
        checks = [*(parse_issues or []), *run_checks(draft, printed, ctx)]

        current = Status(row["status"])
        if current in {Status.registered, Status.held, Status.rejected}:
            next_status, reason = current, row["reason"]
        else:
            next_status, reason = self._derive_status(checks)

        self.store.update_invoice(
            invoice_id,
            checks_json=_dump(checks),
            status=next_status.value,
            reason=reason,
            duplicate_of=dup.invoice_id if dup else None,
        )
        inv = self.store.get(invoice_id)
        assert inv
        self._emit(inv)
        return inv

    def _find_duplicates(self, invoice_id: str, sha256: str, draft: Draft) -> tuple[DuplicateHit | None, DuplicateHit | None]:
        rows = self.store.list_rows()
        rows.reverse()
        exact: DuplicateHit | None = None
        possible: DuplicateHit | None = None
        for other in rows:
            if other["id"] == invoice_id or other["status"] == Status.rejected.value:
                continue
            if other["sha256"] == sha256:
                exact = DuplicateHit(other["id"], other["filename"], "Identical file already uploaded")
                break
            od = _load(other["draft_json"]) or {}
            if (
                other.get("doc_kind") != "spreadsheet"
                and draft.invoice_number
                and od.get("invoice_number") == draft.invoice_number
                and (od.get("supplier_name") or "").lower() == (draft.supplier_name or "").lower()
            ):
                exact = DuplicateHit(other["id"], other["filename"], f"Duplicate invoice number {draft.invoice_number}")
                break
            if (
                possible is None
                and draft.supplier_name
                and draft.total_amount is not None
                and draft.issue_date
                and od.get("supplier_name") == draft.supplier_name
                and od.get("total_amount") == draft.total_amount
                and od.get("issue_date")
            ):
                delta = abs((date.fromisoformat(draft.issue_date) - date.fromisoformat(od["issue_date"])).days)
                if delta <= self.settings.duplicate_window_days:
                    possible = DuplicateHit(other["id"], other["filename"], f"Same supplier & total within {delta} days")
        return exact, possible

    @staticmethod
    def _derive_status(checks: list[Check]) -> tuple[Status, str | None]:
        by_id = {c.id: c for c in checks}
        if by_id.get("duplicate") and by_id["duplicate"].level == CheckLevel.fail:
            return Status.duplicate, by_id["duplicate"].message
        fails = [c for c in checks if c.level == CheckLevel.fail]
        if fails:
            return Status.needs_review, fails[0].message
        warns = [c for c in checks if c.level == CheckLevel.warn]
        if warns:
            return Status.needs_review, warns[0].message
        return Status.ready, None

    def update_draft(self, invoice_id: str, new_draft: Draft) -> Invoice:
        row = self.store.get_row(invoice_id)
        if not row:
            raise KeyError(invoice_id)
        if row["status"] == Status.registered.value:
            raise ValueError("Approved documents cannot be edited")
        old = Draft.model_validate(_load(row["draft_json"])) if row["draft_json"] else Draft()
        changes = self._diff_draft(old, new_draft)
        corpus = document_corpus_text(row, new_draft.model_dump())
        self.store.update_invoice(invoice_id, draft_json=_dump(new_draft), embedding_json=_dump(embed_text(corpus)), api_error_json=None)
        if changes:
            self.store.log("user", "edited_draft", invoice_id, {"changes": changes})
        return self.reverify(invoice_id)

    @staticmethod
    def _diff_draft(old: Draft, new: Draft) -> dict[str, Any]:
        diff: dict[str, Any] = {}
        for field_name in ("supplier_name", "customer_name", "invoice_number", "issue_date", "due_date", "currency", "subtotal", "tax_amount", "total_amount"):
            a, b = getattr(old, field_name), getattr(new, field_name)
            if a != b:
                diff[field_name] = {"from": a, "to": b}
        if old.lines != new.lines:
            diff["lines"] = {"from_count": len(old.lines), "to_count": len(new.lines)}
        return diff

    def resolve_annotation(self, invoice_id: str, index: int, action: str) -> Invoice:
        row = self.store.get_row(invoice_id)
        if not row or not row["draft_json"]:
            raise KeyError(invoice_id)
        annotations = [AnnotationState.model_validate(a) for a in (_load(row["annotations_json"]) or [])]
        if not 0 <= index < len(annotations):
            raise IndexError("Annotation index out of range")
        ann = annotations[index]
        draft = Draft.model_validate(_load(row["draft_json"]))

        if action == "apply":
            ann.resolution = "applied"
            if ann.affects_field and ann.suggested_value:
                ref_year = date.fromisoformat(draft.issue_date).year if draft.issue_date else None
                if ann.affects_field == "due_date":
                    parsed = parse_date(ann.suggested_value, reference_year=ref_year)
                    if parsed:
                        draft.due_date = parsed.isoformat()
                elif ann.affects_field == "issue_date":
                    parsed = parse_date(ann.suggested_value, reference_year=ref_year)
                    if parsed:
                        draft.issue_date = parsed.isoformat()
                elif ann.affects_field == "total_amount":
                    draft.total_amount = parse_amount(ann.suggested_value)
                elif ann.affects_field == "invoice_number":
                    draft.invoice_number = ann.suggested_value.strip()
        elif action == "dismiss":
            ann.resolution = "dismissed"
        else:
            raise ValueError("action must be 'apply' or 'dismiss'")

        self.store.update_invoice(invoice_id, draft_json=_dump(draft), annotations_json=_dump(annotations))
        self.store.log("user", f"annotation_{action}", invoice_id, {"text": ann.text, "field": ann.affects_field})
        return self.reverify(invoice_id)

    def hold(self, invoice_id: str, reason: str) -> Invoice:
        if not self.store.get_row(invoice_id):
            raise KeyError(invoice_id)
        self.store.update_invoice(invoice_id, status=Status.held.value, hold_reason=reason, reason=f"On hold: {reason}")
        self.store.log("user", "held", invoice_id, {"reason": reason})
        inv = self.store.get(invoice_id)
        assert inv
        self._emit(inv)
        return inv

    def release(self, invoice_id: str) -> Invoice:
        if not self.store.get_row(invoice_id):
            raise KeyError(invoice_id)
        self.store.update_invoice(invoice_id, status=Status.needs_review.value, hold_reason=None, reason=None)
        self.store.log("user", "released", invoice_id)
        return self.reverify(invoice_id)

    def reject(self, invoice_id: str, reason: str) -> Invoice:
        if not self.store.get_row(invoice_id):
            raise KeyError(invoice_id)
        self.store.update_invoice(invoice_id, status=Status.rejected.value, hold_reason=reason, reason=f"Rejected: {reason}")
        self.store.log("user", "rejected", invoice_id, {"reason": reason})
        inv = self.store.get(invoice_id)
        assert inv
        self._emit(inv)
        return inv

    def build_payload(self, invoice_id: str) -> dict[str, Any]:
        inv = self.store.get(invoice_id)
        if not inv or not inv.draft:
            raise KeyError(invoice_id)
        return inv.draft.model_dump()

    def approve(self, invoice_id: str) -> Invoice:
        inv = self.store.get(invoice_id)
        if not inv or not inv.draft:
            raise KeyError(invoice_id)
        if inv.status == Status.registered:
            return inv
        failing = [c for c in inv.checks if c.level == CheckLevel.fail]
        if failing:
            raise ValueError(f"Cannot approve while checks fail: {failing[0].label} — {failing[0].message}")
        count = sum(1 for r in self.store.list_rows(Status.registered.value))
        record_id = f"DOC-{count + 1:04d}"
        self.store.update_invoice(invoice_id, status=Status.registered.value, accounting_id=record_id, reason=None, api_error_json=None)
        self.store.log("user", "approved", invoice_id, {"record_id": record_id})
        updated = self.store.get(invoice_id)
        assert updated
        self._emit(updated)
        return updated

    def approve_ready(self) -> dict[str, list[Invoice]]:
        approved: list[Invoice] = []
        failed: list[Invoice] = []
        rows = list(reversed(self.store.list_rows(Status.ready.value)))
        for row in rows:
            try:
                approved.append(self.approve(row["id"]))
            except Exception:
                inv = self.store.get(row["id"])
                if inv:
                    failed.append(inv)
        return {"registered": approved, "failed": failed}

    def search(
        self,
        query: str = "",
        mode: str = "hybrid",
        status: str | None = None,
        supplier: str | None = None,
        min_amount: int | None = None,
        max_amount: int | None = None,
        limit: int = 50,
    ) -> list[SearchHit]:
        bundle = []
        for row in self.store.list_rows():
            draft = _load(row["draft_json"]) or {}
            summary = self.store._to_summary(row)
            vec = _load(row.get("embedding_json"))
            bundle.append((row, draft, summary, vec))
        return search_documents(bundle, query=query, mode=mode, status=status, supplier=supplier, min_amount=min_amount, max_amount=max_amount, limit=limit)

    def cross_verify_docs(self, source_id: str, target_id: str) -> CrossVerifyReport:
        src = self.store.get(source_id)
        tgt = self.store.get(target_id)
        if not src or not tgt:
            raise KeyError("One or both documents were not found")
        report = run_cross_verify(src, tgt)
        self.store.log("user", "cross_verified", source_id, {"target_id": target_id, "status": report.overall_status, "mode": report.mode})
        return report

    def delete_invoice(self, invoice_id: str) -> bool:
        row = self.store.get_row(invoice_id)
        if not row:
            return False
        try:
            Path(row["file_path"]).unlink(missing_ok=True)
        except OSError:
            pass
        ok = self.store.delete_invoice(invoice_id)
        self.events.publish({"type": "reset"})
        return ok

    def page_png(self, invoice_id: str, page: int) -> bytes:
        row = self.store.get_row(invoice_id)
        if not row:
            raise KeyError(invoice_id)
        return render_page(Path(row["file_path"]), page)

    def file_path(self, invoice_id: str) -> tuple[Path, str, str]:
        row = self.store.get_row(invoice_id)
        if not row:
            raise KeyError(invoice_id)
        return Path(row["file_path"]), row["mime_type"], row["filename"]

    def reset(self) -> None:
        self.store.clear()
        shutil.rmtree(self.settings.uploads_dir, ignore_errors=True)
        self.settings.uploads_dir.mkdir(parents=True, exist_ok=True)
        self.store.log("user", "reset_workspace")
        self.events.publish({"type": "reset"})

    def _summary(self, invoice_id: str) -> InvoiceSummary:
        inv = self.store.get(invoice_id)
        assert inv
        return InvoiceSummary(**{k: getattr(inv, k) for k in InvoiceSummary.model_fields})

    def _emit(self, inv: InvoiceSummary) -> None:
        summary = InvoiceSummary(**{k: getattr(inv, k) for k in InvoiceSummary.model_fields})
        self.events.publish({"type": "invoice", "invoice": json.loads(summary.model_dump_json())})
