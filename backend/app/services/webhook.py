import asyncio
from typing import Optional
from urllib.parse import urlparse

import httpx
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import AppSetting, Lead
from app.services.enrichment import _is_safe_public_host

WEBHOOK_SETTING_KEY = "outbound_webhook_url"


def get_webhook_url(db: Session) -> str:
    row = db.query(AppSetting).filter(AppSetting.key == WEBHOOK_SETTING_KEY).first()
    if row and row.value.strip():
        return row.value.strip()
    return get_settings().default_webhook_url.strip()


async def validate_webhook_url(url: str) -> tuple[bool, Optional[str]]:
    cleaned = url.strip()
    if not cleaned:
        return True, None
    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return False, "Webhook URL must start with http:// or https:// and include a valid host."
    safe, err = await asyncio.to_thread(_is_safe_public_host, parsed.hostname)
    if not safe:
        return False, err
    return True, None


def set_webhook_url(db: Session, url: str) -> str:
    cleaned = url.strip()
    row = db.query(AppSetting).filter(AppSetting.key == WEBHOOK_SETTING_KEY).first()
    if row:
        row.value = cleaned
    else:
        row = AppSetting(key=WEBHOOK_SETTING_KEY, value=cleaned)
        db.add(row)
    db.commit()
    return cleaned


async def deliver_webhook(lead: Lead, db: Session) -> None:
    """Deliver structured lead JSON to the configured outbound webhook and log result."""
    url = get_webhook_url(db)
    if not url:
        lead.webhook_status = "SKIPPED"
        lead.webhook_error = "No outbound webhook URL configured."
        db.commit()
        return

    safe, err = await validate_webhook_url(url)
    if not safe:
        lead.webhook_url = url
        lead.webhook_status = "FAILED"
        lead.webhook_error = err
        lead.webhook_attempts = (lead.webhook_attempts or 0) + 1
        db.commit()
        return

    payload = {
        "lead_id": lead.lead_id,
        "source": lead.source,
        "external_id": lead.external_id,
        "status": lead.status,
        "extracted": lead.extracted,
        "enrichment": lead.enrichment,
        "routing_reason": lead.routing_reason,
        "created_at": lead.created_at.isoformat() if lead.created_at else None,
    }

    lead.webhook_url = url
    lead.webhook_attempts = (lead.webhook_attempts or 0) + 1
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(url, json=payload)
        lead.webhook_status_code = resp.status_code
        if 200 <= resp.status_code < 300:
            lead.webhook_status = "SENT"
            lead.webhook_error = None
        else:
            lead.webhook_status = "FAILED"
            lead.webhook_error = f"Webhook returned HTTP {resp.status_code}: {resp.text[:200]}"
    except Exception as exc:
        lead.webhook_status = "FAILED"
        lead.webhook_status_code = None
        lead.webhook_error = f"Webhook delivery error: {type(exc).__name__}: {exc}"

    db.commit()
    db.refresh(lead)
