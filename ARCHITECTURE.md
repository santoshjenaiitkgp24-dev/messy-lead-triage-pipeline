# Architecture & Engineering Log — Messy Lead Intake & Triage Pipeline

## 1. High-Level Pipeline Flow

```
  [Single Form / Webhook] ──► POST /api/ingest ──┐
                                                 ├──► Deduplication (content_hash + external_id)
  [Bulk CSV Upload] ────────► POST /api/ingest/csv ┘         │
                                                             ▼
                                               LLM Extraction (Groq / Gemini)
                                               • 3-attempt retry w/ backoff (429/5xx)
                                               • Strict Pydantic validation (no hallucination)
                                               • Fallback to NEEDS_REVIEW on failure
                                                             │
                                                             ▼
                                               Live External Enrichment
                                               • DNS/MX lookup (dnspython)
                                               • Free-email provider check
                                               • Live HTTPS/HTTP check (5s timeout, <title>)
                                               • SSRF guard (blocks private/loopback/metadata IPs)
                                                             │
                                                             ▼
                                               Deterministic Triage (Backend Rules)
                                               • REJECTED | AUTO_QUALIFIED | NEEDS_REVIEW
                                                             │
                                                             ▼
                                               Persistence (SQLAlchemy: SQLite / PostgreSQL)
                                                             │
                                         ┌───────────────────┴───────────────────┐
                                         ▼                                       ▼
                              AUTO_QUALIFIED / APPROVED                    NEEDS_REVIEW
                              • Auto-POST Outbound Webhook                 • Human Review Queue
                              • Log status + manual Retry                  • Edit fields / Approve / Reject
```

## 2. Implemented Backend Components (`backend/app/`)

| Module | Responsibility |
| :--- | :--- |
| `main.py` | FastAPI app, CORS, `/health`, `/api/stats`, `/api/ingest`, `/api/ingest/csv`, `/api/leads`, `/api/leads/export`, `/api/leads/{id}` (`GET`/`PATCH`), `/api/leads/{id}/retry-webhook`, `/api/settings/webhook` (`GET`/`PUT`). |
| `config.py` | `pydantic-settings` config loading `.env` (`LLM_PROVIDER`, `GROQ_API_KEY`, `GEMINI_API_KEY`, `DATABASE_URL`, timeouts, concurrency). |
| `database.py` & `models.py` | SQLAlchemy `Lead` (raw input, `content_hash`, `external_id`, `extracted` JSON, `enrichment` JSON, `pipeline_errors`, webhook audit fields) and `AppSetting` (runtime webhook URL). |
| `schemas.py` | Strict Pydantic models (`ExtractedLead`, `EnrichmentResult`, `IngestResponse`, `LeadDetail`, `CsvUploadResponse`) normalizing empty strings to `null` and clamping `confidence_score` to `[0.0, 1.0]`. |
| `services/llm_extractor.py` | Calls Groq (`openai/gpt-oss-20b`) or Gemini (`gemini-2.5-flash`), strips markdown fences, retries up to 3 times with backoff on `429`/`5xx`, and recomputes `missing_fields`. |
| `services/enrichment.py` | Runs non-blocking DNS MX checks (`asyncio.to_thread`), flags free email domains, performs live HTTPS (with HTTP fallback on `ConnectError`) website checks, and blocks unsafe private/loopback/metadata IPs. |
| `services/triage.py` | Deterministic `if/else` routing logic (never delegated to the LLM). |
| `services/pipeline.py` | Shared `process_single_lead` pipeline + bounded-concurrency (`asyncio.Semaphore(3)`) CSV batch processor with per-row error isolation and isolated DB sessions. |
| `services/webhook.py` | SSRF-validated outbound webhook delivery, attempt counter, HTTP status/error logging, and manual retry. |

## 3. Improvements & Real Bug Log

- **Real Bug Caught & Fixed:** Initial live Groq test returned `404 Not Found` because `llama-3.3-70b-versatile` was retired. The pipeline's fallback caught the error without crashing and routed the lead to `NEEDS_REVIEW`. Updated default `groq_model` to `openai/gpt-oss-20b` and verified live extraction.
- **Rate-Limit & Batch Resilience:** Added exponential backoff on `429`/`5xx` in `llm_extractor.py` and bounded CSV concurrency (`Semaphore(3)`) with per-row `SessionLocal()` isolation.
- **Input & Security Hardening:** Enforced `400 Bad Request` on missing/empty/non-string `raw_text`, 5 MB CSV upload limit, UTF-8 BOM support, and SSRF IP checks on both website enrichment and outbound webhook configuration.
- **Test Coverage:** 21/21 automated tests passing across `test_day1.py`, `test_day2.py`, `test_hardening.py`, and `test_edge_cases.py` using an isolated `test_leads.db`.

## 4. Alignment With Final Architecture (Remaining Work)

1. **Optional Backend Polish (Morning):**
   - Discord/Slack payload formatting in `webhook.py` when targeting `discord.com/api/webhooks` or `hooks.slack.com`.
   - Disable/validate HTTP redirects in `enrichment.py` to prevent redirect-based SSRF.
   - Add a ready-to-upload `sample_leads.csv` for evaluators.
2. **Day 3 — React + Tailwind Frontend (`frontend/`):**
   - Open-access dashboard (no login), single-lead form + sample presets, bulk CSV upload w/ per-row status, filter tabs, `NEEDS_REVIEW` editor + Approve/Reject, execution trace drawer, webhook settings, CSV export.
3. **Day 4 — Deployment & Final Docs:**
   - Deploy FastAPI to Render + PostgreSQL on Neon/Supabase (`DATABASE_URL`) + React to Vercel.
   - Finalize `README.md` (with live `curl` command) and 1-page `DECISIONS.md`.
