import asyncio
import os
import time
from collections import defaultdict
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import Annotated, Literal

import auth
import jobs
import memory
import model
import rag
from agents import ROLES, redact
from db import (
    Artifact,
    Call,
    Conversation,
    Document,
    Job,
    Message,
    Session,
    Task,
    Trace,
    rows,
)
from fastapi import (
    APIRouter,
    Depends,
    FastAPI,
    File,
    HTTPException,
    Query,
    Request,
    UploadFile,
)
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from registry import registry
from runtime import ExecutionError, answer_origin, harness
from sqlalchemy import text

limits = defaultdict(int)
origins = [
    origin.strip() for origin in os.getenv("ORIGINS", "").split(",") if origin.strip()
]
if "*" in origins:
    raise RuntimeError("Set explicit ORIGINS")
api = APIRouter(prefix="/api", dependencies=[Depends(auth.require_user)])


@asynccontextmanager
async def lifespan(app):
    rag.startup()
    with Session.begin() as s:
        for table in [Trace, Task]:
            s.query(table).filter_by(status="running").update({"status": "failed"})
    jobs.recover()
    worker = asyncio.create_task(jobs.worker())
    try:
        yield
    finally:
        worker.cancel()
        with suppress(asyncio.CancelledError):
            await worker


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.include_router(auth.router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "DELETE", "PUT"],
    allow_headers=["X-MindBridge", "Content-Type"],
)


@app.middleware("http")
async def protect(req: Request, call_next):
    if req.url.path.startswith("/api/"):
        minute = int(time.time() // 60)
        host = req.client.host if req.client else ""
        if minute != limits.get("_minute"):
            limits.clear()
            limits["_minute"] = minute
        req.state.https = req.url.scheme == "https"
        if os.getenv("TRUST_PROXY") == "1":
            host = req.headers.get("x-real-ip", host)
            req.state.https = req.headers.get("x-forwarded-proto") == "https"
        limits[host] += 1
        if limits[host] > 180:
            return JSONResponse({"detail": "请求过于频繁"}, 429)
        local = {"127.0.0.1", "localhost", "::1"}
        if not auth.PRODUCTION:
            local.add("testserver")
        if not req.state.https and req.url.hostname not in local:
            return JSONResponse({"detail": "公网访问请使用 HTTPS"}, 403)
        if req.method not in ("GET", "HEAD", "OPTIONS"):
            if (
                req.headers.get("x-mindbridge") != "1"
                or req.headers.get("sec-fetch-site") == "cross-site"
            ):
                return JSONResponse({"detail": "请求来源校验失败"}, 403)
            if req.url.path.rstrip("/") in ("/api/auth/setup", "/api/auth/login"):
                limits[("login", host)] += 1
                if limits[("login", host)] > 10:
                    return JSONResponse({"detail": "尝试次数过多，请稍后重试"}, 429)
        if int(req.headers.get("content-length", 0)) > 100000:
            return JSONResponse({"detail": "请求过大"}, 413)
    try:
        response = await call_next(req)
    except Exception:  # noqa: BLE001 - Never expose internal errors to clients.
        return JSONResponse({"detail": "服务暂不可用"}, 503)
    response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(RequestValidationError)
async def invalid_input(req: Request, exc):
    # The default error includes raw input, which may contain credentials.
    if req.url.path.startswith("/api/auth/"):
        return JSONResponse({"detail": "请检查用户名格式和密码长度"}, 422)
    return await request_validation_exception_handler(req, exc)


@app.exception_handler(LookupError)
async def missing(req, exc):
    return JSONResponse({"detail": "记录不存在"}, 404)


@app.exception_handler(ValueError)
async def invalid(req, exc):
    return JSONResponse({"detail": "输入无效或幂等键冲突"}, 400)


class Prompt(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    text: str = Field(min_length=1, max_length=2000)


class Chat(Prompt):
    conversation_id: str | None = Field(default=None, pattern="^[a-f0-9]{32}$")


class Submission(Prompt):
    key: str = Field(min_length=8, max_length=100)


@app.get("/health")
def health():
    with Session() as s:
        s.execute(text("SELECT 1"))
    rag.collection().count()
    if memory.cache:
        memory.cache.ping()
    return {"status": "ok"}


@api.post("/chat")
async def chat(data: Chat):
    try:
        return await harness.run(data.text, data.conversation_id)
    except ExecutionError as exc:
        raise HTTPException(502, "执行失败，追踪 ID " + str(exc)) from None


@api.get("/conversations")
def conversations():
    return rows(Conversation)


@api.get("/conversations/{cid}")
def messages(cid: str):
    with Session() as s:
        records = (
            memory.history(s, cid).add_columns(Trace.events).order_by(Message.id).all()
        )
        return [
            {
                "role": m.role,
                "content": m.content,
                "sources": m.sources,
                "trace_id": m.trace_id,
                "origin": answer_origin(events),
            }
            for m, events in records
        ]


@api.get("/dashboard")
def dashboard():
    with Session() as s:
        agents = []
        for name, (role, ability) in ROLES.items():
            task = (
                s.query(Task)
                .filter_by(agent=name)
                .order_by(Task.created.desc())
                .first()
            )
            agents.append(
                {
                    "name": name,
                    "role": role,
                    "ability": ability,
                    "status": task.status if task else "idle",
                }
            )
        stats = [
            len(agents),
            s.query(Conversation).count(),
            s.query(Job).count(),
            s.query(Call).count(),
        ]
        statuses = {
            k: s.query(Job).filter_by(status=k).count()
            for k in ["done", "running", "queued", "dead"]
        }
        return {
            "stats": stats,
            "statuses": statuses,
            "agents": agents,
            "skills": registry.scan(),
            "mode": model.label(),
        }


@api.put("/skills/{key}")
def toggle(key: str, enabled: bool):
    registry.toggle(key, enabled)
    return registry.scan()


@api.get("/documents")
def documents():
    return [
        {"id": d.id, "name": d.name, "chunks": d.chunks, "created": d.created}
        for d in rows(Document, 500)
    ]


@api.post("/documents")
def upload(file: Annotated[UploadFile, File()]):
    name = Path(file.filename or "").name
    if Path(name).suffix.lower() not in (".md", ".txt") or len(name) > 150:
        raise HTTPException(415, "仅支持 Markdown 或 TXT")
    data = file.file.read(60001)
    if len(data) > 60000 or b"\0" in data:
        raise HTTPException(413, "仅支持 60 KB 以内的文本")
    return {"id": rag.add(redact(name), redact(data.decode("utf-8-sig")))}


@api.delete("/documents/{doc_id}")
def delete(doc_id: str):
    rag.remove(doc_id)
    return {"ok": True}


@api.post("/search")
def search(
    data: Prompt,
    k: int = Query(3, ge=1, le=10),
    mode: Literal["hybrid", "keyword", "vector"] = "hybrid",
):
    return rag.search(redact(data.text), k, mode)


@api.get("/traces")
def traces():
    return rows(Trace)


@api.get("/traces/{tid}")
def detail(tid: str):
    with Session() as s:
        trace = s.get(Trace, tid)
        if not trace:
            raise LookupError
        tasks = s.query(Task).filter_by(trace_id=tid).order_by(Task.created).all()
        return {
            "trace": trace,
            "tasks": [
                {
                    "agent": t.agent,
                    "status": t.status,
                    "ms": t.ms,
                    "result": a.result if (a := s.get(Artifact, t.id)) else {},
                }
                for t in tasks
            ],
            "calls": s.query(Call).filter_by(trace_id=tid).all(),
            "messages": s.query(Message)
            .filter_by(trace_id=tid)
            .order_by(Message.id)
            .all(),
        }


@api.get("/jobs")
def listing():
    return rows(Job)


@api.get("/jobs/{jid}")
def job(jid: str):
    with Session() as s:
        item = s.get(Job, jid)
        if not item:
            raise LookupError
        return item


@api.post("/jobs", status_code=202)
def submit(data: Submission):
    return jobs.enqueue(data.key, data.text)


app.include_router(api)

if Path("../frontend/dist").is_dir():
    app.mount("/", StaticFiles(directory="../frontend/dist", html=True))
