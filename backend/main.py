import os
from typing import Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from rag_pipeline import (
    ask_question,
    clear_all_caches,
    get_pipeline_cache_stats,
)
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
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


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
def chat(request: ChatRequest):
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
