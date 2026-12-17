import asyncio
import hashlib
import logging
import uuid
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from src.api.schemas import Connect, Document, Feedback, Question, Result
from src.config import load_settings
from src.ingestion.pipeline import ingest
from src.services.workspace import Workspace, telemetry


def failure(code, msg):
    return JSONResponse({"detail": msg}, status_code=code)


def create_app(cfg=None):
    cfg = cfg or load_settings()

    @asynccontextmanager
    async def lifespan(app):
        app.state.service = Workspace(cfg)
        try:
            yield
        finally:
            app.state.service.close()

    app = FastAPI(title="HybridQuery", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors,
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "X-Session"],
    )

    @app.middleware("http")
    async def limits(req: Request, call_next):
        rid = uuid.uuid4().hex
        req.state.id = rid
        try:
            if req.method == "POST":
                size = req.headers.get("content-length", "")
                if not size.isdecimal() or "transfer-encoding" in req.headers:
                    raise HTTPException(411, "Content-Length required")
                if int(size) > cfg.max_bytes + 8192:
                    raise HTTPException(413, "Request too large")
            response = await asyncio.wait_for(call_next(req), cfg.timeout)
        except HTTPException as exc:
            response = failure(exc.status_code, exc.detail)
        except TimeoutError:
            response = failure(504, "Deadline exceeded")
        except Exception as exc:
            logging.error("request=%s failure=%s", rid, type(exc).__name__)
            response = failure(500, "Request failed")
        response.headers["X-Request-ID"] = rid
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid(req, exc):
        return failure(422, "Invalid request")

    def auth(
        req: Request,
        creds: Annotated[
            HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))
        ],
        x_session: Annotated[str, Header(pattern="^[a-zA-Z0-9_-]{1,64}$")] = "default",
    ):
        service = req.app.state.service
        identity = service.identify(creds.credentials, x_session) if creds else None
        if not identity or not creds:
            raise HTTPException(401, "Authentication required")
        if not service.allowed(hashlib.sha256(creds.credentials.encode()).hexdigest()):
            raise HTTPException(429, "Rate limit")
        return service, *identity

    access = Depends(auth)

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.get("/ready")
    def ready(req: Request):
        with req.app.state.service.store.connection() as conn:
            conn.execute("SELECT id FROM docs LIMIT 1")
        return {"status": "ready"}

    @app.post("/api/v1/query", response_model=Result)
    def query(body: Question, request: Request, tasks: BackgroundTasks, ctx=access):
        w, owner, admin = ctx
        result, record = w.query(owner, body.question, request.state.id, admin)
        if cfg.langfuse_host:
            tasks.add_task(telemetry, cfg, record)
        return result

    @app.post("/api/v1/database/connect")
    def connect(body: Connect, ctx=access):
        w, owner, admin = ctx
        if body.source == "configured" and not admin:
            raise HTTPException(403, "Restricted")
        try:
            return w.connect(owner, body.source)
        except Exception as exc:
            raise HTTPException(503, "Source unavailable") from exc

    @app.get("/api/v1/database/schema")
    def schema(ctx=access):
        w, owner, admin = ctx
        if not admin:
            raise HTTPException(403, "Restricted")
        if owner not in w.selection:
            raise HTTPException(409, "Connect first")
        return w.sources[w.selection[owner]].schema

    @app.post("/api/v1/documents/upload", response_model=Document, status_code=201)
    def upload(file: UploadFile, ctx=access):
        w, owner, _ = ctx
        data = file.file.read(cfg.max_bytes + 1)
        if len(data) > cfg.max_bytes:
            raise HTTPException(413, "File too large")
        try:
            return ingest(w.store, owner, file.filename or "", data)
        except Exception as exc:
            raise HTTPException(422, "Cannot index this document") from exc

    @app.get("/api/v1/documents", response_model=list[Document])
    def documents(ctx=access):
        return ctx[0].store.documents(ctx[1])

    @app.delete("/api/v1/documents/{id}", status_code=204)
    def remove(id: str, ctx=access):
        if not ctx[0].store.delete(ctx[1], id):
            raise HTTPException(404, "Document not found")

    @app.get("/api/v1/metrics")
    def metrics(ctx=access):
        w, owner, _ = ctx
        with w.lock:
            rows = list(w.usage[owner])
        return {
            "requests": rows,
            "success_rate": sum(not r["error"] for r in rows) / len(rows) if rows else None,
        }

    @app.post("/api/v1/feedback")
    def feedback(body: Feedback, ctx=access):
        w, owner, _ = ctx
        with w.lock:
            for record in w.usage[owner]:
                if record["id"] == body.request_id:
                    record["vote"] = body.vote
                    return {"saved": True}
        raise HTTPException(404, "Unknown request")

    return app


app = create_app()
