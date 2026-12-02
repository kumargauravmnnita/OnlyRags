from fastapi import FastAPI

# Create our FastAPI application
app = FastAPI(
    title="OnlyRags API",
    description="Enterprise Investigation Chatbot - RAG Quest 2026",
    version="1.0.0"
)


# First API endpoint
@app.get("/")
def home():
    return {
        "message": "OnlyRags Backend is running!",
        "project": "RAG Quest 2026"
    }


# Check whether our backend is healthy
@app.get("/health")
def health_check():
    return {
        "status": "healthy"
    }
