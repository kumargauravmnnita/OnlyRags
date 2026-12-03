from collections import defaultdict, deque
import json
import os
import threading
import time
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from rag_pipeline import (
    ask_question,
    ask_question_stream,
    clear_all_caches,
    get_pipeline_cache_stats,
)
from session_store import SessionStore
from vector_store import get_collection
from sql_engine import DB_PATH


# =====================================================
# 1. CREATE FASTAPI APPLICATION
# =====================================================

app = FastAPI(
    title="OnlyRags API",
    description="Enterprise Investigation Chatbot - RAG Quest 2026",
    version="1.1.0",
)


# =====================================================
# 2. CORS CONFIGURATION
# =====================================================

_default_origins = "http://localhost:5173,http://127.0.0.1:5173"
_allowed_origins = [
    origin.strip()
    for origin in os.getenv("ALLOWED_ORIGINS", _default_origins).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)


class SlidingWindowRateLimiter:
    """Thread-safe per-client sliding-window rate limiter."""

    def __init__(self, max_requests: int = 60, window_seconds: int = 60) -> None:
        self.max_requests = max(1, int(max_requests))
        self.window_seconds = max(1, int(window_seconds))
        self._lock = threading.Lock()
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, client_key: str) -> None:
        now = time.time()
        cutoff = now - self.window_seconds
        with self._lock:
            q = self._hits[client_key]
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= self.max_requests:
                raise HTTPException(
                    status_code=429,
                    detail="Rate limit exceeded. Please wait a moment before sending more requests.",
                )
            q.append(now)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


rate_limiter = SlidingWindowRateLimiter(
    max_requests=int(os.getenv("RATE_LIMIT_MAX_REQUESTS", "60")),
    window_seconds=int(os.getenv("RATE_LIMIT_WINDOW_SECONDS", "60")),
)
session_store = SessionStore()


# =====================================================
# 3. REQUEST & RESPONSE MODELS
# =====================================================

class HistoryMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=4000)


class ChatRequest(BaseModel):
    question: str = Field(
        ...,
        min_length=1,
        max_length=2000,
        description="The user's investigation question",
    )
    history: list[HistoryMessage] = Field(
        default_factory=list,
        max_length=20,
        description="Recent conversation turns for follow-up context",
    )
    use_cache: bool = Field(
        default=True,
        description="Whether to serve or store query cache entries",
    )
    source_types: list[Literal["document", "email", "slack", "log", "database"]] | None = Field(
        default=None,
        description="Optional list of source types to restrict retrieval",
    )


class SourceDetail(BaseModel):
    citation: str
    source_type: str
    title: str
    filename: str | None = None
    content: str


class GroundingSummary(BaseModel):
    verified_claims: int = 0
    total_claims: int = 0
    score_pct: int = 100
    unverified_claims: list[str] = Field(default_factory=list)


class LatencyBreakdown(BaseModel):
    total_ms: float = 0.0
    retrieval_ms: float = 0.0
    sql_ms: float = 0.0
    llm_ms: float = 0.0


class ChatResponse(BaseModel):
    question: str
    answer: str
    citations: list[str]
    sources: list[SourceDetail] = Field(default_factory=list)
    document_results: int
    sql_results: int
    sql_error: str | None = None
    grounding: GroundingSummary | None = None
    cache_status: str = "miss"
    matched_cached_question: str | None = None
    latency_ms: LatencyBreakdown | None = None
    suggested_followups: list[str] = Field(default_factory=list)


# =====================================================
# 4. HOME & HEALTH ENDPOINTS
# =====================================================

@app.get("/")
def home():
    return {
        "message": "OnlyRags Backend is running!",
        "project": "RAG Quest 2026",
    }


@app.get("/health")
def health_check():
    try:
        vector_count = get_collection().count()
    except Exception:
        vector_count = -1

    cache_stats = get_pipeline_cache_stats()

    return {
        "status": "healthy",
        "chroma_vectors": vector_count,
        "sqlite_ready": DB_PATH.is_file(),
        "embedding_cache_entries": cache_stats["embedding_cache"]["l1_entries"],
        "query_cache_entries": cache_stats["query_cache"]["entries"],
    }


@app.get("/api/cache/stats")
def cache_stats():
    return get_pipeline_cache_stats()


@app.post("/api/cache/clear")
def cache_clear(
    target: Literal["all", "query", "embedding"] = Query(default="all"),
):
    return {
        "cleared": target,
        "stats": clear_all_caches(target=target),
    }


# =====================================================
# 5. CHAT ENDPOINT
# =====================================================

@app.post("/api/chat", response_model=ChatResponse)
def chat(request: ChatRequest, raw_request: Request):
    if raw_request is not None and raw_request.client:
        rate_limiter.check(raw_request.client.host)

    question = request.question.strip()

    if not question:
        raise HTTPException(
            status_code=422,
            detail="Question cannot be empty.",
        )

    history = [
        {"role": msg.role, "content": msg.content}
        for msg in request.history[-10:]
    ]

    try:
        result = ask_question(
            question,
            history=history,
            use_cache=request.use_cache,
            source_types=request.source_types,
        )

        return ChatResponse(
            question=result["question"],
            answer=result["answer"],
            citations=result["citations"],
            sources=result.get("sources", []),
            document_results=result["document_results"],
            sql_results=result["sql_results"],
            sql_error=result.get("sql_error"),
            grounding=result.get("grounding"),
            cache_status=result.get("cache_status", "miss"),
            matched_cached_question=result.get("matched_cached_question"),
            latency_ms=result.get("latency_ms"),
            suggested_followups=result.get("suggested_followups", []),
        )

    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error))

    except Exception as error:
        print(f"Chat endpoint error: {type(error).__name__}: {error}")
        err_text = str(error).lower()

        if "429" in err_text or "quota" in err_text or "resource_exhausted" in err_text:
            raise HTTPException(
                status_code=429,
                detail="Gemini API rate limit reached. Please wait a moment and try again.",
            )

        if "503" in err_text or "unavailable" in err_text:
            raise HTTPException(
                status_code=503,
                detail="Gemini service is temporarily unavailable. Please try again shortly.",
            )

        raise HTTPException(
            status_code=502,
            detail="The investigation service could not complete your request. Please try again.",
        )


@app.post("/api/chat/stream")
def chat_stream(request: ChatRequest, raw_request: Request):
    if raw_request is not None and raw_request.client:
        rate_limiter.check(raw_request.client.host)

    question = request.question.strip()
    if not question:
        raise HTTPException(status_code=422, detail="Question cannot be empty.")

    history = [
        {"role": msg.role, "content": msg.content}
        for msg in request.history[-10:]
    ]

    def _event_generator():
        try:
            for event in ask_question_stream(
                question,
                history=history,
                use_cache=request.use_cache,
                source_types=request.source_types,
            ):
                yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
        except Exception as error:
            err_msg = str(error)
            yield f"data: {json.dumps({'type': 'error', 'message': err_msg})}\n\n"

    return StreamingResponse(
        _event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


# =====================================================
# 6. SESSIONS & BOOKMARKS ENDPOINTS
# =====================================================

class SessionPayload(BaseModel):
    session_id: str | None = None
    title: str = Field(default="New Investigation", max_length=120)
    messages: list[dict[str, Any]] = Field(default_factory=list)


class SessionPatchPayload(BaseModel):
    title: str | None = Field(default=None, max_length=120)
    messages: list[dict[str, Any]] | None = None


class BookmarkPayload(BaseModel):
    citation: str = Field(..., min_length=1, max_length=300)
    source_type: str = Field(..., min_length=1, max_length=50)
    title: str = Field(..., min_length=1, max_length=200)
    snippet: str = Field(default="", max_length=500)


@app.get("/api/sessions")
def list_sessions():
    return {"sessions": session_store.list_sessions()}


@app.post("/api/sessions")
def save_session(payload: SessionPayload):
    return session_store.create_session(
        title=payload.title,
        messages=payload.messages,
        session_id=payload.session_id,
    )


@app.get("/api/sessions/{session_id}")
def get_session(session_id: str):
    session = session_store.get_session(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found.")
    return session


@app.patch("/api/sessions/{session_id}")
def update_session(session_id: str, payload: SessionPatchPayload):
    updated = session_store.update_session(
        session_id,
        title=payload.title,
        messages=payload.messages,
    )
    if updated is None:
        raise HTTPException(status_code=404, detail="Session not found.")
    return updated


@app.delete("/api/sessions/{session_id}")
def delete_session(session_id: str):
    deleted = session_store.delete_session(session_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Session not found.")
    return {"deleted": True, "session_id": session_id}


@app.get("/api/bookmarks")
def list_bookmarks():
    return {"bookmarks": session_store.list_bookmarks()}


@app.post("/api/bookmarks")
def toggle_bookmark(payload: BookmarkPayload):
    return session_store.toggle_bookmark(
        citation=payload.citation,
        source_type=payload.source_type,
        title=payload.title,
        snippet=payload.snippet,
    )
