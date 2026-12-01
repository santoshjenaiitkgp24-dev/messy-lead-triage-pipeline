from datetime import datetime
from typing import Literal, Optional
from pydantic import BaseModel, Field, field_validator


IntentType = Literal["SALES", "PARTNERSHIP", "SUPPORT", "SPAM", "UNKNOWN"]
UrgencyType = Literal["HIGH", "MEDIUM", "LOW"]
LeadStatusType = Literal["AUTO_QUALIFIED", "NEEDS_REVIEW", "APPROVED", "REJECTED"]


class ExtractedLead(BaseModel):
    """Structured lead fields extracted by the LLM and strictly validated."""

    contact_name: Optional[str] = None
    email: Optional[str] = None
    company_name: Optional[str] = None
    company_domain: Optional[str] = None
    intent: IntentType = "UNKNOWN"
    urgency: UrgencyType = "LOW"
    budget: Optional[str] = None
    summary: str = "No summary available."
    confidence_score: float = Field(default=0.0, ge=0.0, le=1.0)
    missing_fields: list[str] = Field(default_factory=list)

    @field_validator("contact_name", "email", "company_name", "company_domain", "budget", mode="before")
    @classmethod
    def empty_str_to_none(cls, v):
        if isinstance(v, str):
            v = v.strip()
            return v if v else None
        return v

    @field_validator("intent", mode="before")
    @classmethod
    def normalize_intent(cls, v):
        if isinstance(v, str):
            upper = v.strip().upper()
            if upper in {"SALES", "PARTNERSHIP", "SUPPORT", "SPAM", "UNKNOWN"}:
                return upper
        return "UNKNOWN"

    @field_validator("urgency", mode="before")
    @classmethod
    def normalize_urgency(cls, v):
        if isinstance(v, str):
            upper = v.strip().upper()
            if upper in {"HIGH", "MEDIUM", "LOW"}:
                return upper
        return "LOW"

    @field_validator("confidence_score", mode="before")
    @classmethod
    def clamp_confidence(cls, v):
        try:
            score = float(v)
        except (TypeError, ValueError):
            return 0.0
        return max(0.0, min(1.0, score))


class EnrichmentResult(BaseModel):
    """Live DNS/MX and HTTP website verification results."""

    domain_valid: bool = False
    is_free_email: bool = False
    website_live: bool = False
    website_status_code: Optional[int] = None
    website_title: Optional[str] = None
    enrichment_errors: list[str] = Field(default_factory=list)


class IngestResponse(BaseModel):
    """Public response contract for POST /api/ingest."""

    lead_id: str
    status: LeadStatusType
    extracted: ExtractedLead
    enrichment: EnrichmentResult
    routing_reason: str
    duplicate_of: Optional[str] = None


class LeadDetail(BaseModel):
    """Full lead record for dashboard and execution trace."""

    lead_id: str
    source: str
    external_id: Optional[str] = None
    raw_text: str
    status: LeadStatusType
    routing_reason: str
    extracted: ExtractedLead
    enrichment: EnrichmentResult
    pipeline_errors: list[str] = Field(default_factory=list)
    webhook_url: Optional[str] = None
    webhook_status: Optional[str] = None
    webhook_status_code: Optional[int] = None
    webhook_error: Optional[str] = None
    webhook_attempts: int = 0
    created_at: datetime
    updated_at: datetime


class LeadUpdateRequest(BaseModel):
    """Payload for editing extracted fields or approving/rejecting a lead in NEEDS_REVIEW."""

    extracted: Optional[ExtractedLead] = None
    action: Optional[Literal["APPROVE", "REJECT"]] = None
    routing_reason: Optional[str] = None


class CsvRowResult(BaseModel):
    """Per-row status returned by bulk CSV upload."""

    row_number: int
    external_id: Optional[str] = None
    outcome: Literal["PROCESSED", "DUPLICATE", "FAILED"]
    lead_id: Optional[str] = None
    status: Optional[LeadStatusType] = None
    error: Optional[str] = None


class CsvUploadResponse(BaseModel):
    """Summary and per-row breakdown for bulk CSV ingestion."""

    total_rows: int
    processed_count: int
    duplicate_count: int
    failed_count: int
    results: list[CsvRowResult]


class WebhookSettingPayload(BaseModel):
    """Request/response payload for outbound webhook configuration."""

    webhook_url: str = ""

