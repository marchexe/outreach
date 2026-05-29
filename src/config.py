"""Configuration and user-context defaults for the outreach agent."""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROMPTS_DIR = PROJECT_ROOT / "prompts"


@dataclass(frozen=True)
class MyContext:
    """Editable profile context used for scoring and outreach drafting."""

    location: str = "Germany"
    cern_summary: str = (
        "recently completed an internship at CERN focused on machine learning "
        "for particle physics, especially particle jet tagging, ML benchmarking, "
        "and Python-based research workflows"
    )
    visit_window: str = "around July 20 to August 14"
    visit_window_de: str = "vom 20. Juli bis zum 14. August"
    sender_name: str = "Roman Marchenko"
    interests: tuple[str, ...] = (
        "AI for science",
        "scientific machine learning",
        "ML for physics",
        "particle physics ML",
        "computational biology",
        "bioengineering",
        "robotics",
        "autonomous systems",
        "scientific computing",
        "data-driven research",
    )
    contributions: tuple[str, ...] = (
        "Python development",
        "ML experimentation",
        "benchmarking",
        "data processing",
        "pipeline development",
        "scientific computing support",
        "papers/publications support where useful",
    )
    has_cv: bool = True
    has_cern_recommendation: bool = True
    attachments_note_en: str = "I have attached my CV and a recommendation letter from CERN."
    attachments_note_de: str = "Meinen Lebenslauf sowie ein Empfehlungsschreiben vom CERN habe ich beigefügt."
    preferred_german_countries: tuple[str, ...] = ("Germany", "Austria", "Switzerland")


@dataclass(frozen=True)
class Settings:
    """Runtime settings loaded from the environment."""

    serpapi_api_key: str | None
    tavily_api_key: str | None
    gemini_api_key: str | None
    gemini_model: str


def load_settings() -> Settings:
    """Load environment variables from .env and return typed settings."""

    load_dotenv()
    return Settings(
        serpapi_api_key=os.getenv("SERPAPI_API_KEY") or None,
        tavily_api_key=os.getenv("TAVILY_API_KEY") or None,
        gemini_api_key=os.getenv("GEMINI_API_KEY") or None,
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
    )


def load_prompt(name: str) -> str:
    """Read a prompt file by name."""

    path = PROMPTS_DIR / name
    return path.read_text(encoding="utf-8")
