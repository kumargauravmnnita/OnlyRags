# OnlyRags — Enterprise Investigation Assistant

OnlyRags is an evidence-backed enterprise investigation chatbot built for **RAG Quest 2026**. It unifies structured SQLite database lookups with semantic + keyword hybrid search across PDFs, DOCX documents, emails, email attachments, Slack threads, CSVs, JSONL audit logs, and system logs — returning grounded answers with clickable, inspectable citations.

---

## Architecture

```mermaid
flowchart LR
    U[React Frontend] -->|POST /api/chat + history| API[FastAPI Backend]
    API --> RAG[RAG Pipeline]
    RAG -->|Hybrid Search + Expansion| CHROMA[(ChromaDB Vector Index)]
    RAG -->|Read-Only SQL Planner| SQL[(SQLite mwi_enterprise.db)]
    RAG -->|Grounded Synthesis + Citations| GEMINI[Google Gemini API]
    GEMINI -->|Cited Answer + Evidence| API
    API -->|Answer + Clickable Sources| U
```

### Key Capabilities
- **Pure-Python Document Ingestion**: Extracts all 20 PDFs (`pypdf`), all 5 DOCX files (`zipfile` + `xml.etree.ElementTree`, zero native `lxml` DLL dependency), TXT/Markdown, Emails + attachments, Slack messages/channels/users, JSONL cloud ACL audits, CSV payment/gifting logs, and `.log` files (**49,095** records, **0** missing citations).
- **Hybrid Search & Contextual Expansion**: Combines ChromaDB semantic search (`all-MiniLM-L6-v2`) with exact entity-ID lookup (`CR-*`, `EMP-*`, `PAY-*`, `TXN-*`, etc.), relevance reranking, multi-document expansion, email thread retrieval, Slack thread context, and surrounding log line investigation.
- **Read-Only SQLite Query Engine**: Uses `?mode=ro`, `PRAGMA query_only = ON`, parameterized queries, and strict `SELECT`/`WITH` validation with primary-key citation aliases (`cite_<table>`).
- **Conversation Memory**: Sends recent turns from the frontend to resolve follow-up questions (e.g., *"Who approved it?"*).
- **Interactive Evidence Panel & Entity Timeline**: Click any inline `[SQL: ...]`, `[DOC: ...]`, `[EMAIL: ...]`, `[SLACK: ...]`, or `[LOG: ...]` citation to inspect the original source record, bookmark it, or switch to the **Timeline & Entities** tab for a chronological event view.
- **Multi-Tier Caching & Telemetry**: L1 in-memory LRU + L2 SQLite embedding cache, exact + entity-guarded semantic query cache, SQL-plan cache, SQLite schema cache, per-stage latency breakdown, and a live Cache Inspector in the UI.
- **SSE Streaming, Parallel Retrieval & Scope Filters**: Streams retrieval status and Gemini tokens via `/api/chat/stream`, runs ChromaDB + SQL retrieval concurrently, and supports source-type scope filtering (`database`, `document`, `email`, `slack`, `log`) with sliding-window rate limiting.
- **Persistent Sessions & Bookmarks**: Saves multi-turn investigation sessions and bookmarked citations in SQLite via `/api/sessions` and `/api/bookmarks`.

---

## Project Structure

```text
OnlyRags/
├── backend/
│   ├── main.py                # FastAPI server (/health, /api/chat, /api/chat/stream, /api/cache/*, /api/sessions, /api/bookmarks)
│   ├── rag_pipeline.py        # Parallel hybrid retrieval, SQL routing, streaming, citation extraction
│   ├── embedding_cache.py     # L1 LRU + L2 SQLite embedding cache wrapper for ChromaDB
│   ├── query_cache.py         # Exact + entity-guarded semantic query cache & SQL-plan cache
│   ├── session_store.py       # SQLite persistence for investigation sessions & bookmarks
│   ├── llm_client.py          # Gemini client with streaming & 429/503 exponential backoff retry
│   ├── sql_engine.py          # Strictly read-only SQLite query engine + schema cache
│   ├── vector_store.py        # Persistent ChromaDB upsert, cached embeddings & search
│   ├── build_index.py         # Full dataset ingestion + chunking + ChromaDB indexing
│   ├── ingestion.py           # Unified dataset loader orchestrator
│   ├── docx_loader.py         # Pure-Python DOCX loader (zipfile + ElementTree)
│   ├── document_loader.py     # PDF loader (pypdf)
│   ├── email_loader.py        # Email JSON loader
│   ├── attachment_loader.py   # Email attachment loader
│   ├── slack_loader.py        # Slack messages/channels/users loader
│   ├── jsonl_loader.py        # JSONL audit log loader
│   ├── csv_loader.py          # CSV log loader
│   ├── log_loader.py          # .log line-by-line parser
│   ├── text_loader.py         # .txt / .md loader
│   ├── chunker.py             # Character-based text chunker (1800 chars, 250 overlap)
│   ├── evaluate_rag.py        # Unit, security, vector search & E2E RAG evaluation
│   ├── test_caching.py        # Unit & endpoint tests for embedding/query/schema caches
│   ├── test_features.py       # Unit tests for SQL-plan cache, rate limiter, SSE & sessions
│   └── requirements.txt       # Python dependencies
├── frontend/
│   ├── src/App.jsx            # React chat, SSE streaming, cache inspector & sessions UI
│   ├── src/EntityTimeline.jsx # Chronological evidence timeline & entity extraction view
│   ├── src/App.css            # Styling & responsive layout
│   └── package.json           # Frontend dependencies
├── .env.example               # Environment variable template
└── .gitignore
```

---

## Setup & Running Locally

### 1. Environment Variables
Copy `.env.example` to `.env` in the `OnlyRags/` root and set your Gemini API key:
```bash
cp .env.example .env
```
```env
GEMINI_API_KEY=your_gemini_api_key_here
# Optional:
# GEMINI_MODEL=gemini-3.5-flash-lite
# ALLOWED_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
# CACHE_DB_PATH=OnlyRags/.cache/cache.db
# EMBEDDING_CACHE_MAX_SIZE=4096
# QUERY_CACHE_MAX_SIZE=256
# QUERY_CACHE_TTL_SECONDS=3600
# QUERY_CACHE_SEMANTIC_THRESHOLD=0.96
# RATE_LIMIT_MAX_REQUESTS=60
# RATE_LIMIT_WINDOW_SECONDS=60
```

### 2. One-Command Quick Start (Windows PowerShell)
```powershell
.\OnlyRags\start.ps1
```
This launches both the FastAPI backend (`http://127.0.0.1:8000`) and the React frontend (`http://localhost:5173`).

### 3. Backend Setup (Manual)
Ensure `mwi_dataset/` is located beside `OnlyRags/` (or set `MWI_DATASET_DIR=/path/to/mwi_dataset`).

```bash
pip install -r OnlyRags/backend/requirements.txt
```

Build the persistent ChromaDB vector index (idempotent `upsert`):
```bash
python OnlyRags/backend/build_index.py
```

Start the FastAPI server:
```bash
uvicorn main:app --app-dir OnlyRags/backend --host 127.0.0.1 --port 8000 --reload
```

### 4. Frontend Setup
```bash
cd OnlyRags/frontend
npm install
npm run dev
```
Open `http://localhost:5173` in your browser.

---

## Citation Format

Every factual claim is grounded with exact source references:
- **Database**: `[SQL: payouts:PAY-8801]`
- **PDF Document**: `[DOC: Cloud_Configuration_Standard.pdf#p1]`
- **DOCX Document**: `[DOC: Creator_Onboarding_Checklist.docx#paragraph-2]` or `#table-1-row-3`
- **Email**: `[EMAIL: EML-0042]`
- **Slack**: `[SLACK: MSG-0194]`
- **Logs / CSV / JSONL**: `[LOG: auth_access.log:154]`

---

## Demo Investigation Questions

| Scenario | Sample Question | Sources Correlated |
|---|---|---|
| **Payout Exception Audit** | *Which creator received a major Q3 payout despite failing mandatory onboarding requirements? How much was paid, and who approved it?* | SQLite (`creators`, `payouts`), PDF Policy, Emails, Slack |
| **Cloud Storage Exposure** | *Which cloud storage bucket caused the PII and SDK exposure? What files were inside it, and which security standard did it violate?* | PDF Policy, Emails, Slack, `cloud_acl_audit.json` |
| **DMCA Repeat-Infringer Audit** | *What is MWI's policy for handling creators who receive multiple DMCA copyright strikes, and which creators currently have unresolved strikes in the database?* | PDF SOP, SQLite (`dmca_strikes`, `creators`), Emails |
| **Follow-Up Memory** | *Turn 1: What was the gross and net payout for creator CR-208? → Turn 2: Who approved it?* | Conversation History + SQLite + Emails |
| **Hallucination Guard** | *What was MWI's office lunch budget for Antarctica in 2030?* | Abstains cleanly with insufficient-evidence notice |

---

## Grounding & Citation Verification

Every response runs through a two-layer grounding check:
1. **Citation Canonicalization**: Only citations present in the retrieved SQL/ChromaDB evidence pool are surfaced (with automatic leading-zero normalization like `EM-018` → `EM-0018`).
2. **Claim-Level Verification**: `verify_grounding` cross-checks entity IDs, IPs, S3 URIs, and numeric amounts in the generated answer against the retrieved evidence and surfaces a **Verified Grounding** score badge in the UI.

---

## Evaluation & Testing

Run the unit, security, vector search, and end-to-end RAG evaluation suite:
```bash
python OnlyRags/backend/evaluate_rag.py
python OnlyRags/backend/test_caching.py
python OnlyRags/backend/test_features.py
```

---

## Deployment Notes

- **Frontend (Vercel)**: Set `VITE_API_URL` to your deployed backend URL and run `npm run build` in `OnlyRags/frontend`.
- **Backend (Render / Railway / VM)**:
  - Mount persistent storage for `chroma_db/` and `mwi_dataset/`.
  - Set `GEMINI_API_KEY`, `ALLOWED_ORIGINS` (your Vercel URL), and `MWI_DATASET_DIR`.
  - Start with `uvicorn main:app --app-dir backend --host 0.0.0.0 --port $PORT`.

## Known Limitations
- Citation verification checks that every cited reference exists in the retrieved evidence pool, but does not run a separate entailment model on each sentence.
- Deployment requires transferring or rebuilding `chroma_db/` and `mwi_enterprise.db` on the backend host because dataset and vector store files are excluded from Git.
