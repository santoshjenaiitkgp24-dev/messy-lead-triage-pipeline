from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from app.main import app
from app.schemas import EnrichmentResult, ExtractedLead
from app.services.enrichment import _is_safe_public_host
from app.services.triage import compute_triage_status

client = TestClient(app)


def test_health():
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_ingest_400_on_invalid_raw_text():
    assert client.post("/api/ingest", json={"source": "email"}).status_code == 400
    assert client.post("/api/ingest", json={"source": "email", "raw_text": "   "}).status_code == 400
    assert client.post("/api/ingest", json={"source": "email", "raw_text": 12345}).status_code == 400


def test_triage_deterministic_rules():
    good_lead = ExtractedLead(
        contact_name="Rohan",
        email="rohan@acmelogistics.io",
        company_name="Acme Logistics",
        company_domain="acmelogistics.io",
        intent="SALES",
        urgency="HIGH",
        budget="$8k",
        summary="Invoice automation inquiry.",
        confidence_score=0.92,
        missing_fields=[],
    )
    good_enrich = EnrichmentResult(domain_valid=True, is_free_email=False, website_live=True, website_status_code=200)
    status, _ = compute_triage_status(good_lead, good_enrich)
    assert status == "AUTO_QUALIFIED"

    spam_lead = ExtractedLead(intent="SPAM", confidence_score=0.99, summary="Buy followers")
    status, _ = compute_triage_status(spam_lead, EnrichmentResult())
    assert status == "REJECTED"

    free_email_lead = ExtractedLead(
        contact_name="Rahul",
        email="doc.rahul99@gmail.com",
        intent="SALES",
        confidence_score=0.85,
        summary="Clinic AI agent inquiry",
    )
    free_enrich = EnrichmentResult(domain_valid=True, is_free_email=True, website_live=False)
    status, _ = compute_triage_status(free_email_lead, free_enrich)
    assert status == "NEEDS_REVIEW"

    status, _ = compute_triage_status(good_lead, good_enrich, llm_failed=True)
    assert status == "NEEDS_REVIEW"


def test_ssrf_guard_blocks_private_hosts():
    safe, _ = _is_safe_public_host("localhost")
    assert not safe
    safe, _ = _is_safe_public_host("127.0.0.1")
    assert not safe
    safe, _ = _is_safe_public_host("192.168.1.10")
    assert not safe


def test_ingest_end_to_end_and_deduplication():
    mock_extracted = ExtractedLead(
        contact_name="Neha",
        email="neha@freightpulse.com",
        company_name="FreightPulse",
        company_domain="freightpulse.com",
        intent="SALES",
        urgency="HIGH",
        summary="40-person logistics startup drowning in manual WhatsApp orders.",
        confidence_score=0.91,
        missing_fields=["budget"],
    )
    mock_enrichment = EnrichmentResult(
        domain_valid=True,
        is_free_email=False,
        website_live=True,
        website_status_code=200,
        website_title="FreightPulse",
    )

    payload = {
        "source": "email",
        "raw_text": "fwd: hi!! we run FreightPulse (freightpulse.com). - Neha, neha@freightpulse.com",
    }

    with (
        patch("app.services.pipeline.extract_lead_with_llm", new=AsyncMock(return_value=(mock_extracted, None))),
        patch("app.services.pipeline.enrich_lead", new=AsyncMock(return_value=mock_enrichment)),
    ):
        r1 = client.post("/api/ingest", json=payload)
        assert r1.status_code == 201
        d1 = r1.json()
        assert d1["status"] == "AUTO_QUALIFIED"
        assert d1["duplicate_of"] is None

        r2 = client.post("/api/ingest", json=payload)
        assert r2.status_code == 201
        d2 = r2.json()
        assert d2["lead_id"] == d1["lead_id"]
        assert d2["duplicate_of"] == d1["lead_id"]
