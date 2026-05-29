"""Heuristic people, research-group, keyword, and project extraction."""

from __future__ import annotations

import re

from .models import Lead, Target
from .scrape import extract_emails
from .utils import clean_whitespace, generate_lead_id, normalize_email
from .validate import BAD_EMAIL_PREFIXES, is_navigation_artifact, is_preferred_people_page


ROLE_TERMS = (
    "phd student",
    "phd",
    "doctoral",
    "postdoc",
    "postdoctoral",
    "postdoctoral researcher",
    "research scientist",
    "research engineer",
    "assistant professor",
    "associate professor",
    "professor",
    "faculty",
    "lab manager",
    "founder",
    "research lead",
    "principal investigator",
    "group leader",
    "pi",
)
GROUP_TERMS = ("lab", "laboratory", "group", "center", "centre", "institute", "team")
ADMIN_PAGE_TERMS = (
    "karriere",
    "career",
    "jobs",
    "funding",
    "call",
    "news",
    "events",
    "press",
    "media",
    "alumni",
    "mission",
    "vision",
    "values",
    "international staff services",
    "contact us",
    "kontakt",
    "kontaktieren sie",
    "unsere informationen",
    "offizielle seite",
    "einfache sprache",
)
PERSON_NAME_RE = re.compile(
    r"\b((?:Dr\.?\s+|Prof\.?\s+|Professor\s+)?[A-Z][a-zA-Z.-]+(?:\s+[A-Z][a-zA-Z.-]+){1,3})\b"
)

KEYWORDS = (
    "scientific machine learning",
    "ai for science",
    "machine learning",
    "deep learning",
    "particle physics",
    "jet tagging",
    "cern",
    "computational biology",
    "bioinformatics",
    "bioengineering",
    "robotics",
    "autonomous systems",
    "computer vision",
    "scientific computing",
    "large-scale data",
    "medical ai",
    "protein",
    "genomics",
    "benchmarking",
)


def extract_people_from_text(text: str, source_url: str, target: Target) -> list[Lead]:
    """Extract conservative person/group candidates from page text."""

    clean_text = clean_whitespace(text)
    if _is_administrative_page(clean_text, source_url):
        return []
    emails = extract_emails(clean_text)
    keywords = extract_keywords(clean_text)
    projects = extract_projects_publications(clean_text)
    leads: list[Lead] = []

    for email in emails:
        normalized_email = normalize_email(email)
        context = _email_context(clean_text, email)
        if _is_bad_generic_email(normalized_email) and not _looks_like_group_email(normalized_email):
            continue
        resolved_name = _owner_name_from_email(normalized_email, context) or _owner_name_from_email(normalized_email, clean_text)
        name = resolved_name or _guess_name(context)
        role = _guess_role(context)
        lead_type = _guess_lead_type(name, role, context, normalized_email)
        if lead_type == "unknown":
            continue
        leads.append(
            _build_lead(
                name=name or _group_name_from_target(target),
                role=role or ("Research Group" if lead_type == "research_group" else ""),
                email=normalized_email,
                source_url=source_url,
                target=target,
                text=context or clean_text[:3000],
                keywords=keywords,
                projects=projects,
                lead_type=lead_type,
                owner_resolution=_owner_resolution_note(clean_text, name, normalized_email),
            )
        )

    if not leads and any(term in clean_text.lower() for term in ROLE_TERMS):
        name = _guess_name(clean_text[:1800])
        role = _guess_role(clean_text[:1800])
        if name or role:
            leads.append(
                _build_lead(
                    name=name or target.target_name,
                    role=role,
                    email="",
                    source_url=source_url,
                    target=target,
                    text=clean_text[:3000],
                    keywords=keywords,
                    projects=projects,
                    lead_type="person",
                    owner_resolution="two-word researcher name found on role/profile page",
                )
            )

    if not leads and is_preferred_people_page(source_url):
        name = _guess_name(clean_text[:1200])
        role = _guess_role(clean_text[:1200])
        if name:
            leads.append(
                _build_lead(
                    name=name,
                    role=role,
                    email="",
                    source_url=source_url,
                    target=target,
                    text=clean_text[:3000],
                    keywords=keywords,
                    projects=projects,
                    lead_type="person",
                    owner_resolution="two-word researcher name found on people/profile page",
                )
            )

    if not leads and _looks_like_research_group_page(clean_text, source_url, target):
        leads.append(
            _build_lead(
                name=_group_name_from_target(target),
                role="Research Group",
                email="",
                source_url=source_url,
                target=target,
                text=clean_text[:3000],
                keywords=keywords,
                projects=projects,
                lead_type="research_group",
                owner_resolution="lab page identified as research group",
            )
        )

    return [lead for lead in leads if not is_navigation_artifact(lead)]


def extract_keywords(text: str) -> list[str]:
    """Extract priority research keywords present in text."""

    lowered = text.lower()
    return [keyword for keyword in KEYWORDS if keyword in lowered]


def extract_projects_publications(text: str) -> list[str]:
    """Extract visible publication/project-like phrases conservatively."""

    candidates: list[str] = []
    patterns = [
        r"(?:Project|Publication|Paper|Research):\s*([^.;]{20,160})",
        r"(?:We work on|Our research focuses on)\s+([^.;]{20,160})",
    ]
    for pattern in patterns:
        candidates.extend(re.findall(pattern, text, flags=re.IGNORECASE))
    return [clean_whitespace(item) for item in candidates[:5]]


def _email_context(text: str, email: str, window: int = 900) -> str:
    idx = text.lower().find(email.lower())
    if idx < 0:
        return ""
    start = max(0, idx - window)
    end = min(len(text), idx + window)
    return clean_whitespace(text[start:end])


def _guess_name(text: str) -> str:
    blocked = {"Machine Learning", "Computer Science", "Research Group", "Contact Email"}
    for match in PERSON_NAME_RE.findall(text):
        cleaned = clean_whitespace(
            match.replace("Dr.", "").replace("Dr ", "").replace("Prof.", "").replace("Prof ", "").replace("Professor ", "")
        )
        lowered = cleaned.lower()
        if cleaned in blocked:
            continue
        if any(
            term in lowered
            for term in (
                "login",
                "search",
                "directory",
                "contact",
                "skip",
                "university",
                "institute",
                "for students",
                "for industry",
                "about",
                "news",
                "events",
                "symposia",
                "forum",
                "program",
                "urop",
                "technology",
                "computer science",
                "friday",
                "game nights",
                "aktuelles",
                "portrait",
                "zentrums",
                "krebs",
                "weltkrebstag",
                "tools",
                "tools list",
                "faculty",
                "positions",
                "fellows",
                "meeting",
                "dates",
                "collaborative",
                "learning",
                "dataset",
                "diversity",
                "robocup",
                "platform",
                "league",
                "courtesy",
                "affiliates",
                "special",
                "rwthmoodle",
                "intranet",
                "services",
                "dining",
                "electrical",
                "engineering",
                "excellence",
                "initiative",
                "student",
                "resources",
                "dissertation",
                "promotion",
                "promotionen",
                "veranstaltungskalender",
                "genderteam",
                "supported",
                "browsers",
                "application",
                "instructions",
                "tooltip",
                "parent",
                "home",
                "women",
                "committees",
                "bylaws",
                "awards",
                "official",
                "announcements",
                "institutions",
                "premium",
                "enterprise",
                "grade",
                "personal",
                "information",
                "protection",
                "studying",
                "abroad",
                "queen",
                "elizabeth",
                "prize",
                "education",
                "affiche",
                "forschungszentren",
                "direkt",
                "discover",
                "our",
            )
        ):
            continue
        if any(part.isupper() and len(part) > 1 for part in cleaned.split()):
            continue
        if len(cleaned) >= 5 and len(cleaned.split()) >= 2:
            return cleaned
    return ""


def _guess_role(text: str) -> str:
    lowered = text.lower()
    for term in ROLE_TERMS:
        if term in lowered:
            return term.title()
    return ""


def _build_lead(
    name: str,
    role: str,
    email: str,
    source_url: str,
    target: Target,
    text: str,
    keywords: list[str],
    projects: list[str],
    lead_type: str,
    owner_resolution: str = "",
) -> Lead:
    lead_id = generate_lead_id(email, source_url, name, target.target_name)
    return Lead(
        lead_id=lead_id,
        name=name,
        role=role,
        organization=target.target_name,
        country=target.country,
        field=", ".join(keywords) or target.field,
        email=email,
        profile_url=source_url,
        source_url=source_url,
        lead_type=lead_type,
        entity_type=lead_type,
        owner_resolution=owner_resolution,
        extracted_text=text,
        keywords=keywords,
        publications_or_projects=projects,
    )


def _guess_lead_type(name: str, role: str, context: str, email: str) -> str:
    if name or role:
        return "person"
    lowered = context.lower()
    if _looks_like_group_email(email) or any(term in lowered for term in GROUP_TERMS):
        return "research_group"
    return "unknown"


def _looks_like_group_email(email: str) -> bool:
    local = email.split("@", 1)[0]
    tokens = [token for token in re.split(r"[^a-z0-9]+", local) if token]
    return any(token in {"lab", "group", "research", "robotics", "bio", "ai", "ml", "physics", "computing"} for token in tokens)


def _is_bad_generic_email(email: str) -> bool:
    return email.startswith(BAD_EMAIL_PREFIXES)


def _looks_like_research_group_page(text: str, source_url: str, target: Target) -> bool:
    lowered = f"{text[:1500]} {source_url} {target.target_type}".lower()
    has_group = any(term in lowered for term in GROUP_TERMS)
    has_research = any(term in lowered for term in ("research", "publications", "projects", "people", "team"))
    return has_group and has_research


def _group_name_from_target(target: Target) -> str:
    return target.target_name


def _is_administrative_page(text: str, source_url: str) -> bool:
    lowered = source_url.lower()
    return any(term in lowered for term in ADMIN_PAGE_TERMS)


def _owner_name_from_email(email: str, context: str) -> str:
    local = email.split("@", 1)[0]
    parts = [part for part in re.split(r"[^a-zA-Z]+", local) if len(part) > 1]
    if len(parts) < 2:
        return ""
    candidate = " ".join(part.capitalize() for part in parts[:3])
    if _name_appears_near_email(candidate, context):
        return _canonical_name_from_context(candidate, context)
    return candidate if _looks_like_person_candidate(candidate) else ""


def _name_appears_near_email(candidate: str, context: str) -> bool:
    lowered = context.lower()
    parts = candidate.lower().split()
    return all(part in lowered for part in parts[:2])


def _canonical_name_from_context(candidate: str, context: str) -> str:
    parts = candidate.split()
    pattern = r"\b(" + r"\s+".join(re.escape(part) for part in parts) + r")\b"
    match = re.search(pattern, context, flags=re.IGNORECASE)
    if match:
        name = clean_whitespace(match.group(1))
        for role_term in ("Professor", "Postdoc", "PhD", "Doctoral", "Researcher", "Manager"):
            name = re.sub(rf"\s+{role_term}$", "", name, flags=re.IGNORECASE)
        return clean_whitespace(name)
    return candidate


def _looks_like_person_candidate(name: str) -> bool:
    lowered = name.lower()
    if any(term in lowered for term in ADMIN_PAGE_TERMS):
        return False
    return len(name.split()) >= 2 and all(part[:1].isupper() for part in name.split()[:2])


def _owner_resolution_note(page_text: str, name: str, email: str) -> str:
    title = page_text[:80].strip()
    if email and name:
        return f"page_title = {title}; resolved_person = {name}; personal email matched to researcher name"
    return ""
