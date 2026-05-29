"""One-off filter to reprocess data/research_opportunities.csv with strict name rules.

Prints:
- total_rows_before
- total_rows_after
- filtered_page_titles
- valid_people_exported

Writes the filtered CSV back to the same path.
"""
from __future__ import annotations

from pathlib import Path
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
INPATH = PROJECT_ROOT / "data" / "research_opportunities.csv"
KEPT_PATH = PROJECT_ROOT / "data" / "research_opportunities_kept.csv"
REJ_PATH = PROJECT_ROOT / "data" / "research_opportunities_rejected.csv"


def is_valid_name(name: str) -> tuple[bool, str]:
    """Return (is_valid, reject_reason_or_empty)."""
    if not isinstance(name, str):
        return False, "missing name"
    name = name.strip()
    if not name:
        return False, "empty name"
    parts = [p for p in name.split() if p]
    if len(parts) < 2:
        return False, "fewer than two words"
    lname = name.lower()
    reject_phrases = (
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
    )
    matches = [phrase for phrase in reject_phrases if phrase in lname]
    if matches:
        return False, "contains reject phrase(s): " + ", ".join(matches)
    bad_greeting_words = ("environmental", "staff", "physics", "strategic", "org", "apps", "adjunct")
    first = parts[0].lower()
    if any(first.startswith(bg) for bg in bad_greeting_words):
        return False, f"first token '{first}' would make bad greeting"
    if len(name) > 60 and any(k in lname for k in ("department", "laboratory", "program", "portal")):
        return False, "likely a department or long page title"
    return True, ""


def main() -> None:
    if not INPATH.exists():
        print("research_opportunities.csv not found; run the pipeline first.")
        return
    df = pd.read_csv(INPATH).fillna("")
    total_before = len(df)
    kept_rows = []
    rejected_rows = []
    for _, row in df.iterrows():
        name = row.get("name", "")
        valid, reason = is_valid_name(name)
        if valid:
            kept_rows.append(row.to_dict())
        else:
            rejected_rows.append({"name": name, "organization": row.get("organization", ""), "reject_reason": reason})

    pd.DataFrame(kept_rows).to_csv(KEPT_PATH, index=False)
    pd.DataFrame(rejected_rows, columns=("name", "organization", "reject_reason")).to_csv(REJ_PATH, index=False)

    print(f"total_rows_before,{total_before}")
    print(f"total_rows_after,{len(kept_rows)}")
    print(f"filtered_page_titles,{len(rejected_rows)}")
    print(f"kept_people,{len(kept_rows)}")
    print(f"rejected_people,{len(rejected_rows)}")


if __name__ == "__main__":
    main()
