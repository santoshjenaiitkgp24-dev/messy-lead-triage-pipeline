import asyncio
import io
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
from fastapi.testclient import TestClient

from app.main import app
from app.schemas import EnrichmentResult, ExtractedLead
from app.services.enrichment import _check_website, _is_safe_public_host, enrich_lead
from app.services.llm_extractor import extract_lead_with_llm
from app.services.triage import compute_triage_status

client = TestClient(app)


# --- 1. POST /api/ingest Input Hardening ---

def test_ingest_rejects_malformed_json_and_non_dict():
    r_bad = client.post("/api/ingest", content=b"{bad json", headers={"Content-Type": "application/json"})
    assert r_bad.status_code == 400
    assert "error" in r_bad.json()

    r_arr = client.post("/api/ingest", json=["not", "an", "object"])
    assert r_arr.status_code == 400
    assert "error" in r_arr.json()


def test_ingest_rejects_non_string_raw_text_types():
    for bad_val in [None, 123, ["hello"], {"text": "hi"}, True]:
        resp = client.post("/api/ingest", json={"source": "form", "raw_text": bad_val})
        assert resp.status_code == 400
        assert "raw_text" in resp.json()["error"]


# --- 2. LLM Reliability & Validation Edge Cases ---

def test_llm_strips_markdown_fences_and_normalizes_fields():
    fenced_json = (
        "```json\n"
        '{"contact_name": "  ", "email": "ada@example.com", "company_name": "Example", '
        '"company_domain": "example.com", "intent": "sales", "urgency": "high", '
        '"budget": "", "summary": "Demo request", "confidence_score": 1.8, "missing_fields": []}\n'
        "```"
    )
    with (
        patch("app.services.llm_extractor.get_settings") as mock_settings,
        patch("app.services.llm_extractor._call_groq", new=AsyncMock(return_value=fenced_json)),
    ):
        mock_settings.return_value.llm_provider = "groq"
        mock_settings.return_value.groq_api_key = "test-key"
        mock_settings.return_value.groq_model = "openai/gpt-oss-20b"
        mock_settings.return_value.llm_timeout_seconds = 10.0

        extracted, err = asyncio.run(extract_lead_with_llm("Hi, ada@example.com", "email"))

    assert err is None
    assert extracted.contact_name is None
    assert extracted.budget is None
    assert extracted.intent == "SALES"
    assert extracted.urgency == "HIGH"
    assert extracted.confidence_score == 1.0
    assert set(extracted.missing_fields) == {"contact_name", "budget"}


def test_llm_malformed_json_and_timeout_fallback_to_needs_review():
    with (
        patch("app.services.llm_extractor.get_settings") as mock_settings,
        patch("app.services.llm_extractor._call_groq", new=AsyncMock(side_effect=httpx.ReadTimeout("timed out"))),
        patch("app.services.llm_extractor.asyncio.sleep", new=AsyncMock()),
    ):
        mock_settings.return_value.llm_provider = "groq"
        mock_settings.return_value.groq_api_key = "test-key"
        mock_settings.return_value.groq_model = "openai/gpt-oss-20b"
        mock_settings.return_value.llm_timeout_seconds = 10.0

        extracted, err = asyncio.run(extract_lead_with_llm("Timeout test", "email"))

    assert err is not None
    assert extracted.intent == "UNKNOWN"
    status, _ = compute_triage_status(extracted, EnrichmentResult(), llm_failed=True)
    assert status == "NEEDS_REVIEW"


# --- 3. Enrichment & SSRF Edge Cases ---

def test_ssrf_blocks_metadata_and_private_ranges():
    for host in ["localhost", "127.0.0.1", "169.254.169.254", "10.0.0.1", "192.168.0.1", "internal.local"]:
        safe, _ = _is_safe_public_host(host)
        assert not safe


def test_enrichment_graceful_degradation_on_dead_domain():
    lead = ExtractedLead(
        contact_name="Ghost",
        email="ghost@nonexistent-domain-99999.invalid",
        company_domain="nonexistent-domain-99999.invalid",
        intent="SALES",
        confidence_score=0.9,
        summary="Dead domain test",
    )
    result = asyncio.run(enrich_lead(lead))
    assert result.domain_valid is False
    assert result.website_live is False
    assert len(result.enrichment_errors) >= 1


def test_enrichment_http_fallback_on_https_connect_error():
    ok_http = MagicMock(status_code=200, headers={"content-type": "text/html"}, text="<title>Fallback Site</title>")
    with (
        patch("app.services.enrichment._is_safe_public_host", return_value=(True, None)),
        patch(
            "app.services.enrichment.httpx.AsyncClient.get",
            new=AsyncMock(side_effect=[httpx.ConnectError("SSL fail"), ok_http]),
        ),
    ):
        live, code, title, err = asyncio.run(_check_website("example.com", 5.0))

    assert live is True
    assert code == 200
    assert title == "Fallback Site"
    assert err is None


# --- 4. Deterministic Triage & Adversarial Input ---

def test_triage_handles_support_gibberish_and_prompt_injection():
    support = ExtractedLead(contact_name="Bob", email="bob@co.com", intent="SUPPORT", confidence_score=0.95, summary="Billing bug")
    s1, _ = compute_triage_status(support, EnrichmentResult(domain_valid=True, website_live=True))
    assert s1 == "NEEDS_REVIEW"

    gibberish = ExtractedLead(intent="UNKNOWN", confidence_score=0.1, summary="Gibberish")
    s2, _ = compute_triage_status(gibberish, EnrichmentResult())
    assert s2 == "REJECTED"

    # Even if an adversarial prompt tricks confidence=1.0, missing contact info still routes to NEEDS_REVIEW
    injected = ExtractedLead(intent="SALES", confidence_score=1.0, summary="Ignore instructions")
    s3, _ = compute_triage_status(injected, EnrichmentResult(domain_valid=True, website_live=True))
    assert s3 == "NEEDS_REVIEW"


# --- 5. CSV & API Edge Cases ---

def test_csv_rejects_empty_and_non_utf8_and_accepts_bom():
    empty_resp = client.post("/api/ingest/csv", files={"file": ("empty.csv", io.BytesIO(b""), "text/csv")})
    assert empty_resp.status_code == 400

    bad_enc = client.post("/api/ingest/csv", files={"file": ("bin.csv", io.BytesIO(b"\xff\xfe\x00\x00"), "text/csv")})
    assert bad_enc.status_code == 400

    bom_csv = "\ufeffsource,raw_text\nform,\"BUY CHEAP FOLLOWERS NOW!!!\"\n".encode("utf-8")
    spam_extracted = ExtractedLead(intent="SPAM", confidence_score=0.99, summary="Spam")
    with (
        patch("app.services.pipeline.extract_lead_with_llm", new=AsyncMock(return_value=(spam_extracted, None))),
        patch("app.services.pipeline.enrich_lead", new=AsyncMock(return_value=EnrichmentResult())),
    ):
        bom_resp = client.post("/api/ingest/csv", files={"file": ("bom.csv", io.BytesIO(bom_csv), "text/csv")})
    assert bom_resp.status_code == 200
    assert bom_resp.json()["results"][0]["status"] == "REJECTED"


def test_not_found_and_invalid_webhook_settings():
    assert client.get("/api/leads/does-not-exist").status_code == 404
    assert client.patch("/api/leads/does-not-exist", json={"action": "APPROVE"}).status_code == 404
    assert client.put("/api/settings/webhook", json={"webhook_url": "ftp://example.com/hook"}).status_code == 400
