"""Lead validation and contact quality classification."""

from __future__ import annotations

import re
import unicodedata
from urllib.parse import urlparse

from .models import Lead


NAVIGATION_TERMS = {
    "login",
    "search",
    "directory",
    "contact",
    "skip",
    "navigation",
    "footer",
    "menu",
    "about",
    "students",
    "industry",
    "news",
    "events",
    "symposia",
    "forum",
    "program",
    "urop",
    "technology",
    "computer science",
    "friday",
    "game",
    "nights",
    "aktuelles",
    "portrait",
    "zentrums",
    "krebs",
    "weltkrebstag",
    "tools",
    "list",
    "foundation",
    "models",
    "schmidt",
    "sciences",
    "alumni",
    "unsere",
    "informationen",
    "kontaktieren",
    "sie",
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
}
ADMIN_PAGE_TERMS = {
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
}
ADMIN_TERMS = {
    "administrator",
    "administrative",
    "secretary",
    "office",
    "finance",
    "billing",
    "support",
    "admissions",
    "press",
    "media",
    "hr",
    "careers",
    "jobs",
    "webmaster",
}
BAD_EMAIL_PREFIXES = (
    "admin@",
    "info@",
    "support@",
    "webmaster@",
    "finance@",
    "press@",
    "media@",
    "admissions@",
    "hr@",
    "careers@",
    "jobs@",
    "noreply@",
    "no-reply@",
    "promotionen@",
)
BAD_EMAIL_PARTS = (
    "finance",
    "billing",
    "webmaster",
    "support",
    "admissions",
    "press",
    "media",
    "newsletter",
    "news",
    "comms",
    "communications",
    "promotionen",
    "dissertation",
)
LAB_EMAIL_PARTS = (
    "lab",
    "group",
    "research",
    "robotics",
    "bio",
    "ai",
    "ml",
    "physics",
    "computing",
)
PERSON_ROLE_TERMS = (
    "phd",
    "doctoral",
    "postdoc",
    "postdoctoral",
    "research scientist",
    "research engineer",
    "assistant professor",
    "associate professor",
    "professor",
    "faculty",
    "principal investigator",
)
RESEARCH_GROUP_TERMS = ("lab", "laboratory", "group", "center", "centre", "institute", "team")
PREFERRED_PAGE_PARTS = (
    "/people",
    "/team",
    "/members",
    "/lab-members",
    "/researchers",
    "/person",
    "/faculty",
)


def validate_lead(lead: Lead) -> bool:
    """Return True when a lead is a plausible researcher/group with a usable contact path."""

    classify_lead_type(lead)
    classify_contact(lead)
    classify_entity(lead)

    if is_navigation_artifact(lead):
        lead.status = "filtered_navigation"
        lead.communication_notes = _append_note(lead.communication_notes, "Rejected navigation/menu artifact.")
        return False
    if is_hard_admin_contact(lead):
        lead.status = "filtered_admin"
        lead.communication_notes = _append_note(lead.communication_notes, "Rejected administrative or non-research contact.")
        return False
    if lead.entity_type not in {"person", "research_group"}:
        lead.status = "filtered_unknown"
        lead.communication_notes = _append_note(lead.communication_notes, "No clear evidence of a person or research group.")
        return False
    if lead.entity_type == "person" and lead.entity_confidence < 80:
        lead.status = "filtered_unknown"
        lead.communication_notes = _append_note(lead.communication_notes, "Person entity confidence below 80.")
        return False
    if lead.entity_type == "research_group" and lead.entity_confidence < 70:
        lead.status = "filtered_unknown"
        lead.communication_notes = _append_note(lead.communication_notes, "Research group entity confidence below 70.")
        return False
    if lead.contact_method == "unknown":
        lead.status = "needs_contact_research"
        lead.communication_notes = _append_note(lead.communication_notes, "Potential lead, but no usable contact method found.")
        return False
    return lead.contact_quality in {"high", "medium", "low"}


def classify_entity(lead: Lead) -> None:
    """Set entity type, confidence, and evidence reason."""

    text = f"{lead.name} {lead.role} {lead.email} {lead.source_url} {lead.owner_resolution}".lower()
    if _is_admin_page_or_entity(lead):
        lead.entity_type = "administrative"
        lead.lead_type = "administrative"
        lead.entity_confidence = 0
        lead.entity_reason = "administrative page/contact detected"
        return

    if _looks_like_person_name(lead.name) and _has_person_evidence(lead):
        lead.entity_type = "person"
        lead.lead_type = "person"
        lead.entity_confidence = 90 if lead.email else 80
        if lead.email and "resolved_person" in lead.owner_resolution:
            lead.entity_reason = "personal email matched to researcher name"
        elif any(term in text for term in PERSON_ROLE_TERMS):
            lead.entity_reason = "two-word researcher name + research role evidence"
        else:
            lead.entity_reason = "two-word researcher name + university/profile page"
        return

    if _looks_like_research_group_entity(lead):
        lead.entity_type = "research_group"
        lead.lead_type = "research_group"
        lead.entity_confidence = 75
        lead.entity_reason = "lab page identified as research group"
        return

    if _looks_like_organization_entity(lead):
        lead.entity_type = "organization"
        lead.lead_type = "unknown"
        lead.entity_confidence = 50
        lead.entity_reason = "organization-like entity, not a person"
        return

    lead.entity_type = "unknown"
    lead.lead_type = "unknown"
    lead.entity_confidence = 0
    lead.entity_reason = "insufficient person/group evidence"


def classify_lead_type(lead: Lead) -> None:
    """Set lead_type to person, research_group, administrative, or unknown."""

    name = (lead.name or "").strip()
    role = (lead.role or "").lower()
    identity_text = f"{lead.name} {lead.role} {lead.email} {lead.source_url}".lower()

    if any(term in identity_text for term in ADMIN_TERMS):
        lead.lead_type = "administrative"
        return
    if any(term in identity_text for term in RESEARCH_GROUP_TERMS):
        lead.lead_type = "research_group"
        return
    if _looks_like_person_name(name) or any(term in role for term in PERSON_ROLE_TERMS):
        lead.lead_type = "person"
        return
    lead.lead_type = "unknown"


def classify_contact(lead: Lead) -> None:
    """Populate contact method, value, quality, and notes."""

    email = (lead.email or "").strip().lower()
    source_url = lead.source_url or lead.profile_url
    url_lower = source_url.lower()

    if email:
        local = email.split("@", 1)[0]
        if _is_forbidden_email(email):
            lead.contact_method = "email"
            lead.contact_value = email
            lead.contact_quality = "low"
            lead.communication_notes = _append_note(lead.communication_notes, "Generic/admin email detected.")
            return
        if any(part in local for part in LAB_EMAIL_PARTS):
            lead.contact_method = "lab_email"
            lead.contact_value = email
            lead.contact_quality = "high"
            lead.communication_notes = _append_note(lead.communication_notes, "Research lab/group email.")
            return
        lead.contact_method = "email"
        lead.contact_value = email
        lead.contact_quality = "high" if lead.lead_type == "person" else "medium"
        lead.communication_notes = _append_note(lead.communication_notes, "Personal or research-related public email.")
        return

    if "linkedin.com/in/" in url_lower:
        lead.contact_method = "linkedin"
        lead.contact_value = source_url
        lead.contact_quality = "medium"
        lead.communication_notes = _append_note(lead.communication_notes, "Public LinkedIn URL found; do not scrape LinkedIn.")
        return
    if "contact" in url_lower or "form" in url_lower:
        lead.contact_method = "contact_form"
        lead.contact_value = source_url
        lead.contact_quality = "medium"
        lead.communication_notes = _append_note(lead.communication_notes, "Contact page or form URL.")
        return
    if source_url and (_is_preferred_or_profile_url(source_url) or _looks_like_person_profile_url(lead, source_url)):
        lead.contact_method = "profile_url"
        lead.contact_value = source_url
        lead.contact_quality = "medium"
        lead.communication_notes = _append_note(lead.communication_notes, "Personal/lab profile URL.")
        return

    lead.contact_method = "unknown"
    lead.contact_value = ""
    lead.contact_quality = "low"


def is_navigation_artifact(lead: Lead) -> bool:
    """Detect menu/header/footer fragments that should never be leads."""

    name = (lead.name or "").strip().lower()
    if len(name) < 5:
        return True
    if any(term in name for term in NAVIGATION_TERMS):
        return True
    if name in {"home", "about", "people", "research", "publications", "events"}:
        return True
    return False


def is_hard_admin_contact(lead: Lead) -> bool:
    """Detect administrative contacts that should be removed before scoring."""

    email = (lead.email or "").strip().lower()
    text = f"{lead.name} {lead.role} {lead.email} {lead.source_url}".lower()
    if email and _is_forbidden_email(email):
        return True
    if lead.lead_type == "administrative" or lead.entity_type == "administrative":
        return True
    return any(term in text for term in ("finance", "billing", "admissions", "press office", "media relations")) or any(
        term in text for term in ADMIN_PAGE_TERMS
    )


def is_potentially_useful(lead: Lead) -> bool:
    """Return True for leads worth keeping in scored output."""

    return (
        lead.entity_type in {"person", "research_group"}
        and lead.status != "needs_contact_research"
        and lead.contact_quality in {"high", "medium", "low"}
        and not is_navigation_artifact(lead)
        and not is_hard_admin_contact(lead)
    )


def is_outreach_ready(lead: Lead) -> bool:
    """Return True when a lead has enough contact quality for draft export."""

    return is_potentially_useful(lead) and lead.contact_quality in {"high", "medium"}


def is_preferred_people_page(url: str) -> bool:
    """Return True for URLs likely to contain researcher profiles."""

    path = urlparse(url).path.lower()
    return any(part in path for part in PREFERRED_PAGE_PARTS)


def _looks_like_person_name(name: str) -> bool:
    parts = [part for part in name.replace(".", " ").split() if part]
    if len(parts) < 2 or len(name) < 5:
        return False
    blocked = NAVIGATION_TERMS | {"department", "university", "institute", "laboratory", "center", "centre"}
    if any(part.lower() in blocked for part in parts):
        return False
    if any(part.isupper() and len(part) > 1 for part in parts):
        return False
    return all(part[:1].isupper() for part in parts[:2])


def _has_person_evidence(lead: Lead) -> bool:
    text = f"{lead.role} {lead.source_url} {lead.contact_value} {lead.owner_resolution}".lower()
    if lead.email and "." in lead.email.split("@", 1)[0] and "resolved_person" in lead.owner_resolution:
        return True
    if any(term in text for term in PERSON_ROLE_TERMS) and _url_contains_name_token(lead):
        return True
    if any(term in text for term in ("orcid.org", "scholar.google", "github.com", "/person/", "/profile")) and _url_contains_name_token(lead):
        return True
    return False


def _looks_like_research_group_entity(lead: Lead) -> bool:
    text = f"{lead.name} {lead.role} {lead.source_url} {lead.email}".lower()
    if any(term in text for term in ("funding", "career", "karriere", "alumni", "mission", "values")):
        return False
    return any(term in text for term in RESEARCH_GROUP_TERMS) and not _looks_like_person_name(lead.name)


def _looks_like_organization_entity(lead: Lead) -> bool:
    text = f"{lead.name} {lead.source_url}".lower()
    return any(term in text for term in ("sciences", "foundation", "institute", "university", "department", "organization"))


def _url_contains_name_token(lead: Lead) -> bool:
    """Return True when a profile URL appears tied to the lead's name."""

    url = _identity_text(f"{lead.source_url} {lead.profile_url}")
    name_parts = [_identity_text(part) for part in lead.name.split() if len(part) > 1]
    if len(name_parts) < 2:
        return False
    first, last = name_parts[0], name_parts[-1]
    compact = "".join(name_parts)
    return (
        compact in url
        or (first in url and last in url)
        or last in url
    )


def _identity_text(value: str) -> str:
    value = (
        value.lower()
        .replace("ä", "ae")
        .replace("ö", "oe")
        .replace("ü", "ue")
        .replace("ß", "ss")
    )
    value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "", value)


def _is_admin_page_or_entity(lead: Lead) -> bool:
    text = f"{lead.name} {lead.role} {lead.email} {lead.source_url}".lower()
    return any(term in text for term in ADMIN_PAGE_TERMS)


def _is_forbidden_email(email: str) -> bool:
    if email.startswith(BAD_EMAIL_PREFIXES):
        return not _is_allowed_lab_email(email)
    return any(part in email for part in BAD_EMAIL_PARTS) and not _is_allowed_lab_email(email)


def _is_allowed_lab_email(email: str) -> bool:
    local = email.split("@", 1)[0]
    tokens = [token for token in re.split(r"[^a-z0-9]+", local) if token]
    return any(token in LAB_EMAIL_PARTS for token in tokens)


def _is_preferred_or_profile_url(url: str) -> bool:
    parsed = urlparse(url)
    path = parsed.path.lower()
    host = parsed.netloc.lower()
    if any(part in path for part in PREFERRED_PAGE_PARTS):
        return True
    return any(host_part in host for host_part in ("scholar.google", "orcid.org", "github.io", "github.com"))


def _looks_like_person_profile_url(lead: Lead, url: str) -> bool:
    if lead.lead_type != "person":
        return False
    parsed = urlparse(url)
    path = parsed.path.strip("/")
    if not path or any(term in path.lower() for term in ("contact", "news", "events", "calendar", "login", "search")):
        return False
    return True


def _append_note(existing: str, note: str) -> str:
    if not existing:
        return note
    if note in existing:
        return existing
    return f"{existing} {note}"
