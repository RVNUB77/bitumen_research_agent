from datetime import datetime, timezone
import os
from pathlib import Path

from bs4 import BeautifulSoup
from dotenv import find_dotenv, load_dotenv
from langchain.tools import tool
import requests
from tavily import TavilyClient


def _load_project_env() -> None:
    here = Path(__file__).resolve()
    for candidate in (here.parent / ".env", here.parents[1] / ".env"):
        if candidate.exists():
            load_dotenv(candidate, override=False)
    found = find_dotenv(usecwd=True)
    if found:
        load_dotenv(found, override=False)


_load_project_env()

_tavily: TavilyClient | None = None


def _get_tavily() -> TavilyClient:
    global _tavily
    if _tavily is None:
        _load_project_env()
        api_key = os.getenv("TAVILY_API_KEY")
        if not api_key:
            raise RuntimeError("TAVILY_API_KEY is missing from .env")
        _tavily = TavilyClient(api_key=api_key)
    return _tavily


def fetch_search_results(
    query: str,
    max_results: int = 5,
    time_range: str | None = "month",
) -> list[dict]:
    retrieved_at = datetime.now(timezone.utc).isoformat()
    try:
        resp = _get_tavily().search(
            query=query,
            search_depth="basic",
            max_results=max_results,
            time_range=time_range,
            include_published_date=True,
        )
    except Exception as e:
        return [{"error": str(e), "query": query, "retrieved_at": retrieved_at}]

    seen: set[str] = set()
    items: list[dict] = []
    for r in (resp or {}).get("results") or []:
        if not isinstance(r, dict):
            continue
        url = str(r.get("url") or "").strip()
        if not url or url in seen:
            continue
        seen.add(url)
        items.append(
            {
                "title": str(r.get("title") or "").strip(),
                "url": url,
                "published_date": str(r.get("published_date") or "unknown"),
                "retrieved_at": retrieved_at,
                "snippet": str(r.get("content") or "")[:450],
            }
        )
    return items


def fetch_url_text(url: str, timeout: int = 8, max_chars: int = 2200) -> str:
    try:
        resp = requests.get(
            url,
            timeout=timeout,
            headers={"User-Agent": "Mozilla/5.0"},
        )
        resp.raise_for_status()
        ctype = (resp.headers.get("Content-Type") or "").lower()
        if ctype and not any(t in ctype for t in ("text/html", "text/plain", "application/xhtml")):
            return f"SCRAPE_ERROR: unsupported content-type {ctype}"
        soup = BeautifulSoup(resp.text, "html.parser")
        for tag in soup(["script", "style", "nav", "footer", "aside"]):
            tag.decompose()
        return soup.get_text(separator=" ", strip=True)[:max_chars]
    except Exception as e:
        return f"SCRAPE_ERROR: {e}"


@tool
def web_search(query: str) -> str:
    """Search the web for recent bitumen storage device news and commodity pricing. Returns titles, URLs, dates, and snippets."""
    items = fetch_search_results(query)
    return "\n----\n".join(str(x) for x in items)


@tool
def scrape_url(url: str) -> str:
    """Scrape clean text from a URL for deeper reading."""
    return fetch_url_text(url)
