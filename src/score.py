"""Relevance scoring for extracted leads."""

from __future__ import annotations

from .config import MyContext
from .models import Lead


FIELD_TERMS = {
    "machine learning",
    "scientific machine learning",
    "ai for science",
    "robotics",
    "autonomous systems",
    "computational biology",
    "bioinformatics",
    "bioengineering",
    "particle physics",
    "cern",
    "scientific computing",
    "medical ai",
    "protein",
    "genomics",
}
APPROACHABLE_ROLES = {"phd", "postdoc", "postdoctoral", "assistant professor", "research engineer", "lab manager"}
ADMIN_TERMS = {"administrator", "secretary", "admin", "office", "hr"}


def score_lead(lead: Lead, my_context: MyContext) -> Lead:
    """Score a lead from 0 to 100 and attach a short explanation."""

    score = 0
    reasons: list[str] = []
    text = " ".join([lead.field, lead.role, lead.extracted_text, " ".join(lead.keywords)]).lower()

    if lead.lead_type == "person":
        score += 25
        reasons.append("real named researcher/person")
    elif lead.lead_type == "research_group":
        score += 15
        reasons.append("research group/lab lead")

    overlap = [term for term in FIELD_TERMS if term in text]
    if len(overlap) >= 2:
        score += 30
        reasons.append(f"strong field overlap ({', '.join(overlap[:4])})")
    elif overlap:
        score += 15
        reasons.append(f"some field overlap ({overlap[0]})")
    else:
        score -= 20
        reasons.append("no clear research overlap")

    role_text = lead.role.lower()
    if any(role in role_text for role in ("phd", "postdoc", "postdoctoral")):
        score += 15
        reasons.append("PhD/postdoc contact")
    if any(role in role_text for role in APPROACHABLE_ROLES):
        score += 20
        reasons.append("approachable role")
    elif "professor" in role_text or "founder" in role_text or "research lead" in role_text:
        score += 10
        reasons.append("senior or strategic contact")

    if lead.organization:
        score += 15
        reasons.append("target organization is strategically useful")

    if any(term in text for term in ("cern", "particle physics", "jet", "benchmark")):
        score += 15
        reasons.append("connects to CERN/physics ML background")

    if lead.contact_method == "email" and lead.contact_quality == "high":
        score += 20
        reasons.append("personal public email")
    elif lead.contact_method == "lab_email":
        score += 15
        reasons.append("lab/group email")
    elif lead.contact_method == "profile_url":
        score += 10
        reasons.append("profile URL contact path")
    elif lead.contact_method == "contact_form":
        score += 10
        reasons.append("contact form/page")
    elif lead.contact_method == "linkedin":
        score += 5
        reasons.append("public profile URL")
    else:
        score -= 10
        reasons.append("no usable contact method found")

    if lead.publications_or_projects:
        score += 10
        reasons.append("concrete project/publication visible")
    if any(part in lead.source_url.lower() for part in ("/publications", "/projects")):
        score += 10
        reasons.append("publication/project page exists")

    if any(term in text for term in ADMIN_TERMS):
        score -= 50
        reasons.append("may be administrative contact")
    if lead.lead_type == "administrative" or lead.contact_quality == "low" and lead.contact_method == "email":
        score -= 40
        reasons.append("generic admin contact")
    if lead.status == "filtered_navigation":
        score -= 100
        reasons.append("navigation/menu artifact")
    if any(term in lead.communication_notes.lower() for term in ("finance", "support", "admissions", "press")):
        score -= 100
        reasons.append("forbidden non-research contact")
    if "last updated 201" in text or "copyright 201" in text:
        score -= 10
        reasons.append("page may be outdated")

    lead.relevance_score = max(0, min(100, score))
    lead.priority_score = lead.relevance_score
    lead.priority_tier = _score_to_priority_tier(lead.relevance_score)
    lead.relevance_reason = "; ".join(reasons)
    return lead


def _score_to_priority_tier(score: int) -> str:
    if score >= 75:
        return "A"
    if score >= 50:
        return "B"
    return "C"


def explain_score(lead: Lead) -> str:
    """Return the score explanation."""

    return lead.relevance_reason
