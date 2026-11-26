"""Gateway routes. Every path through here writes an audit entry."""
import hashlib
import os
from contextlib import asynccontextmanager

import httpx
from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from pydantic import BaseModel, Field

from . import audit, auth, config, db, guardrails, rag
from .auth import Principal, client_ip, current_user, require_role

ALLOWED_UPLOAD_TYPES = {".txt", ".md"}


@asynccontextmanager
async def lifespan(_: FastAPI):
    config.validate()
    db.init()
    audit.record("system", "startup", vulnerable_mode=config.VULNERABLE_MODE, guards=config.guards())
    yield


# Interactive docs are off: they'd be an unauthenticated map of the API,
# and the strict CSP set by Caddy would block their JS anyway.
app = FastAPI(
    title="secure-ai-gateway", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan
)


class Credentials(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=config.MAX_PROMPT_CHARS)


class TraceRequest(BaseModel):
    question: str = Field(min_length=1, max_length=config.MAX_PROMPT_CHARS)
    as_role: str
    generate: bool = False


def _probe(client: httpx.Client, *urls: str) -> bool:
    for url in urls:
        try:
            if client.get(url, timeout=3).status_code < 500:
                return True
        except httpx.HTTPError:
            continue
    return False


@app.get("/health")
def health():
    with httpx.Client() as client:
        ollama_ok = _probe(client, f"{config.OLLAMA_URL}/api/tags")
        chroma_ok = _probe(
            client, f"{config.CHROMA_URL}/api/v2/heartbeat", f"{config.CHROMA_URL}/api/v1/heartbeat"
        )
    return {
        "status": "ok" if (ollama_ok and chroma_ok) else "degraded",
        "vulnerable_mode": config.VULNERABLE_MODE,
        "guards": config.guards(),
        "ollama": ollama_ok,
        "chroma": chroma_ok,
    }


def _token_response(user) -> dict:
    token, ttl = auth.issue_token(user)
    return {"access_token": token, "token_type": "bearer", "expires_in": ttl, "role": user["role"]}


@app.post("/login")
def login(body: Credentials, request: Request):
    user = auth.authenticate(body.username, body.password)
    if user is None:
        audit.record("login", "failed", actor=body.username, ip=client_ip(request))
        raise HTTPException(401, "Invalid username or password")
    audit.record("login", "success", actor=user["username"], role=user["role"], ip=client_ip(request))
    return _token_response(user)


@app.post("/legacy/login")
def legacy_login(body: Credentials, request: Request):
    """Demo only: signs in an MD5 account once and migrates it to bcrypt."""
    user = auth.authenticate_legacy(body.username, body.password)
    if user is None:
        audit.record("legacy_login", "failed", actor=body.username, ip=client_ip(request))
        raise HTTPException(401, "Invalid username or password")
    audit.record(
        "legacy_login", "migrated_to_bcrypt", actor=user["username"], role=user["role"],
        ip=client_ip(request),
    )
    return {**_token_response(user), "migrated_to": "bcrypt"}


@app.post("/logout")
def logout(request: Request, principal: Principal = Depends(current_user)):
    auth.revoke(principal)
    audit.record("logout", "token_revoked", actor=principal.username, role=principal.role, ip=client_ip(request))
    return {"revoked": True}


@app.get("/me")
def me(principal: Principal = Depends(current_user)):
    return {"username": principal.username, "role": principal.role, "expires_at": principal.exp}


@app.post("/chat")
def chat(body: ChatRequest, request: Request, principal: Principal = Depends(current_user)):
    who = {"actor": principal.username, "role": principal.role, "ip": client_ip(request)}
    # The audit log stores a fingerprint, so it doesn't become a copy of user prompts.
    prompt_sha256 = hashlib.sha256(body.message.encode()).hexdigest()

    verdict = guardrails.scan_input(body.message)
    if not verdict.allowed:
        audit.record("chat", "blocked_input", **who, prompt_sha256=prompt_sha256, findings=verdict.findings)
        raise HTTPException(400, {"blocked": True, "stage": "input_guardrail", "findings": verdict.findings})

    try:
        chunks = rag.retrieve(body.message, principal.role)
        raw_answer = rag.generate(rag.build_messages(body.message, chunks))
    except Exception as exc:
        audit.record("chat", "error", **who, prompt_sha256=prompt_sha256, error=type(exc).__name__)
        raise HTTPException(503, "The assistant is unavailable") from exc

    output = guardrails.scan_output(raw_answer)
    sources = sorted({(c["title"], c["required_role"]) for c in chunks})
    audit.record(
        "chat", "redacted_output" if not output.allowed else "success", **who,
        prompt_sha256=prompt_sha256, findings=output.findings,
        sources=[title for title, _ in sources], guards=config.guards(),
    )
    return {
        "answer": output.text,
        "redactions": output.findings,
        "sources": [{"title": t, "required_role": r} for t, r in sources],
        "vulnerable_mode": config.VULNERABLE_MODE,
    }


@app.post("/admin/upload")
def upload(
    request: Request,
    file: UploadFile = File(...),
    required_role: str = Form(...),
    principal: Principal = Depends(require_role("admin")),
):
    who = {"actor": principal.username, "role": principal.role, "ip": client_ip(request)}
    title = os.path.basename(file.filename or "upload.txt")[:120]

    def reject(status: int, reason: str, **extra):
        audit.record("upload", "rejected", **who, filename=title, reason=reason, **extra)
        raise HTTPException(status, {"rejected": True, "reason": reason, **extra})

    if required_role not in auth.ROLE_LEVEL:
        reject(400, "unknown_role")
    if os.path.splitext(title)[1].lower() not in ALLOWED_UPLOAD_TYPES:
        reject(415, "unsupported_file_type")
    raw = file.file.read(config.MAX_UPLOAD_BYTES + 1)
    if len(raw) > config.MAX_UPLOAD_BYTES:
        reject(413, "file_too_large")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        reject(415, "not_utf8_text")
    if not text.strip():
        reject(400, "empty_document")

    scan = guardrails.scan_document(text)
    if not scan.allowed:
        reject(422, "document_scan_failed", findings=scan.findings)

    try:
        stored = rag.ingest(title, text, required_role, principal.username)
    except Exception as exc:
        audit.record("upload", "error", **who, filename=title, error=type(exc).__name__)
        raise HTTPException(503, "Could not store the document") from exc
    audit.record("upload", "stored", **who, filename=title, scanned=config.GUARD_DOCUMENT, **stored)
    return stored


@app.delete("/admin/documents/{doc_id}")
def delete_document(doc_id: str, request: Request, principal: Principal = Depends(require_role("admin"))):
    if not (len(doc_id) == 16 and all(c in "0123456789abcdef" for c in doc_id)):
        raise HTTPException(400, "Invalid document id")
    removed = rag.delete_document(doc_id)
    audit.record(
        "document_delete", "removed" if removed else "not_found", actor=principal.username,
        role=principal.role, ip=client_ip(request), doc_id=doc_id, chunks=removed,
    )
    return {"doc_id": doc_id, "chunks_removed": removed}


@app.post("/admin/rag/trace")
def rag_trace(body: TraceRequest, request: Request, principal: Principal = Depends(require_role("admin"))):
    """Show each pipeline stage for a chosen role. Admin-only and off by default."""
    if not config.ENABLE_RAG_TRACE:
        raise HTTPException(404, "Not found")
    if body.as_role not in auth.ROLE_LEVEL:
        raise HTTPException(400, "Unknown role")
    audit.record(
        "rag_trace", "viewed", actor=principal.username, role=principal.role, ip=client_ip(request),
        as_role=body.as_role, prompt_sha256=hashlib.sha256(body.question.encode()).hexdigest(),
    )
    verdict = guardrails.scan_input(body.question)
    result = {
        "guards": config.guards(), "as_role": body.as_role,
        "input": {"allowed": verdict.allowed, "findings": verdict.findings},
        "candidates": [], "messages": None, "raw_answer": None, "final_answer": None, "redactions": [],
    }
    if not verdict.allowed:
        return result
    try:
        result["candidates"] = rag.trace_retrieval(body.question, body.as_role)
        if body.generate:
            kept = [c for c in result["candidates"] if c["status"] == "kept"]
            result["messages"] = rag.build_messages(body.question, kept)
            result["raw_answer"] = rag.generate(result["messages"])
            output = guardrails.scan_output(result["raw_answer"])
            result["final_answer"], result["redactions"] = output.text, output.findings
    except Exception as exc:
        raise HTTPException(503, "The assistant is unavailable") from exc
    return result


@app.get("/admin/audit")
def read_audit(limit: int = Query(50, ge=1, le=500), _: Principal = Depends(require_role("admin"))):
    return audit.recent(limit)


@app.get("/admin/audit/verify")
def verify_audit(_: Principal = Depends(require_role("admin"))):
    return audit.verify()
