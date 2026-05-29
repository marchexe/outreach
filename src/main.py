"""CLI entry point for the research outreach agent."""

from __future__ import annotations

import argparse
from pathlib import Path

from tqdm import tqdm

from .config import MyContext, load_settings
from .discover import (
    DiscoveredPage,
    discover_people_pages,
    extract_researcher_profile_links,
    select_top_researcher_profiles,
)
from .export import load_targets, save_csv, save_discovered_pages, save_raw_csv
from .extract import extract_people_from_text
from .generate import build_research_profile, generate_personalization
from .models import Lead
from .score import score_lead
from .scrape import crawl_seed, extract_clean_text, fetch_url
from .search import collect_candidate_urls
from .utils import deduplicate_leads
from .utils import generate_lead_id
from .validate import is_navigation_artifact, is_potentially_useful, validate_lead


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""

    parser = argparse.ArgumentParser(description="Collect research opportunity leads and export prioritized contact recommendations.")
    parser.add_argument("--input", default="data/targets.csv", help="Input targets CSV.")
    parser.add_argument("--output", default="data/research_opportunities.csv", help="Output research opportunity CSV.")
    parser.add_argument("--max-leads-per-target", type=int, default=20)
    parser.add_argument("--search-provider", choices=["serpapi", "tavily", "none"], default="none")
    parser.add_argument("--min-score", type=int, default=60)
    parser.add_argument("--crawl-depth", type=int, default=1)
    parser.add_argument("--max-pages-per-target", type=int, default=30)
    parser.add_argument("--delay", type=float, default=2.0)
    parser.add_argument("--people-discovery", action="store_true", help="Discover and prioritize people/team/member pages before extraction.")
    return parser.parse_args()


def main() -> None:
    """Run lead collection, scoring, generation, and export."""

    args = parse_args()
    settings = load_settings()
    my_context = MyContext()
    targets = load_targets(args.input)
    all_leads: list[Lead] = []
    all_discovered_pages: list[DiscoveredPage] = []
    data_dir = Path(args.output).parent
    stats = {
        "total_pages": 0,
        "total_candidates": 0,
        "valid_researchers": 0,
        "valid_people": 0,
        "valid_groups": 0,
        "with_personal_email": 0,
        "with_lab_email": 0,
        "with_profile_only": 0,
        "filtered_admin_contacts": 0,
        "filtered_navigation_artifacts": 0,
        "filtered_navigation": 0,
        "filtered_admin": 0,
        "final_exported_leads": 0,
        "false_people_filtered": 0,
        "email_owner_resolutions": 0,
        "administrative_pages_rejected": 0,
    }

    for target in tqdm(targets, desc="Targets"):
        discovered_pages: list[DiscoveredPage] = []
        if args.people_discovery:
            discovered_pages = discover_people_pages(target, max_pages=args.max_pages_per_target, delay=args.delay)
            all_discovered_pages.extend(discovered_pages)
            save_discovered_pages(all_discovered_pages, data_dir / "discovered_pages.csv")

        candidate_urls = collect_candidate_urls(
            target=target,
            provider=args.search_provider,
            settings=settings,
            max_pages=args.max_pages_per_target,
            crawl_depth=args.crawl_depth,
            delay=args.delay,
        )
        if discovered_pages:
            discovered_urls = [page.page_url for page in discovered_pages if page.score > 0]
            candidate_urls = list(dict.fromkeys(discovered_urls + candidate_urls))[: args.max_pages_per_target]

        page_htmls: dict[str, str] = {}
        page_texts: dict[str, str] = {}
        crawled_people_pages = 0
        if candidate_urls:
            for url in tqdm(candidate_urls, desc=f"Pages: {target.target_name}", leave=False):
                html = fetch_url(url, delay=args.delay)
                if html:
                    page_htmls[url] = html
                    page_texts[url] = extract_clean_text(html)
                    if any(page.page_url == url for page in discovered_pages):
                        crawled_people_pages += 1
        elif target.seed_url and target.seed_url != "INSERT_URL_HERE":
            page_texts = crawl_seed(target.seed_url, args.crawl_depth, args.max_pages_per_target, args.delay)
        stats["total_pages"] += len(page_texts)

        profile_urls: list[str] = []
        for url, html in page_htmls.items():
            page_type = next((page.page_type for page in discovered_pages if page.page_url == url), "")
            if page_type in {"people", "research_project"} or any(
                part in url.lower() for part in ("/people", "/team", "/members", "/faculty", "/profiles", "/staff")
            ):
                profile_links = extract_researcher_profile_links(html, url)
                profile_urls.extend(select_top_researcher_profiles(profile_links, max_profiles=3))

        profile_urls = list(dict.fromkeys(profile_urls))
        for profile_url in profile_urls:
            if profile_url in page_texts:
                continue
            html = fetch_url(profile_url, delay=args.delay)
            if html:
                page_texts[profile_url] = extract_clean_text(html)

        target_leads: list[Lead] = []
        if profile_urls:
            for source_url in profile_urls:
                text = page_texts.get(source_url, "")
                if not text:
                    continue
                try:
                    target_leads.extend(extract_people_from_text(text, source_url, target))
                except Exception as exc:
                    print(f"Skipping extraction error for {source_url}: {exc}")
        if not target_leads:
            for source_url, text in page_texts.items():
                try:
                    target_leads.extend(extract_people_from_text(text, source_url, target))
                except Exception as exc:
                    print(f"Skipping extraction error for {source_url}: {exc}")

        for page in discovered_pages:
            if page.page_type == "person_profile" and page.page_url in page_texts and page.link_text:
                name = page.link_text.replace("Prof. Dr.", "").replace("Prof.", "").replace("Dr.", "").strip()
                target_leads.append(
                    Lead(
                        lead_id=generate_lead_id(name, page.page_url, target.target_name),
                        name=name,
                        role="",
                        organization=target.target_name,
                        country=target.country,
                        field=target.field,
                        profile_url=page.page_url,
                        source_url=page.page_url,
                        lead_type="person",
                        extracted_text=page_texts[page.page_url][:3000],
                    )
                )

        target_leads = deduplicate_leads(target_leads)[: args.max_leads_per_target]
        target_valid_people = 0
        target_valid_groups = 0
        stats["total_candidates"] += len(target_leads)
        for lead in target_leads:
            valid = validate_lead(lead)
            if lead.status == "filtered_navigation" or is_navigation_artifact(lead):
                stats["filtered_navigation_artifacts"] += 1
                stats["filtered_navigation"] += 1
            if lead.status == "filtered_admin":
                stats["filtered_admin_contacts"] += 1
                stats["filtered_admin"] += 1
                stats["administrative_pages_rejected"] += 1
            if lead.entity_type in {"administrative", "organization", "unknown"}:
                stats["false_people_filtered"] += 1
            if not valid:
                continue
            score_lead(lead, my_context)
            generate_personalization(lead, my_context)
            build_research_profile(lead, my_context)
            if lead.entity_type == "person":
                stats["valid_people"] += 1
                stats["valid_researchers"] += 1
                target_valid_people += 1
            if lead.entity_type == "research_group":
                stats["valid_groups"] += 1
                target_valid_groups += 1
            if "resolved_person" in lead.owner_resolution:
                stats["email_owner_resolutions"] += 1
            if lead.contact_method == "email" and lead.contact_quality == "high":
                stats["with_personal_email"] += 1
            if lead.contact_method == "lab_email":
                stats["with_lab_email"] += 1
            if lead.contact_method == "profile_url":
                stats["with_profile_only"] += 1
            if lead.relevance_score < args.min_score:
                lead.status = "below_min_score"
        all_leads.extend(target_leads)

        print(f"{target.target_name} discovered_people_pages: {len(discovered_pages)}")
        print(f"{target.target_name} crawled_people_pages: {crawled_people_pages}")
        print(f"{target.target_name} candidate_people_found: {len(target_leads)}")
        print(f"{target.target_name} valid_people_found: {target_valid_people}")
        print(f"{target.target_name} valid_groups_found: {target_valid_groups}")

        all_leads = deduplicate_leads(all_leads)
        raw_review_leads = [
            lead
            for lead in all_leads
            if lead.entity_type in {"person", "research_group"}
            and lead.status not in {"filtered_admin", "filtered_navigation", "filtered_unknown"}
        ]
        save_raw_csv(raw_review_leads, data_dir / "leads_raw.csv")
        scored = sorted([lead for lead in all_leads if is_potentially_useful(lead)], key=_lead_sort_key)
        save_raw_csv(scored, data_dir / "leads_scored.csv")
        person_ready = [
            lead
            for lead in scored
            if lead.entity_type == "person" and lead.relevance_score >= args.min_score
        ]
        scout_ready = person_ready if person_ready else [
            lead
            for lead in scored
            if lead.relevance_score >= args.min_score
        ]
        # Apply strict final filtering before export
        from .export import filter_leads_for_export

        kept, rejected = filter_leads_for_export(scout_ready)
        # write kept and rejected exports
        kept_path = data_dir / "research_opportunities_kept.csv"
        rejected_path = data_dir / "research_opportunities_rejected.csv"
        save_csv(kept, kept_path)
        from .export import save_rejected_csv

        save_rejected_csv(rejected_path, rejected)
        stats["filtered_page_titles"] = len(rejected)
        stats["kept_people"] = len(kept)
        stats["rejected_people"] = len(rejected)

    scout_ready_all = [
        lead
        for lead in all_leads
        if lead.relevance_score >= args.min_score
        and is_potentially_useful(lead)
    ]
    stats["final_exported_leads"] = len(scout_ready_all)
    print(f"Saved {len(all_leads)} reviewed leads/intermediates under {data_dir}")
    print(f"Saved research opportunity recommendations to {args.output}. Review manually before contacting anyone.")
    for key, value in stats.items():
        print(f"{key}: {value}")


def _lead_sort_key(lead: Lead) -> tuple[int, int]:
    """Sort by requested contactability priority, then relevance."""

    priority = 0
    if lead.entity_type == "person" and lead.contact_method == "email" and lead.contact_quality == "high":
        priority = 4
    elif lead.entity_type == "person" and lead.contact_method in {"profile_url", "linkedin"}:
        priority = 3
    elif lead.entity_type == "research_group" and lead.contact_method == "lab_email":
        priority = 2
    elif lead.entity_type == "research_group" and lead.contact_method == "profile_url":
        priority = 1
    return (-priority, -lead.relevance_score)


if __name__ == "__main__":
    main()
