# Messy Lead Intake & Triage Pipeline

An open-access, full-stack B2B lead intake, extraction, live verification, and deterministic triage pipeline built with **FastAPI**, **React + Tailwind CSS**, **SQLAlchemy** (SQLite / PostgreSQL), and **Groq / Gemini** LLMs.

- **Live Dashboard:** https://messy-lead-triage-pipeline.vercel.app/
- **Live API:** https://messy-lead-triage-pipeline.onrender.com

## Features

- **Multi-Channel Ingestion:**
  - Single-lead web form with 3 clickable sample presets (`Messy B2B Lead`, `Incomplete / Free Email`, `Spam Input`).
  - Bulk CSV upload (`source`, `raw_text`, optional `external_id`) with header validation, bounded concurrency (`Semaphore(3)`), duplicate detection, and per-row error isolation.
  - Public webhook endpoint (`POST /api/ingest`) returning `400 Bad Request` on invalid/empty `raw_text`.
- **Strict LLM Extraction & Validation:** Pydantic-validated JSON extraction with markdown-fence stripping, `null` + `missing_fields` enforcement (no hallucination), exponential backoff on `429`/`5xx`, and safe fallback to `NEEDS_REVIEW`.
- **Live External Enrichment:** Real DNS/MX record verification (`dnspython`), free-email provider flagging, live HTTPS/HTTP company website checks (5s timeout, `<title>` capture), and SSRF IP protection.
- **Deterministic Triage & Human Review Queue:** Backend rule engine classifying leads into `AUTO_QUALIFIED`, `NEEDS_REVIEW`, or `REJECTED`, plus a filterable dashboard, field editor, **Approve / Reject**, full **Execution Trace** drawer, **Export to CSV**, and configurable **Outbound Webhook** (`webhook.site`, Discord, Slack) with manual **Retry**.
- **Open Access:** No login or signup screen—both the dashboard and `POST /api/ingest` work immediately.

## Tech Stack

- **Backend:** Python 3.11, FastAPI, SQLAlchemy, Pydantic v2, `httpx`, `dnspython`, `beautifulsoup4`
- **Frontend:** React 19, Vite, Tailwind CSS v4, Lucide Icons
- **LLM:** Groq (`openai/gpt-oss-20b`) or Google Gemini (`gemini-2.5-flash`)
- **Database:** PostgreSQL (production) / SQLite (local dev)

## Public Webhook `curl` Example

```bash
curl -X POST "https://messy-lead-triage-pipeline.onrender.com/api/ingest" \
  -H "Content-Type: application/json" \
  -d '{
    "source": "email",
    "raw_text": "Hey team, I'\''m Rohan from Stripe (rohan@stripe.com). Looking to automate our invoice processing ASAP. Budget around $8k, need something live next month."
  }'
```

## API Endpoints

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/health` | Health check |
| `GET` | `/api/stats` | Lead counts grouped by triage status |
| `POST` | `/api/ingest` | Public single-lead ingestion webhook |
| `POST` | `/api/ingest/csv` | Bulk CSV upload with per-row status |
| `GET` | `/api/leads` | List leads (optional `?status=` filter) |
| `GET` | `/api/leads/export` | Export active filtered view to CSV |
| `GET` | `/api/leads/{lead_id}` | Full lead execution trace & audit log |
| `PATCH` | `/api/leads/{lead_id}` | Edit extracted fields and `APPROVE` / `REJECT` |
| `POST` | `/api/leads/{lead_id}/retry-webhook` | Manually retry outbound webhook delivery |
| `GET` / `PUT` | `/api/settings/webhook` | Read or update outbound webhook URL |

## Local Development

### 1. Backend
```powershell
cd backend
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
# Copy ../.env.example to ../.env and set GROQ_API_KEY
.venv\Scripts\uvicorn app.main:app --reload --port 8000
```

Run tests:
```powershell
cd backend
.venv\Scripts\python -m pytest -v
```

### 2. Frontend
```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`.
