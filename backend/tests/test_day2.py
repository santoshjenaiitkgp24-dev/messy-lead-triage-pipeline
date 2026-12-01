import io
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient

from app.main import app
from app.schemas import EnrichmentResult, ExtractedLead

client = TestClient(app)


def test_csv_rejects_missing_headers():
    bad_csv = io.BytesIO(b"name,notes\nAlice,hello\n")
    resp = client.post("/api/ingest/csv", files={"file": ("bad.csv", bad_csv, "text/csv")})
    assert resp.status_code == 400
    assert "raw_text" in resp.json()["detail"]


def test_csv_batch_isolates_failures_and_duplicates():
    csv_bytes = (
        "source,raw_text,external_id\n"
        'email,"Hi from Northstar Robotics aarav@northstar.ai",ext-1\n'
        'form,"",ext-2\n'
        'email,"Hi from Northstar Robotics aarav@northstar.ai",ext-3\n'
    ).encode("utf-8")

    mock_extracted = ExtractedLead(
        contact_name="Aarav",
        email="aarav@northstar.ai",
        company_name="Northstar Robotics",
        company_domain="northstar.ai",
        intent="SALES",
        urgency="MEDIUM",
        summary="Custom workflow integration",
        confidence_score=0.88,
        missing_fields=["budget"],
    )
    mock_enrichment = EnrichmentResult(
        domain_valid=True,
        is_free_email=False,
        website_live=True,
        website_status_code=200,
    )

    with (
        patch("app.services.pipeline.extract_lead_with_llm", new=AsyncMock(return_value=(mock_extracted, None))),
        patch("app.services.pipeline.enrich_lead", new=AsyncMock(return_value=mock_enrichment)),
    ):
        resp = client.post("/api/ingest/csv", files={"file": ("leads.csv", io.BytesIO(csv_bytes), "text/csv")})

    assert resp.status_code == 200
    data = resp.json()
    assert data["total_rows"] == 3
    assert data["failed_count"] == 1
    assert data["processed_count"] + data["duplicate_count"] == 2
    assert data["results"][1]["outcome"] == "FAILED"


def test_human_review_approve_webhook_and_export():
    mock_extracted = ExtractedLead(
        contact_name="Rahul",
        email="doc.rahul99@gmail.com",
        intent="SALES",
        urgency="LOW",
        summary="Clinic AI agent inquiry",
        confidence_score=0.82,
        missing_fields=["company_name", "company_domain", "budget"],
    )
    mock_enrichment = EnrichmentResult(domain_valid=True, is_free_email=True, website_live=False)

    with (
        patch("app.services.pipeline.extract_lead_with_llm", new=AsyncMock(return_value=(mock_extracted, None))),
        patch("app.services.pipeline.enrich_lead", new=AsyncMock(return_value=mock_enrichment)),
    ):
        ingest_resp = client.post(
            "/api/ingest",
            json={"source": "form", "raw_text": "hey do u guys build custom ai agents? doc.rahul99@gmail.com"},
        )
    assert ingest_resp.status_code == 201
    lead_id = ingest_resp.json()["lead_id"]
    assert ingest_resp.json()["status"] == "NEEDS_REVIEW"

    # SSRF guard on webhook settings
    bad_hook = client.put("/api/settings/webhook", json={"webhook_url": "http://127.0.0.1:9999/hook"})
    assert bad_hook.status_code == 400

    with patch("app.services.webhook.validate_webhook_url", new=AsyncMock(return_value=(True, None))):
        good_hook = client.put("/api/settings/webhook", json={"webhook_url": "https://webhook.site/test-id"})
        assert good_hook.status_code == 200

        mock_http_resp = MagicMock()
        mock_http_resp.status_code = 200
        mock_http_resp.text = "ok"
        with patch("app.services.webhook.httpx.AsyncClient.post", new=AsyncMock(return_value=mock_http_resp)):
            patch_resp = client.patch(
                f"/api/leads/{lead_id}",
                json={"action": "APPROVE", "routing_reason": "Verified clinic owner via call."},
            )
            assert patch_resp.status_code == 200
            assert patch_resp.json()["status"] == "APPROVED"
            assert patch_resp.json()["webhook_status"] == "SENT"

    export_resp = client.get("/api/leads/export?status=APPROVED")
    assert export_resp.status_code == 200
    assert "text/csv" in export_resp.headers["content-type"]
    assert lead_id in export_resp.text
