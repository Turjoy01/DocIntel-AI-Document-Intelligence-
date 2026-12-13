import asyncio
import json
from typing import Literal

from fastapi import FastAPI, File, HTTPException, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .config import Settings, get_settings
from .db import Store
from .extraction.documents import UnsupportedDocument
from .schemas import Draft
from .service import DocumentService


class ReasonBody(BaseModel):
    reason: str


class AnnotationActionBody(BaseModel):
    action: Literal["apply", "dismiss"]


class CrossVerifyBody(BaseModel):
    source_id: str
    target_id: str


def create_app(settings: Settings | None = None, service: DocumentService | None = None) -> FastAPI:
    cfg = settings or get_settings()
    svc = service or DocumentService(cfg, Store(cfg.db_path))

    app = FastAPI(title="DocIntel AI — Document Intelligence System")
    app.state.service = svc
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/health")
    def health():
        return svc.health()

    @app.get("/api/stats")
    def stats():
        return svc.stats()

    @app.get("/api/invoices")
    def list_invoices(status: str | None = None):
        return svc.store.list_summaries(status)

    @app.post("/api/invoices")
    async def upload_invoices(files: list[UploadFile] = File(...)):
        created = []
        for upload in files:
            content = await upload.read()
            try:
                summary = svc.ingest_bytes(upload.filename or "document.pdf", content)
            except UnsupportedDocument as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            created.append(summary)
            asyncio.create_task(svc.process_invoice(summary.id))
        return created

    @app.post("/api/invoices/register-ready")
    def approve_ready():
        return svc.approve_ready()

    @app.get("/api/invoices/{invoice_id}")
    def get_invoice(invoice_id: str):
        inv = svc.store.get(invoice_id)
        if not inv:
            raise HTTPException(status_code=404, detail="Document not found")
        return inv

    @app.get("/api/invoices/{invoice_id}/pages/{page}")
    def get_page(invoice_id: str, page: int):
        try:
            png = svc.page_png(invoice_id, page)
        except (KeyError, IndexError) as exc:
            raise HTTPException(status_code=404, detail="Page not found") from exc
        return Response(content=png, media_type="image/png", headers={"Cache-Control": "public, max-age=3600"})

    @app.get("/api/invoices/{invoice_id}/file")
    def get_file(invoice_id: str):
        try:
            path, mime, filename = svc.file_path(invoice_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Document not found") from exc
        return FileResponse(path, media_type=mime, filename=filename)

    @app.get("/api/invoices/{invoice_id}/text")
    def get_text(invoice_id: str):
        inv = svc.store.get(invoice_id)
        if not inv:
            raise HTTPException(status_code=404, detail="Document not found")
        return {"id": inv.id, "filename": inv.filename, "extracted_text": inv.extracted_text or ""}

    @app.get("/api/invoices/{invoice_id}/sheets")
    def get_sheets(invoice_id: str):
        inv = svc.store.get(invoice_id)
        if not inv:
            raise HTTPException(status_code=404, detail="Document not found")
        return {"id": inv.id, "filename": inv.filename, "sheets": inv.sheets}

    @app.get("/api/search")
    def search(
        q: str = "",
        mode: Literal["hybrid", "keyword", "semantic"] = "hybrid",
        status: str | None = None,
        supplier: str | None = None,
        min_amount: int | None = None,
        max_amount: int | None = None,
        limit: int = 50,
    ):
        return svc.search(q, mode=mode, status=status, supplier=supplier, min_amount=min_amount, max_amount=max_amount, limit=limit)

    @app.post("/api/cross-verify")
    def cross_verify_endpoint(body: CrossVerifyBody):
        try:
            return svc.cross_verify_docs(body.source_id, body.target_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.put("/api/invoices/{invoice_id}/draft")
    def update_draft(invoice_id: str, draft: Draft):
        try:
            return svc.update_draft(invoice_id, draft)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Document not found") from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/invoices/{invoice_id}/annotations/{index}")
    def resolve_annotation(invoice_id: str, index: int, body: AnnotationActionBody):
        try:
            return svc.resolve_annotation(invoice_id, index, body.action)
        except (KeyError, IndexError) as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/invoices/{invoice_id}/reextract")
    async def reextract(invoice_id: str):
        try:
            return await svc.process_invoice(invoice_id, force=True)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Document not found") from exc

    @app.post("/api/invoices/{invoice_id}/hold")
    def hold(invoice_id: str, body: ReasonBody):
        try:
            return svc.hold(invoice_id, body.reason)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Document not found") from exc

    @app.post("/api/invoices/{invoice_id}/release")
    def release(invoice_id: str):
        try:
            return svc.release(invoice_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Document not found") from exc

    @app.post("/api/invoices/{invoice_id}/reject")
    def reject(invoice_id: str, body: ReasonBody):
        try:
            return svc.reject(invoice_id, body.reason)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Document not found") from exc

    @app.get("/api/invoices/{invoice_id}/payload")
    def get_payload(invoice_id: str):
        try:
            return svc.build_payload(invoice_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Document not found") from exc

    @app.post("/api/invoices/{invoice_id}/register")
    def approve_document(invoice_id: str):
        try:
            return svc.approve(invoice_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Document not found") from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.delete("/api/invoices/{invoice_id}", status_code=204)
    def delete_invoice(invoice_id: str):
        if not svc.delete_invoice(invoice_id):
            raise HTTPException(status_code=404, detail="Document not found")

    @app.get("/api/invoices/{invoice_id}/activity")
    def invoice_activity(invoice_id: str, limit: int = 50):
        return svc.store.list_activity(invoice_id=invoice_id, limit=limit)

    @app.get("/api/activity")
    def all_activity(limit: int = 100):
        return svc.store.list_activity(limit=limit)

    @app.post("/api/reset")
    def reset():
        svc.reset()
        return {"ok": True}

    @app.get("/api/events")
    async def events():
        queue = svc.events.subscribe()

        async def stream():
            try:
                yield "retry: 2000\n\n"
                while True:
                    try:
                        event = await asyncio.wait_for(queue.get(), timeout=20.0)
                        yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
                    except asyncio.TimeoutError:
                        yield ": ping\n\n"
            finally:
                svc.events.unsubscribe(queue)

        return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})

    if cfg.web_dist.exists():
        assets = cfg.web_dist / "assets"
        if assets.exists():
            app.mount("/assets", StaticFiles(directory=assets), name="assets")

        @app.get("/{path:path}")
        def spa(path: str):
            target = cfg.web_dist / path
            if path and target.is_file():
                return FileResponse(target)
            return FileResponse(cfg.web_dist / "index.html")

    return app


app = create_app()
