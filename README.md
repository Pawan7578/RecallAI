# RecallAI — AI-Powered Multilingual Audio Intelligence

Upload recordings → transcribe with **Gemini** (timestamps + language detection) → chunk → embed with **multilingual Sentence Transformers** → store in **ChromaDB** → ask questions through a **LangChain** retriever and get answers with **clickable timestamp citations**. Also generates summaries, quizzes and meeting/lecture reports, and ships a **RAGAS** evaluation pipeline.

## Architecture

```
React (Vite/TS/Tailwind) ──/api──► FastAPI ──► PostgreSQL (transcript records, status, cached outputs)
                                     │
                                     ├─► Gemini API: transcription (Files API) + answers/summary/quiz/report
                                     └─► LangChain ─► ChromaDB (persistent, cosine) ◄─ HF Sentence Transformers (multilingual-e5)
```
Ingest runs as a background task: `uploaded → transcribing → chunking → embedding → ready` (or `failed`, with a Retry button).
Q&A: retrieve top-k → drop chunks under the relevance threshold → if nothing is left, return *"I couldn't find this information in the available sources."* **without calling the LLM** → otherwise answer only from numbered excerpts and return timestamped citations.

## Stack
FastAPI · SQLAlchemy · Pydantic · PostgreSQL · ChromaDB · LangChain (`langchain-chroma`) · sentence-transformers (`intfloat/multilingual-e5-base`) · google-genai · RAGAS · Pytest · React + TypeScript + Vite · Tailwind CSS · Docker Compose

## Folder structure
```
recallai/
├── docker-compose.yml  .env.example  .gitignore  README.md
├── backend/
│   ├── app/
│   │   ├── main.py config.py database.py models.py schemas.py errors.py
│   │   ├── api/routes.py                 # REST endpoints
│   │   └── services/                     # transcription, chunking, vectorstore (embeddings+Chroma),
│   │                                     # rag, features (summary/quiz/report), ingest, llm, eval_report
│   ├── evaluation/                       # build_dataset.py, run_eval.py (RAGAS), compare.py
│   ├── tests/                            # pytest suite (offline, fake embeddings + mocked Gemini)
│   ├── requirements*.txt  Dockerfile  pytest.ini
└── frontend/                             # Vite app: pages/ (Dashboard, Upload, Transcripts, Ask, Summary, Quiz, Reports, Evaluation, Settings)
```

## Prerequisites
Docker Desktop (recommended) **or** Python 3.11+, Node 20+, and PostgreSQL. A Gemini API key: https://aistudio.google.com/apikey

## Configure
```powershell
copy .env.example .env      # Windows (use cp on macOS/Linux)
# edit .env: set GEMINI_API_KEY and change POSTGRES_PASSWORD (keep DATABASE_URL's password in sync)
```
Never commit `.env`; the key is only ever read by the backend.

## Run with Docker Compose
```powershell
docker compose up --build
```
App: http://localhost:3000 · API docs (Swagger): http://localhost:8000/docs · Health: http://localhost:8000/health.
The first transcript triggers a one-time download of the embedding model (~1.1 GB, cached in the `hf_cache` volume). Data persists in the `pgdata` and `recallai_data` volumes.

## Run without Docker (Windows PowerShell)
```powershell
docker compose up -d db                      # or install PostgreSQL / use DATABASE_URL=sqlite:///./recallai.db
cd backend
python -m venv .venv ; .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# second terminal
cd frontend
npm install
npm run dev                                   # http://localhost:5173 (proxies /api to :8000)
```
If `chromadb` fails to install on Windows, install the "Microsoft C++ Build Tools" and retry.

## Tests
```powershell
cd backend
pip install -r requirements-dev.txt
pytest -q
```
Tests are offline: they use deterministic fake embeddings and mocked Gemini calls, covering chunking, timestamp metadata, vector store (filters, no re-embedding, deletion), RAG fallback/citations and every API endpoint.
They do **not** validate real Gemini output quality or real embedding-model behaviour.

## RAG evaluation (RAGAS)
```powershell
cd backend
pip install -r requirements-eval.txt
# 1) upload several recordings (≥ 30 usable chunks in total) and wait until they are "ready"
python -m evaluation.build_dataset --samples 30     # LLM-drafts 30 Q / ground-truth pairs from YOUR transcripts → review them manually
# 2) baseline (chunk 400) vs modified (chunk 200): the ONLY variable that changes is chunk size
python -m evaluation.run_eval --baseline-chunk 400 --modified-chunk 200
```
In Docker: `docker compose exec backend python -m evaluation.build_dataset` (eval deps are installed in the image).
Measures faithfulness, answer relevancy, context precision and context recall using Gemini as judge; results are written to `EVAL_DIR/results/*.json` and shown on the **Evaluation** page. Until you run it, the page shows **"pending"** — no numbers are hardcoded. Ground truths are LLM-drafted, so scores are indicative, not a benchmark.

## API reference (Swagger at `/docs`)
| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Liveness + DB check |
| POST | `/api/v1/ingest` | Upload audio (multipart `file`) → 202 + transcript id |
| GET | `/api/v1/transcripts` · `/{id}` | List / detail with timestamped segments |
| GET | `/api/v1/transcripts/{id}/audio` | Stream original audio |
| POST | `/api/v1/transcripts/{id}/retry` | Re-run a failed transcript |
| DELETE | `/api/v1/transcripts/{id}` | Delete record, file and vectors |
| POST | `/api/v1/ask` | `{question, transcript_ids?, top_k?, threshold?}` → grounded answer + citations |
| POST | `/api/v1/search` | Semantic search (optionally per recording) |
| POST | `/api/v1/summarize` · `/quiz` · `/report` | AI features (summaries/reports are cached; `refresh: true` regenerates) |
| GET | `/api/v1/evaluation` · `/settings` | Measured RAGAS results (or `pending`) / non-secret config |

Errors share one shape: `{"error": {"code": "...", "message": "..."}}`.

## Known limitations
- **Not yet validated against live services in development**: Gemini transcription/answers and the RAGAS run need your API key; the integrations follow the official SDKs but real-world output quality and timestamp accuracy are untested. Gemini timestamps can drift on long audio.
- Very long recordings (multi-hour) may exceed Gemini's output limit for a single transcription call; split the audio first.
- `RELEVANCE_THRESHOLD=0.75` is a starting point for E5 embeddings (scores are compressed to ~0.7–1.0). Tune it with the evaluation pipeline.
- Background jobs run in-process (no queue); a server restart mid-processing leaves the record in an intermediate state — use Retry only for `failed` ones or delete and re-upload.
- Tables are created at startup (no migrations). No authentication: run locally or behind your own auth.
- Token counts are estimated heuristically, not with a real tokenizer.
