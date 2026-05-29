"""Personalization and outreach draft generation."""

from __future__ import annotations

import re

from .config import MyContext, Settings, load_prompt
from .models import Lead
from .utils import clean_whitespace


LANGUAGE_EN = "en"
LANGUAGE_DE = "de"


def choose_language(lead: Lead, my_context: MyContext | None = None, force_language: str | None = None) -> str:
    """Choose outreach language from a lead country, with optional CLI override."""

    if force_language in {LANGUAGE_EN, LANGUAGE_DE}:
        return force_language
    context = my_context or MyContext()
    country = (lead.country or "").strip().lower()
    german_countries = {item.lower() for item in context.preferred_german_countries}
    return LANGUAGE_DE if country in german_countries else LANGUAGE_EN


def generate_personalization(lead: Lead, my_context: MyContext) -> Lead:
    """Generate a short, evidence-aware personalization paragraph."""

    _set_personalization(lead, LANGUAGE_EN)
    return lead


def build_research_profile(lead: Lead, my_context: MyContext) -> Lead:
    """Populate scouting fields for researcher recommendation export."""

    topics = _research_topics(lead, my_context)
    lead.research_topics = topics
    lead.recent_projects = _recent_projects(lead)
    lead.potential_contribution = list(my_context.contributions)
    lead.personalization_hook = _personalization_hook(lead)
    lead.why_relevant = _why_relevant(lead, topics)
    lead.draft_email = _build_draft_email(lead, my_context)
    lead.priority_score = lead.relevance_score
    lead.priority_tier = _priority_tier(lead.priority_score)
    return lead


def _research_topics(lead: Lead, my_context: MyContext) -> list[str]:
    topics: list[str] = []
    if lead.field:
        topics.extend([item.strip() for item in lead.field.split(",") if item])
    for keyword in lead.keywords:
        if keyword not in topics:
            topics.append(keyword)
    if not topics and my_context.interests:
        topics.extend(list(my_context.interests)[:3])
    return topics[:6]


def _recent_projects(lead: Lead) -> list[str]:
    if lead.publications_or_projects:
        return lead.publications_or_projects[:3]
    candidates: list[str] = []
    text = lead.extracted_text or ""
    patterns = [
        r"(?:project|publication|paper|study|work|collaboration)[^\n\r]{10,120}",
        r"(?:we (?:work|research|focus) on)[^\n\r]{10,120}",
    ]
    for pattern in patterns:
        for match in re.findall(pattern, text, flags=re.IGNORECASE):
            cleaned = clean_whitespace(match)
            if cleaned not in candidates:
                candidates.append(cleaned)
            if len(candidates) >= 3:
                return candidates[:3]
    return candidates[:3]


def _why_relevant(lead: Lead, topics: list[str]) -> str:
    reasons: list[str] = []
    if topics:
        reasons.append(f"Research alignment around {', '.join(topics[:3])}")
    if lead.role:
        role_text = lead.role.strip()
        reasons.append(f"{role_text} at {lead.organization}" if lead.organization else role_text)
    if lead.recent_projects:
        reasons.append(f"Recent work includes {lead.recent_projects[0]}")
    if lead.contact_quality in {"high", "medium"}:
        reasons.append("Useful contact path available")
    if lead.relevance_reason:
        reasons.append(lead.relevance_reason)
    return ". ".join(reasons).strip()


def _personalization_hook(lead: Lead) -> str:
    if lead.recent_projects:
        project = lead.recent_projects[0]
        topics = ", ".join(lead.research_topics[:2]) if lead.research_topics else "your research area"
        return f"I was particularly interested in your recent work on {project}, which seems closely tied to {topics}."
    if lead.research_topics:
        return f"I noticed your research on {', '.join(lead.research_topics[:2])}, which fits well with my CERN ML experience in particle physics." 
    return f"I found your profile at {lead.profile_url} compelling given my background in CERN particle physics ML."


def _build_draft_email(lead: Lead, my_context: MyContext) -> str:
    greeting = _email_greeting(lead)
    opening = (
        f"Hi {lead.name.split()[0] if lead.name else 'there'},\n\n"
        f"I recently completed an ML internship at CERN working on Particle Transformer models for jet tagging, and I am now looking for a short research visit between {my_context.visit_window}.\n\n"
    )
    personalization = lead.personalization_hook
    if personalization and not personalization.endswith("."):
        personalization += "."
    research_line = ""
    if lead.research_topics:
        research_line = f"Your work on {', '.join(lead.research_topics[:2])}"
    if lead.recent_projects:
        project_text = lead.recent_projects[0]
        if research_line:
            research_line += f", especially {project_text}"
        else:
            research_line = f"Your recent work on {project_text}"
    if research_line:
        research_line += f" at {lead.organization}" if lead.organization else ""
        research_line += ".\n\n"
    contribution_line = (
        f"I believe I could contribute through {', '.join(my_context.contributions[:4])}, "
        "especially in Python-based ML experimentation, benchmarking, and scientific computing.\n\n"
    )
    ask_line = (
        "Would you be open to discussing a short visit or collaboration in your group? "
        "I would appreciate any advice on whether a July–August research visit could be possible.\n\n"
    )
    attachments = my_context.attachments_note_en if my_context.attachments_note_en else ""
    attachments_line = f"{attachments}\n\n" if attachments else ""
    closing = f"Best regards\n{my_context.sender_name}"
    draft = f"{greeting}\n\n{opening}"
    if personalization:
        draft += f"{personalization}\n\n"
    draft += research_line + contribution_line + ask_line + attachments_line + closing
    return _truncate_to_word_limit(draft, 200)


def _truncate_to_word_limit(text: str, max_words: int) -> str:
    words = text.split()
    if len(words) <= max_words:
        return text
    truncated = " ".join(words[:max_words]).rstrip()
    if not truncated.endswith("."):
        truncated += "."
    return truncated


def _email_greeting(lead: Lead) -> str:
    if lead.name:
        return f"Hi {lead.name.split()[0]},"
    return "Hi there,"


def _priority_tier(score: int) -> str:
    if score >= 75:
        return "A"
    if score >= 50:
        return "B"
    return "C"


def _set_personalization(lead: Lead, language: str) -> None:
    """Set personalization in the same language as the outreach email."""

    concrete = _specific_mention(lead)
    if language == LANGUAGE_DE:
        lead.personalization = _personalization_de(lead)
        lead.personalization_confidence = "medium" if concrete else "low"
        return
    if concrete:
        lead.personalization = f"I came across your work on {concrete}, which seems closely related to my interest in {lead.field or 'AI for science'}."
        lead.personalization_confidence = "medium"
    else:
        field = lead.field or "your group's research area"
        lead.personalization = f"I came across your group's work in {field} and thought it looked relevant to the research directions I am exploring next."
        lead.personalization_confidence = "low"
    return lead


def generate_outreach(
    lead: Lead,
    my_context: MyContext,
    settings: Settings,
    use_gemini: bool = False,
    force_language: str | None = None,
) -> Lead:
    """Generate outreach drafts with optional Gemini enhancement."""

    language = choose_language(lead, my_context, force_language)
    lead.language = language
    lead.display_name = resolve_display_name(lead)
    lead.attachments = _attachments_note(my_context, language)
    _set_personalization(lead, language)
    if use_gemini and settings.gemini_api_key:
        generated = _generate_with_gemini(lead, my_context, settings, language)
        if generated:
            _assign_draft(lead, generated, language)
            lead.suggested_subject = _subject(lead, language)
            return lead
        return fallback_template(lead, my_context, language)
    return fallback_template(lead, my_context, language)


def fallback_template(lead: Lead, my_context: MyContext, language: str | None = None) -> Lead:
    """Create deterministic outreach drafts without an LLM."""

    language = language or choose_language(lead, my_context)
    lead.language = language
    lead.display_name = resolve_display_name(lead)
    lead.attachments = _attachments_note(my_context, language)
    _set_personalization(lead, language)
    if language == LANGUAGE_DE:
        email = _fallback_template_de(lead, my_context)
    else:
        email = _fallback_template_en(lead, my_context)
    _assign_draft(lead, email, language)
    lead.suggested_subject = _subject(lead, language)
    return lead


def _fallback_template_en(lead: Lead, my_context: MyContext) -> str:
    greeting = _greeting(lead, LANGUAGE_EN)
    personalization = (
        lead.personalization
        or "I came across your group's work and thought it was relevant to what I am exploring next."
    )
    attachments = f"\n\n{lead.attachments}" if lead.attachments else ""
    email = (
        f"{greeting}\n\n"
        f"I recently completed an ML internship at CERN focused on machine learning for particle physics, "
        f"and I am now looking for a short-term research visit from {my_context.visit_window}.\n\n"
        f"{personalization} I would be happy to contribute through Python/ML work, benchmarking, data processing, "
        f"and research pipeline support, and I would also be motivated to help with papers/publications if useful.\n\n"
        "Would you perhaps know of any possibility to contribute to your group or a related group for a short period, "
        f"or have advice on who I could contact?{attachments}\n\n"
        f"Best regards\n{my_context.sender_name}"
    )
    return email


def _fallback_template_de(lead: Lead, my_context: MyContext) -> str:
    greeting = _greeting(lead, LANGUAGE_DE)
    personalization = _personalization_de(lead)
    attachments = f"\n\n{lead.attachments}" if lead.attachments else ""
    return (
        f"{greeting}\n\n"
        "ich habe vor kurzem ein ML-Praktikum am CERN abgeschlossen, mit Schwerpunkt auf Machine Learning "
        "für Teilchenphysik, Jet Tagging, Benchmarking und Python-basierten Forschungsworkflows. "
        f"Nun suche ich für den Zeitraum {my_context.visit_window_de} nach einer kurzen Möglichkeit, in einem Forschungsteam mitzuarbeiten.\n\n"
        f"{personalization} Ich könnte vor allem bei Python/ML-Experimenten, Benchmarking, Datenverarbeitung "
        "und Research-Pipeline-Support beitragen und wäre, falls passend, auch motiviert, bei laufenden "
        "Projekten oder Papers zu unterstützen.\n\n"
        f"Wüssten Sie eventuell von einer Möglichkeit in Ihrer Gruppe oder in einem verwandten Team, "
        f"oder hätten Sie einen Hinweis, wen ich dazu sinnvoll kontaktieren könnte?{attachments}\n\n"
        f"Mit freundlichen Grüßen\n{my_context.sender_name}"
    )


def _generate_with_gemini(lead: Lead, my_context: MyContext, settings: Settings, language: str) -> str:
    try:
        from google import genai
    except ImportError:
        return ""

    client = genai.Client(api_key=settings.gemini_api_key)
    prompt = load_prompt("outreach_prompt.txt")
    profile = lead.extracted_text[:5000]
    try:
        response = client.models.generate_content(
            model=settings.gemini_model,
            contents=(
                f"{prompt}\n\n"
                f"Required language: {'German' if language == LANGUAGE_DE else 'English'}.\n"
                f"Visit window in the required language: {_visit_window(my_context, language)}.\n"
                f"Sender name to place after the closing: {my_context.sender_name}.\n"
                f"Attachment sentence to include once near the end if non-empty: {lead.attachments}\n"
                f"My background: {my_context.cern_summary}. Interests: {', '.join(my_context.interests)}.\n"
                f"Lead: {lead.model_dump(exclude={'extracted_text'})}\n"
                f"Profile text: {profile}"
            ),
        )
        return (response.text or "").strip()
    except Exception:
        return ""


def _assign_draft(lead: Lead, email: str, language: str) -> None:
    email = _ensure_attachment_sentence(email, lead.attachments, language)
    email = _ensure_sender_name(email, language)
    lead.outreach_draft_email = email
    lead.outreach_draft_linkedin = " ".join(email.replace("\n\n", " ").split())[:1200]
    if language == LANGUAGE_DE:
        lead.outreach_draft_email_de = email
        lead.outreach_draft_email_en = ""
    else:
        lead.outreach_draft_email_en = email
        lead.outreach_draft_email_de = ""


def resolve_display_name(lead: Lead) -> str:
    """Resolve a safe display name for greetings and export."""

    name = (lead.name or "").strip()
    organization = (lead.organization or "").strip()
    if lead.lead_type == "person":
        cleaned = name.replace("Prof. Dr.", "").replace("Prof.", "").replace("Dr.", "").strip()
        return cleaned.split()[0] if cleaned else "there"

    group_name = name or organization
    if "köster" in group_name.lower() or "koester" in group_name.lower() or "köster" in organization.lower():
        return "Köster Lab Team"
    if "csail" in group_name.lower() or "csail" in organization.lower():
        return "CSAIL Team"
    if not group_name:
        return "Research Team"
    if group_name.lower().endswith(" team"):
        return group_name
    return f"{group_name} Team"


def _greeting(lead: Lead, language: str) -> str:
    display_name = lead.display_name or resolve_display_name(lead)
    if lead.lead_type == "person":
        return f"Hallo {display_name}," if language == LANGUAGE_DE else f"Hi {display_name},"
    if language == LANGUAGE_DE:
        if display_name == "Köster Lab Team":
            return "Liebes Köster-Lab-Team,"
        if display_name and display_name != "Research Team":
            return f"Liebes {display_name},"
        return "Liebes Forschungsteam,"
    return f"Dear {display_name},"


def _attachments_note(my_context: MyContext, language: str) -> str:
    if not (my_context.has_cv or my_context.has_cern_recommendation):
        return ""
    if my_context.has_cv and my_context.has_cern_recommendation:
        return my_context.attachments_note_de if language == LANGUAGE_DE else my_context.attachments_note_en
    if my_context.has_cv:
        return "Meinen Lebenslauf habe ich beigefügt." if language == LANGUAGE_DE else "I have attached my CV."
    return (
        "Ein Empfehlungsschreiben vom CERN habe ich beigefügt."
        if language == LANGUAGE_DE
        else "I have attached a recommendation letter from CERN."
    )


def _ensure_attachment_sentence(email: str, attachment_note: str, language: str) -> str:
    """Insert the attachment sentence once near the end if configured."""

    if not attachment_note:
        return email
    if attachment_note in email:
        return email
    signoffs = ["\n\nBest regards", "\n\nKind regards", "\n\nMit freundlichen Grüßen", "\n\nViele Grüße"]
    for signoff in signoffs:
        if signoff in email:
            return email.replace(signoff, f"\n\n{attachment_note}{signoff}", 1)
    return f"{email.rstrip()}\n\n{attachment_note}"


def _ensure_sender_name(email: str, language: str) -> str:
    """Ensure the sender name appears after the closing."""

    sender_name = "Roman Marchenko"
    if sender_name in email:
        return email
    signoffs = ["Best regards", "Kind regards", "Mit freundlichen Grüßen", "Viele Grüße"]
    for signoff in signoffs:
        if email.rstrip().endswith(signoff):
            return f"{email.rstrip()}\n{sender_name}"
    return f"{email.rstrip()}\n\n{sender_name}"


def _visit_window(my_context: MyContext, language: str) -> str:
    return my_context.visit_window_de if language == LANGUAGE_DE else my_context.visit_window


def _personalization_de(lead: Lead) -> str:
    concrete = _specific_mention(lead)
    if concrete:
        return (
            f"Ich bin auf Ihre Arbeit zu {concrete} gestoßen; das passt gut zu meinen fachlichen Interessen."
        )
    return "Ich bin auf die Arbeit Ihrer Gruppe gestoßen und fand sie fachlich sehr relevant."


def validate_outreach(lead: Lead) -> bool:
    """Validate generated outreach language and greeting before export."""

    reason = outreach_rejection_reason(lead)
    if reason:
        lead.status = "draft_rejected"
        lead.notes = f"{lead.notes} {reason}".strip()
        return False
    return True


def outreach_rejection_reason(lead: Lead) -> str:
    """Return a rejection reason for invalid outreach, or an empty string."""

    draft = lead.outreach_draft_email or ""
    first_line = draft.splitlines()[0].strip() if draft else ""
    if first_line.startswith("Hi Artificial"):
        return "invalid_greeting"
    if lead.lead_type == "research_group" and first_line.startswith(("Hi ", "Hallo ")):
        return "invalid_greeting"
    if _uses_partial_organization_first_name(lead, first_line):
        return "invalid_greeting"
    if lead.language == LANGUAGE_DE and _contains_english_artifact(draft):
        return "mixed_language"
    if lead.language == LANGUAGE_EN and _contains_german_artifact(draft):
        return "mixed_language"
    return ""


def _uses_partial_organization_first_name(lead: Lead, first_line: str) -> bool:
    if not first_line.startswith(("Hi ", "Hallo ")):
        return False
    greeted = first_line.replace("Hi ", "").replace("Hallo ", "").strip(" ,")
    org_words = {word.lower() for word in f"{lead.name} {lead.organization}".split() if len(word) > 3}
    return greeted.lower() in org_words and lead.lead_type != "person"


def _contains_english_artifact(text: str) -> bool:
    lowered = text.lower()
    artifacts = (
        "i recently completed",
        "i came across",
        "i would be happy",
        "would you perhaps",
        "best regards",
        "around july",
        "short-term research visit",
        "i have attached",
    )
    return any(artifact in lowered for artifact in artifacts)


def _contains_german_artifact(text: str) -> bool:
    lowered = text.lower()
    artifacts = (
        "ich bin auf",
        "ich habe vor kurzem",
        "wüssten sie",
        "meinen lebenslauf",
        "mit freundlichen grüßen",
        "vom 20. juli",
    )
    return any(artifact in lowered for artifact in artifacts)


def _specific_mention(lead: Lead) -> str:
    if lead.publications_or_projects:
        return lead.publications_or_projects[0]
    for keyword in lead.keywords:
        if keyword not in {"machine learning", "deep learning"}:
            return keyword
    return ""


def _subject(lead: Lead, language: str = LANGUAGE_EN) -> str:
    field = (lead.keywords[0] if lead.keywords else lead.field or "research").title()
    if language == LANGUAGE_DE:
        return f"Anfrage zu kurzem Forschungsaufenthalt - {field}"
    return f"Short research visit inquiry - {field}"
