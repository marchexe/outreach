"""Shared utility helpers."""

from __future__ import annotations

import hashlib
import re
import time
from functools import lru_cache
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import requests

from .models import Lead


USER_AGENT = (
    "research-outreach-agent/0.1 "
    "(manual research discovery; contact reviewed by human)"
)


def clean_whitespace(text: str) -> str:
    """Collapse repeated whitespace and trim text."""

    return re.sub(r"\s+", " ", text or "").strip()


def normalize_email(email: str) -> str:
    """Normalize an extracted email address."""

    return email.strip().lower().replace("mailto:", "")


def generate_lead_id(*parts: str) -> str:
    """Create a stable short lead id from identifying strings."""

    raw = "|".join(part for part in parts if part)
    digest = hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]
    return f"lead_{digest}"


def safe_request(url: str, delay: float = 2.0, timeout: int = 15) -> requests.Response | None:
    """Fetch a URL politely and return None on failure."""

    if not is_allowed_by_robots(url):
        return None
    if delay > 0:
        time.sleep(delay)
    try:
        response = requests.get(
            url,
            headers={"User-Agent": USER_AGENT},
            timeout=timeout,
            allow_redirects=True,
        )
        if response.status_code >= 400:
            return None
        content_type = response.headers.get("content-type", "")
        if "text/html" not in content_type and "text/plain" not in content_type:
            return None
        return response
    except requests.RequestException:
        return None


@lru_cache(maxsize=256)
def _robot_parser(base_url: str) -> RobotFileParser:
    parser = RobotFileParser()
    try:
        response = requests.get(
            f"{base_url}/robots.txt",
            headers={"User-Agent": USER_AGENT},
            timeout=5,
            allow_redirects=True,
        )
        if response.status_code < 400:
            parser.parse(response.text.splitlines())
        else:
            parser.parse([])
    except requests.RequestException:
        parser.parse([])
    except Exception:
        pass
    return parser


def is_allowed_by_robots(url: str) -> bool:
    """Check robots.txt when available; default to allowed if it cannot be read."""

    parsed = urlparse(url)
    if not parsed.scheme or not parsed.netloc:
        return False
    base_url = f"{parsed.scheme}://{parsed.netloc}"
    parser = _robot_parser(base_url)
    try:
        return parser.can_fetch(USER_AGENT, url)
    except Exception:
        return True


def same_domain(url_a: str, url_b: str) -> bool:
    """Return True when two URLs share the same registrable host string."""

    return urlparse(url_a).netloc.lower() == urlparse(url_b).netloc.lower()


def deduplicate_leads(leads: list[Lead]) -> list[Lead]:
    """Deduplicate leads by email first, then by name and organization."""

    seen: set[str] = set()
    unique: list[Lead] = []
    for lead in leads:
        key = lead.email or f"{_dedupe_name(lead.name)}|{lead.organization}" or lead.profile_url or lead.source_url
        key = key.lower().strip()
        if not key or key in seen:
            continue
        seen.add(key)
        unique.append(lead)
    return unique


def _dedupe_name(name: str) -> str:
    """Normalize common academic titles for duplicate detection."""

    return re.sub(r"^(?:professor|prof\.?|dr\.?)\s+", "", name or "", flags=re.IGNORECASE).strip()
