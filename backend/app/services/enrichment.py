import asyncio
import ipaddress
import socket
from typing import Optional
from urllib.parse import urlparse

import dns.resolver
import httpx
from bs4 import BeautifulSoup

from app.config import get_settings
from app.schemas import EnrichmentResult, ExtractedLead

FREE_EMAIL_DOMAINS = {
    "gmail.com",
    "googlemail.com",
    "yahoo.com",
    "yahoo.co.in",
    "outlook.com",
    "hotmail.com",
    "live.com",
    "icloud.com",
    "me.com",
    "aol.com",
    "proton.me",
    "protonmail.com",
    "zoho.com",
    "yandex.com",
    "gmx.com",
}


def _extract_email_domain(email: Optional[str]) -> Optional[str]:
    if not email or "@" not in email:
        return None
    domain = email.rsplit("@", 1)[-1].strip().lower()
    return domain or None


def _normalize_domain(domain: Optional[str]) -> Optional[str]:
    if not domain:
        return None
    raw = domain.strip().lower()
    if raw.startswith(("http://", "https://")):
        raw = urlparse(raw).hostname or ""
    raw = raw.split("/")[0].split(":")[0].strip(".")
    return raw or None


def _is_safe_public_host(hostname: str) -> tuple[bool, Optional[str]]:
    """Guard against SSRF by resolving hostname and blocking private/loopback/reserved IPs."""
    if not hostname or hostname in {"localhost", "127.0.0.1", "::1"} or hostname.endswith(".local"):
        return False, f"Blocked unsafe host: {hostname}"
    try:
        infos = socket.getaddrinfo(hostname, None)
        for info in infos:
            ip_str = info[4][0]
            ip_obj = ipaddress.ip_address(ip_str)
            if (
                ip_obj.is_private
                or ip_obj.is_loopback
                or ip_obj.is_link_local
                or ip_obj.is_reserved
                or ip_obj.is_multicast
            ):
                return False, f"Blocked non-public IP for host {hostname}: {ip_str}"
    except socket.gaierror:
        return False, f"DNS resolution failed for host: {hostname}"
    return True, None


def _check_mx_sync(domain: str) -> tuple[bool, Optional[str]]:
    resolver = dns.resolver.Resolver()
    resolver.lifetime = 3.0
    try:
        answers = resolver.resolve(domain, "MX")
        return len(answers) > 0, None
    except Exception as exc:
        return False, f"MX lookup failed for {domain}: {type(exc).__name__}"


async def _check_website(domain: str, timeout: float) -> tuple[bool, Optional[int], Optional[str], Optional[str]]:
    safe, err = await asyncio.to_thread(_is_safe_public_host, domain)
    if not safe:
        return False, None, None, err

    last_err: Optional[str] = None
    for scheme in ("https", "http"):
        url = f"{scheme}://{domain}"
        try:
            async with httpx.AsyncClient(timeout=timeout, follow_redirects=True, max_redirects=3) as client:
                resp = await client.get(url, headers={"User-Agent": "LeadTriageBot/1.0"})
                title = None
                content_type = resp.headers.get("content-type", "")
                if "text/html" in content_type.lower():
                    soup = BeautifulSoup(resp.text[:50_000], "html.parser")
                    if soup.title and soup.title.string:
                        title = soup.title.string.strip()[:200]
                return resp.status_code < 400, resp.status_code, title, None
        except httpx.ConnectError as exc:
            last_err = f"Website check failed for {url}: {type(exc).__name__}"
            continue
        except Exception as exc:
            return False, None, None, f"Website check failed for {url}: {type(exc).__name__}"

    return False, None, None, last_err


async def enrich_lead(extracted: ExtractedLead) -> EnrichmentResult:
    """Perform live DNS/MX and HTTP website enrichment with graceful degradation."""
    settings = get_settings()
    errors: list[str] = []

    email_domain = _extract_email_domain(extracted.email)
    company_domain = _normalize_domain(extracted.company_domain)

    is_free_email = bool(email_domain and email_domain in FREE_EMAIL_DOMAINS)
    domain_to_verify_mx = email_domain or company_domain

    domain_valid = False
    if domain_to_verify_mx:
        domain_valid, mx_err = await asyncio.to_thread(_check_mx_sync, domain_to_verify_mx)
        if mx_err:
            errors.append(mx_err)

    target_web_domain = company_domain
    if not target_web_domain and email_domain and not is_free_email:
        target_web_domain = email_domain

    website_live = False
    website_status_code = None
    website_title = None
    if target_web_domain:
        website_live, website_status_code, website_title, web_err = await _check_website(
            target_web_domain, settings.enrichment_timeout_seconds
        )
        if web_err:
            errors.append(web_err)

    return EnrichmentResult(
        domain_valid=domain_valid,
        is_free_email=is_free_email,
        website_live=website_live,
        website_status_code=website_status_code,
        website_title=website_title,
        enrichment_errors=errors,
    )
