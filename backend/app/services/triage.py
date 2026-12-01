from app.schemas import EnrichmentResult, ExtractedLead, LeadStatusType


def compute_triage_status(
    extracted: ExtractedLead,
    enrichment: EnrichmentResult,
    llm_failed: bool = False,
) -> tuple[LeadStatusType, str]:
    """
    Deterministic backend routing logic (never delegated to the LLM).
    Returns (status, routing_reason).
    """
    if llm_failed:
        return (
            "NEEDS_REVIEW",
            "LLM extraction failed or returned invalid output; routed to human review.",
        )

    if extracted.intent == "SPAM":
        return "REJECTED", "Classified as SPAM."

    has_contact_info = bool(extracted.email or extracted.contact_name)
    if extracted.intent == "UNKNOWN" and extracted.confidence_score < 0.3 and not has_contact_info:
        return "REJECTED", "Input appears irrelevant or lacks an actionable business request."

    if extracted.intent == "SUPPORT":
        return "NEEDS_REVIEW", "Support/account inquiry routed to human review."

    if not has_contact_info:
        return "NEEDS_REVIEW", "Missing contact information (no email or contact name)."

    if enrichment.is_free_email and not enrichment.website_live:
        return (
            "NEEDS_REVIEW",
            "Inquiry uses a free/personal email provider without a verified live company website.",
        )

    has_verified_business_presence = (
        (enrichment.domain_valid and not enrichment.is_free_email) or enrichment.website_live
    )

    if (
        extracted.intent in {"SALES", "PARTNERSHIP"}
        and extracted.confidence_score >= 0.75
        and has_contact_info
        and has_verified_business_presence
    ):
        return (
            "AUTO_QUALIFIED",
            f"High-confidence {extracted.intent} lead ({extracted.confidence_score:.2f}) with verified business domain/website.",
        )

    reasons = []
    if extracted.confidence_score < 0.75:
        reasons.append(f"confidence {extracted.confidence_score:.2f} < 0.75")
    if not has_verified_business_presence:
        reasons.append("business email/website could not be verified")
    if extracted.intent not in {"SALES", "PARTNERSHIP"}:
        reasons.append(f"intent is {extracted.intent}")

    reason_text = "; ".join(reasons) if reasons else "requires manual verification"
    return "NEEDS_REVIEW", f"Routed to review: {reason_text}."
