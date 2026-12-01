from datetime import datetime, timezone
import uuid

from sqlalchemy import Column, DateTime, Integer, JSON, String, Text

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Lead(Base):
    """Persisted lead record including raw input, extracted JSON, enrichment, and audit trace."""

    __tablename__ = "leads"

    lead_id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    source = Column(String(32), nullable=False, default="form")
    external_id = Column(String(128), nullable=True, index=True)
    raw_text = Column(Text, nullable=False)
    content_hash = Column(String(64), nullable=False, index=True)

    status = Column(String(32), nullable=False, index=True)
    routing_reason = Column(Text, nullable=False)

    extracted = Column(JSON, nullable=False)
    enrichment = Column(JSON, nullable=False)
    pipeline_errors = Column(JSON, nullable=False, default=list)

    webhook_url = Column(Text, nullable=True)
    webhook_status = Column(String(32), nullable=True)  # PENDING | SENT | FAILED | SKIPPED
    webhook_status_code = Column(Integer, nullable=True)
    webhook_error = Column(Text, nullable=True)
    webhook_attempts = Column(Integer, nullable=False, default=0)

    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)


class AppSetting(Base):
    """Key-value store for runtime settings such as outbound webhook URL."""

    __tablename__ = "app_settings"

    key = Column(String(64), primary_key=True)
    value = Column(Text, nullable=False, default="")
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)
