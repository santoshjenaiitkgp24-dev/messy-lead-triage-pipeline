import asyncio
import json
import re
from typing import Optional

import httpx

from app.config import get_settings
from app.schemas import ExtractedLead

SYSTEM_PROMPT = """You are a strict B2B lead extraction engine.
Extract structured fields from the user's raw inbound lead message and return ONLY a valid JSON object matching this exact schema:
{
  "contact_name": string | null,
  "email": string | null,
  "company_name": string | null,
  "company_domain": string | null,
  "intent": "SALES" | "PARTNERSHIP" | "SUPPORT" | "SPAM" | "UNKNOWN",
  "urgency": "HIGH" | "MEDIUM" | "LOW",
  "budget": string | null,
  "summary": string,
  "confidence_score": number between 0.0 and 1.0,
  "missing_fields": array of strings
}

Rules:
- NEVER hallucinate or guess missing information. If a field is not explicitly present, set it to null and include its field name in "missing_fields".
- If company_domain is not explicitly written, you may infer it ONLY from a non-free corporate email domain (e.g. "neha@freightpulse.com" -> "freightpulse.com"). Do NOT infer company_domain from free email providers like gmail.com, yahoo.com, outlook.com, hotmail.com.
- Classify obvious spam, promotional blasts, or gibberish as intent="SPAM".
- Classify billing/account bugs or existing-customer help requests as intent="SUPPORT".
- Return ONLY raw JSON with no markdown fences or extra text."""


def _strip_json_fences(text: str) -> str:
    cleaned = text.strip()
    match = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned, re.IGNORECASE)
    if match:
        return match.group(1).strip()
    return cleaned


def _recompute_missing_fields(lead: ExtractedLead) -> ExtractedLead:
    tracked = ["contact_name", "email", "company_name", "company_domain", "budget"]
    missing = [f for f in tracked if getattr(lead, f) is None]
    lead.missing_fields = missing
    return lead


async def _call_groq(raw_text: str, source: str, api_key: str, model: str, timeout: float) -> str:
    url = "https://api.groq.com/openai/v1/chat/completions"
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    payload = {
        "model": model,
        "temperature": 0.0,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"Source: {source}\nRaw Lead Text:\n{raw_text}"},
        ],
    }
    async with httpx.AsyncClient(timeout=timeout) as client:
        resp = await client.post(url, headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()
        return data["choices"][0]["message"]["content"]


async def _call_gemini(raw_text: str, source: str, api_key: str, model: str, timeout: float) -> str:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    payload = {
        "system_instruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": [{"parts": [{"text": f"Source: {source}\nRaw Lead Text:\n{raw_text}"}]}],
        "generationConfig": {
            "temperature": 0.0,
            "responseMimeType": "application/json",
        },
    }
    async with httpx.AsyncClient(timeout=timeout) as client:
        resp = await client.post(url, json=payload)
        resp.raise_for_status()
        data = resp.json()
        return data["candidates"][0]["content"]["parts"][0]["text"]


async def extract_lead_with_llm(raw_text: str, source: str) -> tuple[ExtractedLead, Optional[str]]:
    """
    Extract structured lead fields via configured LLM provider with retry and safe fallback.
    Returns (ExtractedLead, error_message_if_failed).
    """
    settings = get_settings()
    provider = settings.llm_provider.lower().strip()

    if provider == "gemini":
        api_key = settings.gemini_api_key
        caller = lambda: _call_gemini(raw_text, source, api_key, settings.gemini_model, settings.llm_timeout_seconds)
    else:
        api_key = settings.groq_api_key
        caller = lambda: _call_groq(raw_text, source, api_key, settings.groq_model, settings.llm_timeout_seconds)

    if not api_key:
        fallback = _recompute_missing_fields(
            ExtractedLead(
                intent="UNKNOWN",
                urgency="LOW",
                summary="LLM API key not configured; routed for manual review.",
                confidence_score=0.0,
            )
        )
        return fallback, f"Missing API key for provider '{provider}'"

    last_error: Optional[str] = None
    for attempt in range(3):
        try:
            raw_output = await caller()
            parsed_json = json.loads(_strip_json_fences(raw_output))
            validated = ExtractedLead.model_validate(parsed_json)
            return _recompute_missing_fields(validated), None
        except httpx.HTTPStatusError as exc:
            last_error = f"Attempt {attempt + 1} failed: HTTP {exc.response.status_code}"
            if exc.response.status_code == 429 and attempt < 2:
                await asyncio.sleep(1.5 * (attempt + 1))
                continue
            if exc.response.status_code >= 500 and attempt < 2:
                await asyncio.sleep(0.8 * (attempt + 1))
                continue
        except Exception as exc:
            last_error = f"Attempt {attempt + 1} failed: {type(exc).__name__}: {exc}"
            if attempt < 2:
                await asyncio.sleep(0.5 * (attempt + 1))

    fallback = _recompute_missing_fields(
        ExtractedLead(
            intent="UNKNOWN",
            urgency="LOW",
            summary="Automated extraction failed; routed for manual review.",
            confidence_score=0.0,
        )
    )
    return fallback, last_error
