import csv
import io
from typing import Any, Optional

from fastapi import Depends, FastAPI, File, HTTPException, Query, Request, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import Base, engine, get_db
from app.models import Lead
from app.schemas import (
    CsvUploadResponse,
    EnrichmentResult,
    ExtractedLead,
    IngestResponse,
    LeadDetail,
    LeadUpdateRequest,
    WebhookSettingPayload,
)
from app.services.pipeline import parse_and_validate_csv, process_csv_batch, process_single_lead
from app.services.webhook import deliver_webhook, get_webhook_url, set_webhook_url, validate_webhook_url

settings = get_settings()
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Messy Lead Intake & Triage Pipeline",
    version="0.2.0",
    description="Open-access API for ingesting, extracting, enriching, and triaging B2B leads.",
)

origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins or ["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _to_lead_detail(row: Lead) -> LeadDetail:
    return LeadDetail(
        lead_id=row.lead_id,
        source=row.source,
        external_id=row.external_id,
        raw_text=row.raw_text,
        status=row.status,
        routing_reason=row.routing_reason,
        extracted=ExtractedLead.model_validate(row.extracted),
        enrichment=EnrichmentResult.model_validate(row.enrichment),
        pipeline_errors=row.pipeline_errors or [],
        webhook_url=row.webhook_url,
        webhook_status=row.webhook_status,
        webhook_status_code=row.webhook_status_code,
        webhook_error=row.webhook_error,
        webhook_attempts=row.webhook_attempts,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


@app.get("/")
def root():
    return {
        "service": "Messy Lead Intake & Triage Pipeline API",
        "status": "ok",
        "docs": "/docs",
        "health": "/health",
    }


@app.get("/health")
def health_check():
    return {"status": "ok"}


@app.get("/api/stats")
def get_stats(db: Session = Depends(get_db)):
    """Return lead counts grouped by triage status."""
    rows = db.query(Lead.status, func.count(Lead.lead_id)).group_by(Lead.status).all()
    counts = {
        "AUTO_QUALIFIED": 0,
        "NEEDS_REVIEW": 0,
        "APPROVED": 0,
        "REJECTED": 0,
    }
    for lead_status, count in rows:
        counts[lead_status] = count
    counts["total"] = sum(counts.values())
    return counts


@app.post("/api/ingest", response_model=IngestResponse, status_code=status.HTTP_201_CREATED)
async def ingest_lead(request: Request, db: Session = Depends(get_db)):
    """Public webhook endpoint to ingest a single messy lead."""
    try:
        body: Any = await request.json()
    except Exception:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"error": "Invalid JSON request body."},
        )

    if not isinstance(body, dict):
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"error": "Request body must be a JSON object."},
        )

    raw_text = body.get("raw_text")
    if raw_text is None or not isinstance(raw_text, str) or not raw_text.strip():
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"error": "'raw_text' is required and must be a non-empty string."},
        )

    source = body.get("source") or "form"
    if not isinstance(source, str) or not source.strip():
        source = "form"
    source = source.strip().lower()

    external_id = body.get("external_id")
    if external_id is not None and not isinstance(external_id, str):
        external_id = str(external_id)

    return await process_single_lead(raw_text, source, db, external_id=external_id)


@app.post("/api/ingest/csv", response_model=CsvUploadResponse)
async def ingest_csv(file: UploadFile = File(...)):
    """Bulk CSV ingestion with header validation, bounded concurrency, and per-row error isolation."""
    content = await file.read()
    if not content:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded CSV file is empty.")
    if len(content) > 5 * 1024 * 1024:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="CSV file exceeds 5 MB limit.")

    try:
        rows = parse_and_validate_csv(content)
    except UnicodeDecodeError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="CSV file must be UTF-8 encoded.")
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    if not rows:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="CSV file contains no data rows.")

    return await process_csv_batch(rows)


@app.get("/api/leads", response_model=list[LeadDetail])
def list_leads(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
):
    query = db.query(Lead).order_by(Lead.created_at.desc())
    if status_filter and status_filter.upper() != "ALL":
        query = query.filter(Lead.status == status_filter.upper())
    return [_to_lead_detail(r) for r in query.all()]


@app.get("/api/leads/export")
def export_leads_csv(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
):
    """Export the active filtered lead view as a downloadable CSV."""
    query = db.query(Lead).order_by(Lead.created_at.desc())
    if status_filter and status_filter.upper() != "ALL":
        query = query.filter(Lead.status == status_filter.upper())
    rows = query.all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "lead_id",
            "source",
            "external_id",
            "status",
            "contact_name",
            "email",
            "company_name",
            "company_domain",
            "intent",
            "urgency",
            "budget",
            "confidence_score",
            "domain_valid",
            "is_free_email",
            "website_live",
            "routing_reason",
            "webhook_status",
            "created_at",
        ]
    )
    for r in rows:
        ext = r.extracted or {}
        enr = r.enrichment or {}
        writer.writerow(
            [
                r.lead_id,
                r.source,
                r.external_id or "",
                r.status,
                ext.get("contact_name") or "",
                ext.get("email") or "",
                ext.get("company_name") or "",
                ext.get("company_domain") or "",
                ext.get("intent") or "",
                ext.get("urgency") or "",
                ext.get("budget") or "",
                ext.get("confidence_score", ""),
                enr.get("domain_valid", ""),
                enr.get("is_free_email", ""),
                enr.get("website_live", ""),
                r.routing_reason,
                r.webhook_status or "",
                r.created_at.isoformat() if r.created_at else "",
            ]
        )

    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=leads_export.csv"},
    )


@app.get("/api/leads/{lead_id}", response_model=LeadDetail)
def get_lead(lead_id: str, db: Session = Depends(get_db)):
    lead = db.query(Lead).filter(Lead.lead_id == lead_id).first()
    if not lead:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lead not found.")
    return _to_lead_detail(lead)


@app.patch("/api/leads/{lead_id}", response_model=LeadDetail)
async def update_lead(lead_id: str, payload: LeadUpdateRequest, db: Session = Depends(get_db)):
    """Edit extracted fields and/or Approve or Reject a lead from human review."""
    lead = db.query(Lead).filter(Lead.lead_id == lead_id).first()
    if not lead:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lead not found.")

    if payload.extracted is not None:
        lead.extracted = payload.extracted.model_dump()

    if payload.action == "APPROVE":
        lead.status = "APPROVED"
        lead.routing_reason = payload.routing_reason or "Manually approved by human reviewer."
    elif payload.action == "REJECT":
        lead.status = "REJECTED"
        lead.routing_reason = payload.routing_reason or "Manually rejected by human reviewer."
    elif payload.routing_reason:
        lead.routing_reason = payload.routing_reason

    db.commit()
    db.refresh(lead)

    if payload.action == "APPROVE":
        await deliver_webhook(lead, db)

    return _to_lead_detail(lead)


@app.post("/api/leads/{lead_id}/retry-webhook", response_model=LeadDetail)
async def retry_webhook(lead_id: str, db: Session = Depends(get_db)):
    """Manually retry outbound webhook delivery for a lead."""
    lead = db.query(Lead).filter(Lead.lead_id == lead_id).first()
    if not lead:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lead not found.")
    await deliver_webhook(lead, db)
    return _to_lead_detail(lead)


@app.get("/api/settings/webhook", response_model=WebhookSettingPayload)
def read_webhook_setting(db: Session = Depends(get_db)):
    return WebhookSettingPayload(webhook_url=get_webhook_url(db))


@app.put("/api/settings/webhook", response_model=WebhookSettingPayload)
async def update_webhook_setting(payload: WebhookSettingPayload, db: Session = Depends(get_db)):
    safe, err = await validate_webhook_url(payload.webhook_url)
    if not safe:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=err)
    saved = set_webhook_url(db, payload.webhook_url)
    return WebhookSettingPayload(webhook_url=saved)
