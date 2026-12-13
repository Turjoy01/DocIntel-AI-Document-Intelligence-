import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .schemas import (
    ActivityEntry,
    AnnotationState,
    Check,
    CheckLevel,
    Draft,
    Invoice,
    InvoiceSummary,
    Printed,
    RawExtraction,
    Status,
)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _dump(model: Any) -> str | None:
    if model is None:
        return None
    if isinstance(model, list):
        return json.dumps([m.model_dump() if hasattr(m, "model_dump") else m for m in model], ensure_ascii=False)
    if hasattr(model, "model_dump"):
        return json.dumps(model.model_dump(), ensure_ascii=False)
    return json.dumps(model, ensure_ascii=False)


def _load(raw: str | None) -> Any:
    return json.loads(raw) if raw else None


class Store:
    def __init__(self, db_path: Path):
        self.db_path = db_path
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init()

    @contextmanager
    def _conn(self):
        needs_init = not self.db_path.exists() or self.db_path.stat().st_size == 0
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        if needs_init:
            self._init_conn(conn)
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init(self) -> None:
        with self._conn() as conn:
            self._init_conn(conn)

    def _init_conn(self, conn: sqlite3.Connection) -> None:
        conn.executescript("""
                CREATE TABLE IF NOT EXISTS invoices (
                    id TEXT PRIMARY KEY,
                    filename TEXT NOT NULL,
                    file_path TEXT NOT NULL,
                    mime_type TEXT NOT NULL,
                    doc_kind TEXT NOT NULL DEFAULT 'pdf',
                    page_count INTEGER NOT NULL,
                    sheet_count INTEGER NOT NULL DEFAULT 0,
                    sha256 TEXT NOT NULL,
                    has_text_layer INTEGER NOT NULL DEFAULT 0,
                    extracted_text TEXT,
                    sheets_json TEXT,
                    embedding_json TEXT,
                    status TEXT NOT NULL,
                    reason TEXT,
                    extractor TEXT,
                    match_method TEXT DEFAULT 'none',
                    draft_json TEXT,
                    printed_json TEXT,
                    raw_json TEXT,
                    checks_json TEXT NOT NULL DEFAULT '[]',
                    annotations_json TEXT NOT NULL DEFAULT '[]',
                    hold_reason TEXT,
                    api_error_json TEXT,
                    duplicate_of TEXT,
                    accounting_id TEXT,
                    usage_json TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS activity (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    invoice_id TEXT,
                    at TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    action TEXT NOT NULL,
                    detail_json TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_invoices_created ON invoices(created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_activity_invoice ON activity(invoice_id, id DESC);
            """)
        existing = {r["name"] for r in conn.execute("PRAGMA table_info(invoices)").fetchall()}
        for col, ddl in (
            ("doc_kind", "TEXT NOT NULL DEFAULT 'pdf'"),
            ("sheet_count", "INTEGER NOT NULL DEFAULT 0"),
            ("extracted_text", "TEXT"),
            ("sheets_json", "TEXT"),
            ("embedding_json", "TEXT"),
        ):
            if col not in existing:
                conn.execute(f"ALTER TABLE invoices ADD COLUMN {col} {ddl}")

    def create_invoice(self, record: dict[str, Any]) -> None:
        now = utcnow().isoformat()
        with self._conn() as conn:
            conn.execute(
                """INSERT INTO invoices
                   (id, filename, file_path, mime_type, doc_kind, page_count, sheet_count, sha256, has_text_layer, extracted_text, sheets_json, status, reason, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    record["id"], record["filename"], record["file_path"], record["mime_type"],
                    record.get("doc_kind", "pdf"), record["page_count"], record.get("sheet_count", 0),
                    record["sha256"], int(record["has_text_layer"]),
                    record.get("extracted_text"), _dump(record.get("sheets")) if record.get("sheets") else None,
                    record["status"], record.get("reason"), now, now,
                ),
            )

    def update_invoice(self, invoice_id: str, **fields: Any) -> None:
        if not fields:
            return
        fields["updated_at"] = utcnow().isoformat()
        cols = ", ".join(f"{k} = ?" for k in fields)
        with self._conn() as conn:
            conn.execute(f"UPDATE invoices SET {cols} WHERE id = ?", (*fields.values(), invoice_id))

    def get_row(self, invoice_id: str) -> dict[str, Any] | None:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM invoices WHERE id = ?", (invoice_id,)).fetchone()
            return dict(row) if row else None

    def get(self, invoice_id: str) -> Invoice | None:
        row = self.get_row(invoice_id)
        return self._to_invoice(row) if row else None

    def list_rows(self, status: str | None = None) -> list[dict[str, Any]]:
        with self._conn() as conn:
            if status:
                rows = conn.execute("SELECT * FROM invoices WHERE status = ? ORDER BY created_at DESC, rowid DESC", (status,)).fetchall()
            else:
                rows = conn.execute("SELECT * FROM invoices ORDER BY created_at DESC, rowid DESC").fetchall()
            return [dict(r) for r in rows]

    def list_summaries(self, status: str | None = None) -> list[InvoiceSummary]:
        return [self._to_summary(row) for row in self.list_rows(status)]

    def delete_invoice(self, invoice_id: str) -> bool:
        with self._conn() as conn:
            cur = conn.execute("DELETE FROM invoices WHERE id = ?", (invoice_id,))
            conn.execute("DELETE FROM activity WHERE invoice_id = ?", (invoice_id,))
            return cur.rowcount > 0

    def clear(self) -> None:
        with self._conn() as conn:
            conn.execute("DELETE FROM invoices")
            conn.execute("DELETE FROM activity")

    def log(self, actor: str, action: str, invoice_id: str | None = None, detail: dict[str, Any] | None = None) -> None:
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO activity (invoice_id, at, actor, action, detail_json) VALUES (?, ?, ?, ?, ?)",
                (invoice_id, utcnow().isoformat(), actor, action, _dump(detail)),
            )

    def list_activity(self, invoice_id: str | None = None, limit: int = 100) -> list[ActivityEntry]:
        with self._conn() as conn:
            if invoice_id:
                rows = conn.execute(
                    "SELECT * FROM activity WHERE invoice_id = ? ORDER BY id DESC LIMIT ?", (invoice_id, limit)
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM activity ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
            return [
                ActivityEntry(
                    id=r["id"], invoice_id=r["invoice_id"], at=datetime.fromisoformat(r["at"]),
                    actor=r["actor"], action=r["action"], detail=_load(r["detail_json"]),
                )
                for r in rows
            ]

    def _to_summary(self, row: dict[str, Any]) -> InvoiceSummary:
        draft = _load(row["draft_json"]) or {}
        checks = _load(row["checks_json"]) or []
        passed = sum(1 for c in checks if c.get("level") in (CheckLevel.passed.value, CheckLevel.info.value))
        return InvoiceSummary(
            id=row["id"], filename=row["filename"], mime_type=row["mime_type"],
            doc_kind=row.get("doc_kind") or "pdf", page_count=row["page_count"], sheet_count=row.get("sheet_count") or 0,
            status=Status(row["status"]), reason=row["reason"],
            supplier_name=draft.get("supplier_name"), customer_name=draft.get("customer_name"),
            partner_code=draft.get("partner_code"),
            invoice_number=draft.get("invoice_number"), issue_date=draft.get("issue_date"),
            total_amount=draft.get("total_amount"), checks_passed=passed, checks_total=len(checks),
            extractor=row["extractor"], accounting_id=row["accounting_id"],
            created_at=datetime.fromisoformat(row["created_at"]), updated_at=datetime.fromisoformat(row["updated_at"]),
        )

    def _to_invoice(self, row: dict[str, Any]) -> Invoice:
        summary = self._to_summary(row)
        return Invoice(
            **summary.model_dump(),
            sha256=row["sha256"],
            draft=Draft.model_validate(_load(row["draft_json"])) if row["draft_json"] else None,
            printed=Printed.model_validate(_load(row["printed_json"])) if row["printed_json"] else None,
            raw=RawExtraction.model_validate(_load(row["raw_json"])) if row["raw_json"] else None,
            checks=[Check.model_validate(c) for c in (_load(row["checks_json"]) or [])],
            annotations=[AnnotationState.model_validate(a) for a in (_load(row["annotations_json"]) or [])],
            has_text_layer=bool(row["has_text_layer"]),
            extracted_text=row.get("extracted_text"),
            sheets=_load(row.get("sheets_json")) or [],
            hold_reason=row["hold_reason"],
            api_error=_load(row["api_error_json"]),
            duplicate_of=row["duplicate_of"],
            usage=_load(row["usage_json"]),
        )
