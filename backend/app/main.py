import hashlib
from typing import Any, Optional

from fastapi import Depends, FastAPI, Query, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import Base, engine, get_db
from app.models import Lead
from app.schemas import EnrichmentResult, ExtractedLead, IngestResponse, LeadDetail
from app.services.enrichment import enrich_lead
from app.services.llm_extractor import extract_lead_with_llm
from app.services.triage import compute_triage_status

settings = get_settings()
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Messy Lead Intake & Triage Pipeline",
    version="0.1.0",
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


def _compute_content_hash(raw_text: str) -> str:
    normalized = " ".join(raw_text.strip().lower().split())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


@app.get("/health")
def health_check():
    return {"status": "ok"}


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

    content_hash = _compute_content_hash(raw_text)
    existing = db.query(Lead).filter(Lead.content_hash == content_hash).first()
    if existing:
        return IngestResponse(
            lead_id=existing.lead_id,
            status=existing.status,
            extracted=ExtractedLead.model_validate(existing.extracted),
            enrichment=EnrichmentResult.model_validate(existing.enrichment),
            routing_reason=f"Duplicate lead detected (matches existing lead {existing.lead_id}).",
            duplicate_of=existing.lead_id,
        )

    pipeline_errors: list[str] = []
    extracted, llm_err = await extract_lead_with_llm(raw_text, source)
    if llm_err:
        pipeline_errors.append(llm_err)

    enrichment = await enrich_lead(extracted)
    triage_status, routing_reason = compute_triage_status(
        extracted, enrichment, llm_failed=(llm_err is not None)
    )

    lead = Lead(
        source=source,
        external_id=external_id,
        raw_text=raw_text,
        content_hash=content_hash,
        status=triage_status,
        routing_reason=routing_reason,
        extracted=extracted.model_dump(),
        enrichment=enrichment.model_dump(),
        pipeline_errors=pipeline_errors,
    )
    db.add(lead)
    db.commit()
    db.refresh(lead)

    return IngestResponse(
        lead_id=lead.lead_id,
        status=lead.status,
        extracted=extracted,
        enrichment=enrichment,
        routing_reason=lead.routing_reason,
    )


@app.get("/api/leads", response_model=list[LeadDetail])
def list_leads(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
):
    query = db.query(Lead).order_by(Lead.created_at.desc())
    if status_filter and status_filter.upper() != "ALL":
        query = query.filter(Lead.status == status_filter.upper())
    rows = query.all()
    return [
        LeadDetail(
            lead_id=r.lead_id,
            source=r.source,
            external_id=r.external_id,
            raw_text=r.raw_text,
            status=r.status,
            routing_reason=r.routing_reason,
            extracted=ExtractedLead.model_validate(r.extracted),
            enrichment=EnrichmentResult.model_validate(r.enrichment),
            pipeline_errors=r.pipeline_errors or [],
            webhook_url=r.webhook_url,
            webhook_status=r.webhook_status,
            webhook_status_code=r.webhook_status_code,
            webhook_error=r.webhook_error,
            webhook_attempts=r.webhook_attempts,
            created_at=r.created_at,
            updated_at=r.updated_at,
        )
        for r in rows
    ]
