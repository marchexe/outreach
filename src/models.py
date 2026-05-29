"""Pydantic data models for targets and leads."""

from __future__ import annotations

from pydantic import BaseModel, Field


class Target(BaseModel):
    """A search target such as a university lab, institute, or company."""

    target_name: str
    target_type: str = ""
    country: str = ""
    field: str = ""
    priority: str = ""
    notes: str = ""
    seed_url: str = ""


class Lead(BaseModel):
    """A public contact lead extracted from a target."""

    lead_id: str = ""
    name: str = ""
    display_name: str = ""
    role: str = ""
    organization: str = ""
    country: str = ""
    field: str = ""
    email: str = ""
    profile_url: str = ""
    source_url: str = ""
    lead_type: str = "unknown"
    entity_type: str = "unknown"
    entity_confidence: int = 0
    entity_reason: str = ""
    owner_resolution: str = ""
    contact_method: str = "unknown"
    contact_value: str = ""
    contact_quality: str = "low"
    communication_notes: str = ""
    extracted_text: str = Field(default="", exclude=True)
    keywords: list[str] = Field(default_factory=list)
    publications_or_projects: list[str] = Field(default_factory=list)
    relevance_score: int = 0
    relevance_reason: str = ""
    language: str = ""
    attachments: str = ""
    personalization: str = ""
    personalization_confidence: str = "low"
    research_topics: list[str] = Field(default_factory=list)
    why_relevant: str = ""
    potential_contribution: list[str] = Field(default_factory=list)
    personalization_hook: str = ""
    recent_projects: list[str] = Field(default_factory=list)
    priority_score: int = 0
    priority_tier: str = ""
    draft_email: str = ""
    suggested_subject: str = ""
    outreach_draft_linkedin: str = ""
    outreach_draft_email: str = ""
    outreach_draft_email_en: str = ""
    outreach_draft_email_de: str = ""
    status: str = "needs_review"
    notes: str = ""


class SearchResult(BaseModel):
    """A candidate URL returned by a search provider or crawler."""

    title: str = ""
    url: str
    snippet: str = ""
    source: str = ""
