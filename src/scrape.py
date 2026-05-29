"""Public webpage fetching and lightweight extraction."""

from __future__ import annotations

import re
from collections import deque
from urllib.parse import urldefrag, urljoin, urlparse

from bs4 import BeautifulSoup

from .utils import clean_whitespace, safe_request, same_domain


EMAIL_RE = re.compile(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}")
CRAWL_HINTS = (
    "people",
    "team",
    "members",
    "member",
    "lab-members",
    "group",
    "faculty",
    "staff",
    "students",
    "postdocs",
    "phd",
    "researchers",
    "directory",
    "person",
    "profiles",
    "alumni",
    "faculty",
    "research",
    "publications",
    "projects",
    "contact",
    "lab",
)


def fetch_url(url: str, delay: float = 2.0) -> str | None:
    """Fetch a public URL and return HTML text, or None on failure."""

    response = safe_request(url, delay=delay)
    if response is None:
        return None
    return response.text


def extract_clean_text(html: str) -> str:
    """Extract visible-ish text from HTML."""

    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "svg", "form"]):
        tag.decompose()
    return clean_whitespace(soup.get_text(" "))


def extract_links(html: str, base_url: str) -> list[str]:
    """Extract absolute, defragmented links from an HTML document."""

    soup = BeautifulSoup(html, "html.parser")
    links: list[str] = []
    for anchor in soup.find_all("a", href=True):
        href = anchor.get("href", "")
        if href.startswith(("mailto:", "tel:", "javascript:")):
            continue
        absolute = urldefrag(urljoin(base_url, href))[0]
        if absolute.startswith(("http://", "https://")):
            links.append(absolute)
    return list(dict.fromkeys(links))


def extract_link_items(html: str, base_url: str) -> list[dict[str, str]]:
    """Extract absolute links with visible anchor text."""

    soup = BeautifulSoup(html, "html.parser")
    items: list[dict[str, str]] = []
    for anchor in soup.find_all("a", href=True):
        href = anchor.get("href", "")
        if href.startswith(("mailto:", "tel:", "javascript:")):
            continue
        absolute = urldefrag(urljoin(base_url, href))[0]
        if absolute.startswith(("http://", "https://")):
            items.append({"url": absolute, "text": clean_whitespace(anchor.get_text(" "))})
    return items


def extract_title(html: str) -> str:
    """Extract the HTML title text."""

    soup = BeautifulSoup(html, "html.parser")
    title = soup.find("title")
    return clean_whitespace(title.get_text(" ")) if title else ""


def extract_emails(text: str) -> list[str]:
    """Extract public email addresses from text."""

    emails = [email.strip(".,;:()[]<>").lower() for email in EMAIL_RE.findall(text or "")]
    return sorted(set(emails))


def should_crawl_link(url: str) -> bool:
    """Return True for links likely to contain people, research, or contact info."""

    parsed = urlparse(url)
    path = f"{parsed.path} {parsed.query}".lower()
    if any(skip in path for skip in ("login", "signup", "linkedin.com", "facebook.com", "twitter.com")):
        return False
    return any(hint in path for hint in CRAWL_HINTS)


def crawl_seed(seed_url: str, depth: int, max_pages: int, delay: float) -> dict[str, str]:
    """Crawl internal relevant links from a seed URL and return URL to text."""

    if not seed_url or seed_url == "INSERT_URL_HERE":
        return {}
    seen: set[str] = set()
    texts: dict[str, str] = {}
    queue: deque[tuple[str, int]] = deque([(seed_url, 0)])
    while queue and len(texts) < max_pages:
        url, level = queue.popleft()
        if url in seen:
            continue
        seen.add(url)
        html = fetch_url(url, delay=delay)
        if not html:
            continue
        texts[url] = extract_clean_text(html)
        if level >= depth:
            continue
        for link in extract_links(html, url):
            if link in seen:
                continue
            if same_domain(seed_url, link) and should_crawl_link(link):
                queue.append((link, level + 1))
    return texts
