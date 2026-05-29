"""Print names that would be filtered by the strict export rules.

Reads `data/leads_scored.csv` and prints filtered names and counts.
"""
from __future__ import annotations

from pathlib import Path
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
INPATH = PROJECT_ROOT / "data" / "leads_scored.csv"

def is_filtered(name: str) -> bool:
    if not isinstance(name, str):
        return True
    name = name.strip()
    if not name:
        return True
    parts = [p for p in name.split() if p]
    if len(parts) < 2:
        return True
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
    if any(phrase in lname for phrase in reject_phrases):
        return True
    bad_greeting_words = ("environmental", "staff", "physics", "strategic", "org", "apps", "adjunct")
    first = parts[0].lower()
    if any(first.startswith(bg) for bg in bad_greeting_words):
        return True
    if len(name) > 60 and any(k in lname for k in ("department", "laboratory", "program", "portal")):
        return True
    return False

def main() -> None:
    if not INPATH.exists():
        print("leads_scored.csv not found; run the pipeline first.")
        return
    df = pd.read_csv(INPATH).fillna("")
    total = len(df)
    filtered = []
    for name in df.get("name", []):
        if is_filtered(name):
            filtered.append(name)
    print(f"total_rows_before,{total}")
    print(f"filtered_page_titles,{len(filtered)}")
    print("---filtered names---")
    for n in filtered:
        print(n)
    print(f"valid_people_exported,{total - len(filtered)}")

if __name__ == "__main__":
    main()
