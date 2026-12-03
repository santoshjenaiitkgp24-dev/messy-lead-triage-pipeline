import asyncio
import csv
import hashlib
import io
from typing import Optional

from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import SessionLocal
from app.models import Lead
from app.schemas import (
    CsvRowResult,
    CsvUploadResponse,
    EnrichmentResult,
    ExtractedLead,
    IngestResponse,
)
from app.services.enrichment import enrich_lead
from app.services.llm_extractor import extract_lead_with_llm
from app.services.triage import compute_triage_status
from app.services.webhook import deliver_webhook


def compute_content_hash(raw_text: str) -> str:
    normalized = " ".join(raw_text.strip().lower().split())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


async def process_single_lead(
    raw_text: str,
    source: str,
    db: Session,
    external_id: Optional[str] = None,
) -> IngestResponse:
    """Run deduplication, LLM extraction, live enrichment, deterministic triage, persistence, and webhook."""
    content_hash = compute_content_hash(raw_text)
    existing = db.query(Lead).filter(Lead.content_hash == content_hash).first()
    if not existing and external_id:
        existing = db.query(Lead).filter(Lead.external_id == external_id).first()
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

    if lead.status == "AUTO_QUALIFIED":
        await deliver_webhook(lead, db)

    return IngestResponse(
        lead_id=lead.lead_id,
        status=lead.status,
        extracted=extracted,
        enrichment=enrichment,
        routing_reason=lead.routing_reason,
    )


def parse_and_validate_csv(content_bytes: bytes) -> list[dict[str, Optional[str]]]:
    """Decode CSV bytes, validate required headers (source, raw_text), and return raw row dicts."""
    text = content_bytes.decode("utf-8-sig", errors="strict")
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise ValueError("CSV file is empty or missing a header row.")

    normalized_headers = {h.strip().lower() for h in reader.fieldnames if h}
    missing = {"source", "raw_text"} - normalized_headers
    if missing:
        raise ValueError(f"CSV missing required column(s): {', '.join(sorted(missing))}")

    rows: list[dict[str, Optional[str]]] = []
    for raw_row in reader:
        normalized_row = {
            (k.strip().lower() if k else ""): (v.strip() if isinstance(v, str) else "")
            for k, v in raw_row.items()
        }
        rows.append(normalized_row)
    return rows


async def process_csv_batch(rows: list[dict[str, Optional[str]]]) -> CsvUploadResponse:
    """Process CSV rows with bounded concurrency, intra-batch dedup, and per-row error isolation."""
    settings = get_settings()
    semaphore = asyncio.Semaphore(settings.csv_concurrency_limit)
    hash_events: dict[str, asyncio.Event] = {}
    hash_lead_ids: dict[str, tuple[str, str]] = {}

    async def _handle_row(row_num: int, row: dict[str, Optional[str]]) -> CsvRowResult:
        ext_id = row.get("external_id") or None
        raw_text = (row.get("raw_text") or "").strip()
        source = (row.get("source") or "csv").strip().lower() or "csv"

        if not raw_text:
            return CsvRowResult(
                row_number=row_num,
                external_id=ext_id,
                outcome="FAILED",
                error="Missing or empty 'raw_text' in CSV row.",
            )

        content_hash = compute_content_hash(raw_text)
        if content_hash in hash_events:
            await hash_events[content_hash].wait()
            first_id, first_status = hash_lead_ids.get(content_hash, (None, None))
            if first_id:
                return CsvRowResult(
                    row_number=row_num,
                    external_id=ext_id,
                    outcome="DUPLICATE",
                    lead_id=first_id,
                    status=first_status,
                )

        event = asyncio.Event()
        hash_events[content_hash] = event

        async with semaphore:
            db = SessionLocal()
            try:
                res = await process_single_lead(raw_text, source, db, external_id=ext_id)
                hash_lead_ids[content_hash] = (res.lead_id, res.status)
                outcome = "DUPLICATE" if res.duplicate_of else "PROCESSED"
                return CsvRowResult(
                    row_number=row_num,
                    external_id=ext_id,
                    outcome=outcome,
                    lead_id=res.lead_id,
                    status=res.status,
                )
            except Exception as exc:
                return CsvRowResult(
                    row_number=row_num,
                    external_id=ext_id,
                    outcome="FAILED",
                    error=f"{type(exc).__name__}: {exc}",
                )
            finally:
                event.set()
                db.close()

    results = await asyncio.gather(*[_handle_row(idx, r) for idx, r in enumerate(rows, start=1)])

    processed_count = sum(1 for r in results if r.outcome == "PROCESSED")
    duplicate_count = sum(1 for r in results if r.outcome == "DUPLICATE")
    failed_count = sum(1 for r in results if r.outcome == "FAILED")

    return CsvUploadResponse(
        total_rows=len(rows),
        processed_count=processed_count,
        duplicate_count=duplicate_count,
        failed_count=failed_count,
        results=results,
    )
