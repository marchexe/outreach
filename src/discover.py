"""People/team page discovery before lead extraction."""

from __future__ import annotations

from dataclasses import dataclass
import re
from urllib.parse import urlparse

from .models import Target
from .scrape import extract_link_items, extract_title, fetch_url
from .utils import same_domain


PEOPLE_TERMS = (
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
)
RESEARCH_PROJECT_TERMS = (
    "foundation model",
    "foundation-model",
    "initiative",
    "research project",
)
PRIORITY_PATHS = (
    "/people",
    "/team",
    "/members",
    "/lab-members",
    "/group",
    "/faculty",
    "/staff",
    "/students",
    "/postdocs",
    "/researchers",
)
BAD_PAGE_TERMS = ("login", "search", "contact", "news", "events", "calendar")
TITLE_TERMS = ("lab", "team", "people")


@dataclass(frozen=True)
class DiscoveredPage:
    """A ranked page candidate for people/member extraction."""

    target_name: str
    page_url: str
    page_type: str
    score: int
    reason: str
    link_text: str = ""


def discover_people_pages(target: Target, max_pages: int = 30, delay: float = 2.0) -> list[DiscoveredPage]:
    """Fetch seed URL, rank internal people/team/member links, and return top pages."""

    if not target.seed_url or target.seed_url == "INSERT_URL_HERE":
        return []
    seed_html = fetch_url(target.seed_url, delay=delay)
    if not seed_html:
        return []

    seed_title = extract_title(seed_html)
    candidates: dict[str, tuple[str, str]] = {
        target.seed_url: ("seed", seed_title),
    }
    for item in extract_link_items(seed_html, target.seed_url):
        url = item["url"]
        if same_domain(target.seed_url, url) or _looks_like_person_link_text(item.get("text", "")):
            candidates[url] = (item.get("text", ""), "")

    scored: list[DiscoveredPage] = []
    for url, (link_text, title) in candidates.items():
        page = score_people_page(target.target_name, url, link_text, title)
        if page.score > 0:
            scored.append(page)

    scored.sort(key=lambda page: (page.score, _priority_path_rank(page.page_url)), reverse=True)
    return scored[:max_pages]


def score_people_page(target_name: str, url: str, link_text: str = "", title: str = "") -> DiscoveredPage:
    """Score one page candidate and explain why it was selected."""

    score = 0
    reasons: list[str] = []
    lowered_url = url.lower()
    lowered_text = (link_text or "").lower()
    lowered_title = (title or "").lower()
    page_type = "other"

    if any(term in lowered_url for term in PEOPLE_TERMS):
        score += 30
        reasons.append("URL contains people/team/member term")
        page_type = "people"
    if any(term in lowered_text for term in PEOPLE_TERMS):
        score += 20
        reasons.append("link text contains people/team/member term")
        page_type = "people"
    if _looks_like_person_link_text(link_text):
        score += 25
        reasons.append("link text looks like a person/member name")
        page_type = "person_profile"
    if any(term in lowered_title for term in TITLE_TERMS):
        score += 10
        reasons.append("page title contains lab/team/people")
    if any(term in lowered_url or term in lowered_text for term in RESEARCH_PROJECT_TERMS):
        score += 80
        reasons.append("research project link may contain researcher ownership/contact")
        page_type = "research_project"
    if any(term in lowered_url for term in BAD_PAGE_TERMS):
        score -= 50
        reasons.append("URL contains low-value navigation/contact term")

    return DiscoveredPage(
        target_name=target_name,
        page_url=url,
        page_type=page_type,
        score=score,
        reason="; ".join(reasons) or "no people-page signal",
        link_text=link_text,
    )


def _priority_path_rank(url: str) -> int:
    path = urlparse(url).path.lower()
    for index, priority_path in enumerate(PRIORITY_PATHS):
        if priority_path in path:
            return len(PRIORITY_PATHS) - index
    return 0


RESEARCHER_ROLE_TERMS = (
    "professor",
    "principal investigator",
    "group leader",
    "research scientist",
    "research engineer",
    "postdoctoral researcher",
    "postdoc",
    "assistant professor",
    "associate professor",
    "senior scientist",
    "scientist",
    "engineer",
    "researcher",
)

LOW_PRIORITY_ROLE_TERMS = (
    "phd",
    "doctoral researcher",
    "ph.d",
    "student",
)

EXCLUDE_ROLE_TERMS = (
    "administrative",
    "secretary",
    "admin",
    "hr",
    "marketing",
    "communications",
    "press",
    "alumni",
    "support",
    "operations",
)


def extract_researcher_profile_links(html: str, base_url: str) -> list[dict[str, str]]:
    items = extract_link_items(html, base_url)
    candidates: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in items:
        url = item["url"]
        text = item.get("text", "")
        score = _score_researcher_link(url, text)
        if score <= 0 or url in seen:
            continue
        seen.add(url)
        candidates.append({"url": url, "text": text, "score": score})
    candidates.sort(key=lambda item: item["score"], reverse=True)
    return candidates


def select_top_researcher_profiles(links: list[dict[str, str]], max_profiles: int = 3) -> list[str]:
    return [item["url"] for item in links[:max_profiles]]


def _score_researcher_link(url: str, link_text: str) -> int:
    lowered_text = (link_text or "").lower()
    lowered_url = url.lower()
    if any(term in lowered_text for term in EXCLUDE_ROLE_TERMS):
        return 0
    score = 0
    if _looks_like_person_link_text(link_text):
        score += 40
    if any(term in lowered_text for term in RESEARCHER_ROLE_TERMS):
        score += 40
    if any(term in lowered_text for term in LOW_PRIORITY_ROLE_TERMS):
        score += 10
    if any(term in lowered_url for term in ("/people/", "/person/", "/faculty/", "/staff/", "/team/", "/members/", "/profiles/")):
        score += 20
    if "linkedin.com/in/" in lowered_url or "orcid.org" in lowered_url or "scholar.google" in lowered_url:
        score += 10
    if any(term in lowered_text for term in ("professor", "research scientist", "research engineer", "postdoc", "associate professor", "assistant professor")):
        score += 20
    if any(term in lowered_text for term in EXCLUDE_ROLE_TERMS):
        score -= 100
    return score


def _looks_like_person_link_text(text: str) -> bool:
    cleaned = (text or "").strip()
    if len(cleaned) < 5:
        return False
    if any(
        term in cleaned.lower()
        for term in (
            "interview",
            "published",
            "research",
            "contact",
            "news",
            "students",
            "members",
            "industry",
            "resources",
            "hospital",
            "center",
            "centre",
            "genome",
            "institute",
            "university",
            "program",
        )
    ):
        return False
    cleaned = re.sub(r"^(Prof\.?\s+Dr\.?|Prof\.?|Dr\.?)\s+", "", cleaned).strip()
    parts = cleaned.split()
    if len(parts) < 2 or len(parts) > 4:
        return False
    return all(part[:1].isupper() for part in parts[:2])
