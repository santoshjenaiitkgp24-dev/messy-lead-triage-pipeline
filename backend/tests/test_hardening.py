import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
from fastapi.testclient import TestClient

from app.main import app
from app.schemas import EnrichmentResult, ExtractedLead
from app.services.llm_extractor import extract_lead_with_llm

client = TestClient(app)


def test_external_id_deduplication_and_stats():
    mock_extracted = ExtractedLead(
        contact_name="Maya",
        email="maya@acme.com",
        company_name="Acme",
        company_domain="acme.com",
        intent="PARTNERSHIP",
        urgency="MEDIUM",
        summary="Partnership inquiry.",
        confidence_score=0.9,
        missing_fields=["budget"],
    )
    mock_enrichment = EnrichmentResult(domain_valid=True, is_free_email=False, website_live=True)

    with (
        patch("app.services.pipeline.extract_lead_with_llm", new=AsyncMock(return_value=(mock_extracted, None))),
        patch("app.services.pipeline.enrich_lead", new=AsyncMock(return_value=mock_enrichment)),
    ):
        r1 = client.post(
            "/api/ingest",
            json={"source": "dm", "external_id": "crm-999", "raw_text": "Partnership inquiry from Maya at Acme."},
        )
        r2 = client.post(
            "/api/ingest",
            json={"source": "dm", "external_id": "crm-999", "raw_text": "Slightly edited copy of Maya's message."},
        )

    assert r1.status_code == 201
    assert r2.status_code == 201
    assert r2.json()["duplicate_of"] == r1.json()["lead_id"]

    stats_resp = client.get("/api/stats")
    assert stats_resp.status_code == 200
    stats = stats_resp.json()
    assert stats["total"] >= 1
    assert "AUTO_QUALIFIED" in stats


def test_llm_429_retry_recovers():
    req = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    resp_429 = httpx.Response(429, request=req)
    err_429 = httpx.HTTPStatusError("Rate limited", request=req, response=resp_429)

    valid_json = (
        '{"contact_name":"Sam","email":"sam@example.com","company_name":"Example",'
        '"company_domain":"example.com","intent":"SALES","urgency":"HIGH","budget":"$5k",'
        '"summary":"Needs demo.","confidence_score":0.85,"missing_fields":[]}'
    )

    with (
        patch("app.services.llm_extractor.get_settings") as mock_settings,
        patch("app.services.llm_extractor._call_groq", new=AsyncMock(side_effect=[err_429, valid_json])),
        patch("app.services.llm_extractor.asyncio.sleep", new=AsyncMock()),
    ):
        mock_settings.return_value.llm_provider = "groq"
        mock_settings.return_value.groq_api_key = "test-key"
        mock_settings.return_value.groq_model = "openai/gpt-oss-20b"
        mock_settings.return_value.llm_timeout_seconds = 10.0

        extracted, err = asyncio.run(extract_lead_with_llm("Hi, I'm Sam from Example.", "email"))

    assert err is None
    assert extracted.contact_name == "Sam"
    assert extracted.intent == "SALES"


def test_webhook_retry_after_failure():
    mock_extracted = ExtractedLead(
        contact_name="Leo",
        email="leo@verifyco.io",
        company_name="VerifyCo",
        company_domain="verifyco.io",
        intent="SALES",
        urgency="HIGH",
        summary="Enterprise onboarding",
        confidence_score=0.92,
        missing_fields=["budget"],
    )
    mock_enrichment = EnrichmentResult(domain_valid=True, is_free_email=False, website_live=True)

    fail_resp = MagicMock(status_code=500, text="Internal Server Error")
    ok_resp = MagicMock(status_code=200, text="ok")

    with (
        patch("app.services.webhook.validate_webhook_url", new=AsyncMock(return_value=(True, None))),
        patch("app.services.pipeline.extract_lead_with_llm", new=AsyncMock(return_value=(mock_extracted, None))),
        patch("app.services.pipeline.enrich_lead", new=AsyncMock(return_value=mock_enrichment)),
    ):
        client.put("/api/settings/webhook", json={"webhook_url": "https://webhook.site/retry-test"})

        with patch("app.services.webhook.httpx.AsyncClient.post", new=AsyncMock(return_value=fail_resp)):
            ingest = client.post(
                "/api/ingest",
                json={"source": "email", "raw_text": "Leo from VerifyCo enterprise onboarding"},
            )
            lead_id = ingest.json()["lead_id"]

        detail_failed = client.get(f"/api/leads/{lead_id}").json()
        assert detail_failed["webhook_status"] == "FAILED"
        assert detail_failed["webhook_attempts"] == 1

        with patch("app.services.webhook.httpx.AsyncClient.post", new=AsyncMock(return_value=ok_resp)):
            retry = client.post(f"/api/leads/{lead_id}/retry-webhook")
            assert retry.status_code == 200
            assert retry.json()["webhook_status"] == "SENT"
            assert retry.json()["webhook_attempts"] == 2
