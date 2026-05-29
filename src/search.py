"""Search provider integrations and candidate URL collection."""

from __future__ import annotations

import requests

from .config import Settings
from .models import SearchResult, Target
from .scrape import crawl_seed


def build_queries(target: Target) -> list[str]:
    """Build targeted search queries for a target organization."""

    name = target.target_name
    return [
        f"{name} machine learning research group people email",
        f"{name} scientific machine learning lab postdoc email",
        f"{name} computational biology lab people",
        f"{name} robotics lab PhD students email",
        f"{name} AI for science research group",
        f"{name} CERN particle physics machine learning",
        f"{name} bioinformatics group people",
    ]


def search_web(query: str, provider: str, settings: Settings, max_results: int = 5) -> list[SearchResult]:
    """Search the web with SerpAPI or Tavily when configured."""

    if provider == "serpapi" and settings.serpapi_api_key:
        return _search_serpapi(query, settings.serpapi_api_key, max_results)
    if provider == "tavily" and settings.tavily_api_key:
        return _search_tavily(query, settings.tavily_api_key, max_results)
    return []


def _search_serpapi(query: str, api_key: str, max_results: int) -> list[SearchResult]:
    params = {"q": query, "api_key": api_key, "engine": "google", "num": max_results}
    try:
        response = requests.get("https://serpapi.com/search.json", params=params, timeout=20)
        response.raise_for_status()
        data = response.json()
    except requests.RequestException:
        return []
    results = []
    for item in data.get("organic_results", [])[:max_results]:
        url = item.get("link")
        if url:
            results.append(
                SearchResult(
                    title=item.get("title", ""),
                    url=url,
                    snippet=item.get("snippet", ""),
                    source="serpapi",
                )
            )
    return results


def _search_tavily(query: str, api_key: str, max_results: int) -> list[SearchResult]:
    payload = {"query": query, "max_results": max_results, "search_depth": "basic"}
    headers = {"Authorization": f"Bearer {api_key}"}
    try:
        response = requests.post("https://api.tavily.com/search", json=payload, headers=headers, timeout=20)
        response.raise_for_status()
        data = response.json()
    except requests.RequestException:
        return []
    return [
        SearchResult(
            title=item.get("title", ""),
            url=item.get("url", ""),
            snippet=item.get("content", ""),
            source="tavily",
        )
        for item in data.get("results", [])[:max_results]
        if item.get("url")
    ]


def collect_candidate_urls(
    target: Target,
    provider: str,
    settings: Settings,
    max_pages: int,
    crawl_depth: int,
    delay: float,
) -> list[str]:
    """Collect candidate profile/research pages via search or seed crawling."""

    urls: list[str] = []
    if provider != "none":
        for query in build_queries(target):
            urls.extend(result.url for result in search_web(query, provider, settings))
    if target.seed_url and target.seed_url != "INSERT_URL_HERE":
        urls.append(target.seed_url)
        urls.extend(crawl_seed(target.seed_url, crawl_depth, max_pages, delay).keys())
    return list(dict.fromkeys(urls))[:max_pages]
