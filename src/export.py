"""CSV loading and saving."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from .discover import DiscoveredPage
from .models import Lead, Target


OUTPUT_COLUMNS = [
    "name",
    "role",
    "organization",
    "country",
    "email",
    "profile_url",
    "research_topics",
    "recent_projects",
    "why_relevant",
    "potential_contribution",
    "personalization_hook",
    "priority_score",
    "priority_tier",
    "draft_email",
]

RAW_COLUMNS = [
    "lead_id",
    "name",
    "display_name",
    "role",
    "organization",
    "country",
    "field",
    "email",
    "profile_url",
    "source_url",
    "lead_type",
    "entity_type",
    "entity_confidence",
    "entity_reason",
    "owner_resolution",
    "contact_method",
    "contact_value",
    "contact_quality",
    "communication_notes",
    "keywords",
    "publications_or_projects",
    "relevance_score",
    "relevance_reason",
    "language",
    "attachments",
    "personalization",
    "personalization_confidence",
    "suggested_subject",
    "outreach_draft_linkedin",
    "outreach_draft_email",
    "outreach_draft_email_en",
    "outreach_draft_email_de",
    "status",
    "notes",
]


def load_targets(path: str | Path) -> list[Target]:
    """Load targets from a CSV file."""

    df = pd.read_csv(path).fillna("")
    return [Target(**row.to_dict()) for _, row in df.iterrows()]


def save_csv(leads: list[Lead], path: str | Path) -> None:
    """Save Google Sheets-ready outreach CSV."""

    output_path = Path(path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    for lead in leads:
        rows.append(
            {
                "name": lead.name,
                "role": lead.role,
                "organization": lead.organization,
                "country": lead.country,
                "email": lead.email,
                "profile_url": lead.profile_url,
                "research_topics": "; ".join(lead.research_topics) if lead.research_topics else "",
                "recent_projects": "; ".join(lead.recent_projects) if lead.recent_projects else "",
                "why_relevant": lead.why_relevant,
                "potential_contribution": "; ".join(lead.potential_contribution) if lead.potential_contribution else "",
                "personalization_hook": lead.personalization_hook,
                "priority_score": lead.priority_score,
                "priority_tier": lead.priority_tier,
                "draft_email": lead.draft_email,
            }
        )
    pd.DataFrame(rows, columns=OUTPUT_COLUMNS).to_csv(output_path, index=False)


def filter_leads_for_export(leads: list[Lead]) -> tuple[list[Lead], list[dict[str, str]]]:
    """Strict final filtering: return (kept_leads, rejected_info).

    `rejected_info` is a list of dicts with keys: `name`, `organization`, `reject_reason`.
    """
    reject_phrases = {
        "environmental science",
        "staff portal",
        "strategic plan",
        "org charts",
        "apps",
        "cskickstart",
        "theoretical physics",
        "adjunct professor",
        "enigmatic",
        "responders",
        "faculty",
        "students",
        "projects",
        "events",
        "contact",
        "portal",
        "program",
        "department",
        "laboratory",
        "science",
        "engineering",
    }
    bad_greeting_words = {"environmental", "staff", "physics", "strategic", "org", "apps", "adjunct"}

    kept: list[Lead] = []
    rejected: list[dict[str, str]] = []
    for lead in leads:
        name = (lead.name or "").strip()
        lname = name.lower()
        parts = [p for p in name.split() if p]

        reason_parts: list[str] = []
        if len(parts) < 2:
            reason_parts.append("name has fewer than two words")
        if any(phrase in lname for phrase in reject_phrases):
            matches = [phrase for phrase in reject_phrases if phrase in lname]
            reason_parts.append("contains reject phrase(s): " + ", ".join(matches))
        if parts:
            first = parts[0].lower()
            if any(first.startswith(bg) for bg in bad_greeting_words):
                reason_parts.append(f"first token '{first}' would make a bad greeting")
        if len(name) > 60 and any(k in lname for k in ("department", "laboratory", "program", "portal")):
            reason_parts.append("likely a department or long page title")

        if reason_parts:
            rejected.append({"name": name, "organization": lead.organization or "", "reject_reason": "; ".join(reason_parts)})
            continue
        kept.append(lead)

    return kept, rejected


def save_rejected_csv(path: str | Path, rejected: list[dict[str, str]]) -> None:
    output_path = Path(path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    import pandas as pd

    df = pd.DataFrame(rejected, columns=("name", "organization", "reject_reason"))
    df.to_csv(output_path, index=False)


def save_raw_csv(leads: list[Lead], path: str | Path) -> None:
    """Save a fuller intermediate CSV for debugging and review."""

    output_path = Path(path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    rows = [lead.model_dump(exclude={"extracted_text"}) for lead in leads]
    pd.DataFrame(rows, columns=RAW_COLUMNS).to_csv(output_path, index=False)


def save_discovered_pages(pages: list[DiscoveredPage], path: str | Path) -> None:
    """Save discovered people/team pages for debugging discovery quality."""

    output_path = Path(path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    columns = ["target_name", "page_url", "page_type", "score", "reason"]
    rows = [
        {
            "target_name": page.target_name,
            "page_url": page.page_url,
            "page_type": page.page_type,
            "score": page.score,
            "reason": page.reason,
        }
        for page in pages
    ]
    pd.DataFrame(rows, columns=columns).to_csv(output_path, index=False)
