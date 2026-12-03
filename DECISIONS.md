# Architecture & Engineering Decisions (`DECISIONS.md`)

## Architecture Overview

The system uses a decoupled **FastAPI** backend and **React + Tailwind** frontend backed by **SQLAlchemy** (SQLite locally, PostgreSQL in production):

1. **Ingestion (`POST /api/ingest`, `POST /api/ingest/csv`):** Normalizes payloads, rejects missing/non-string `raw_text` with `400 Bad Request`, and computes a SHA-256 `content_hash` before running external APIs.
2. **LLM Extraction (`llm_extractor.py`):** Calls Groq (`openai/gpt-oss-20b`) or Gemini at `temperature=0`, validates against Pydantic (`ExtractedLead`), enforces `null` + `missing_fields`, and falls back to `NEEDS_REVIEW` if extraction fails.
3. **Live Enrichment (`enrichment.py`):** Performs non-blocking DNS/MX verification (`dnspython`), flags free email providers, and runs an HTTPS (with HTTP fallback) check with a 5s timeout to capture status code and `<title>`.
4. **Deterministic Triage & Outbound Delivery (`triage.py`, `webhook.py`):** Hardcoded backend rules assign `REJECTED`, `AUTO_QUALIFIED`, or `NEEDS_REVIEW`. Qualified/approved leads automatically `POST` structured JSON to the configured outbound webhook URL with full attempt/status audit logging and manual retry.

---

## Core Design Decisions

### 1. Batch CSV Concurrency & Rate Limits
Unbounded `asyncio.gather` on 25–50 CSV rows triggers Groq `429` rate limits and exhausts SQLite/DB sessions. The batch processor bounds execution with `asyncio.Semaphore(3)`, opens an isolated `SessionLocal()` per row inside `try/except`, and pairs it with 3-attempt exponential backoff (`1.5s * attempt`) on `429` and `5xx` responses. Each row returns an independent `PROCESSED`, `DUPLICATE`, or `FAILED` result so one malformed row never aborts the batch.

### 2. Deduplication Strategy
Leads are deduplicated on two keys: (a) a whitespace- and case-normalized SHA-256 `content_hash` of `raw_text`, and (b) non-empty `external_id`. Duplicates return the existing `lead_id` with `duplicate_of` populated instead of creating duplicate records or re-calling the LLM. Within concurrent CSV batches, an in-memory `asyncio.Event` map keyed by `content_hash` ensures identical rows in the same file wait for the first row rather than racing.

### 3. LLM Reliability
Raw model output is never trusted. Responses are stripped of markdown code fences, parsed as JSON, and strictly validated with Pydantic (empty strings coerced to `null`, `confidence_score` clamped to `[0.0, 1.0]`, and `missing_fields` recomputed in code). If retries fail due to malformed JSON, multi-object arrays, or provider timeouts, the pipeline logs the error in `pipeline_errors` and routes the lead to `NEEDS_REVIEW` rather than dropping it.

### 4. API Security & Input Hardening
LLM API keys reside exclusively in backend environment variables (`.env` is gitignored). CSV uploads enforce UTF-8 decoding, required header validation (`source`, `raw_text`), and a 5 MB payload cap. To prevent SSRF during live website enrichment and outbound webhook configuration, hostnames are resolved via `socket.getaddrinfo` and blocked if they map to private, loopback, link-local (`169.254.169.254`), or reserved IP ranges.

---

## Real Bug Encountered & Fixed
1. **Groq Model Deprecation (`404`):** During initial live testing, Groq returned `404 Not Found` because `llama-3.3-70b-versatile` had been retired. The pipeline's fallback caught the error without crashing and routed the lead to `NEEDS_REVIEW`; inspecting `pipeline_errors` revealed the `404`, and querying `/openai/v1/models` led to updating the default model to `openai/gpt-oss-20b`.
2. **Intra-Batch CSV Duplicate Race Condition:** Testing `sample_leads.csv` revealed that two identical rows in the same CSV could pass the DB duplicate check simultaneously before either committed. Adding per-hash `asyncio.Event` synchronization eliminated the race.

---

## What I Would Harden Next (With 2 Additional Weeks)
- **Redirect-Level SSRF Protection:** Resolve and validate every `3xx` redirect target IP manually instead of relying on `httpx` automatic redirects.
- **Background Queue & Streaming Progress:** Offload 500+ row CSV batches to Redis + ARQ/Celery workers with Server-Sent Events (SSE) for real-time per-row UI updates.
- **Webhook Security & Provider Failover:** Sign outbound webhook payloads with an HMAC-SHA256 header (`X-Signature`) and implement automatic Groq → Gemini failover when primary LLM quotas are exhausted.
