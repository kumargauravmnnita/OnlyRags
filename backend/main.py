
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from rag_pipeline import ask_question


# =====================================================
# 1. CREATE FASTAPI APPLICATION
# =====================================================

app = FastAPI(
    title="OnlyRags API",
    description="Enterprise Investigation Chatbot - RAG Quest 2026",
    version="1.0.0"
)


# =====================================================
# 2. CORS CONFIGURATION
# =====================================================

# Allows our future React frontend to communicate
# with this backend during local development.

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)


# =====================================================
# 3. REQUEST MODEL
# =====================================================

class ChatRequest(BaseModel):
    question: str = Field(
        ...,
        min_length=1,
        max_length=2000,
        description="The user's investigation question"
    )


# =====================================================
# 4. RESPONSE MODEL
# =====================================================

class ChatResponse(BaseModel):
    question: str
    answer: str
    citations: list[str]
    document_results: int
    sql_results: int
    sql_error: str | None = None


# =====================================================
# 5. HOME ENDPOINT
# =====================================================

@app.get("/")
def home():
    return {
        "message": "OnlyRags Backend is running!",
        "project": "RAG Quest 2026"
    }


# =====================================================
# 6. HEALTH CHECK
# =====================================================

@app.get("/health")
def health_check():
    return {
        "status": "healthy"
    }


# =====================================================
# 7. CHAT ENDPOINT
# =====================================================

@app.post(
    "/api/chat",
    response_model=ChatResponse
)
def chat(request: ChatRequest):
    """
    Receive a question from the frontend,
    run the RAG pipeline and return the answer.
    """

    question = request.question.strip()

    if not question:
        raise HTTPException(
            status_code=422,
            detail="Question cannot be empty."
        )

    try:

        # Connect to our complete RAG pipeline
        result = ask_question(question)

        # Return answer and source information
        return ChatResponse(
            question=result["question"],
            answer=result["answer"],
            citations=result["citations"],
            document_results=result["document_results"],
            sql_results=result["sql_results"],
            sql_error=result.get("sql_error")
        )

    except Exception as error:

        # Print the actual error in the backend terminal
        print(
            f"Chat endpoint error: {type(error).__name__}: {error}"
        )

        raise HTTPException(
            status_code=502,
            detail=(
                "The investigation service could not "
                "complete your request. Please try again."
            )
        )
