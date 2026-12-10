from datetime import datetime, timezone
import os
from pathlib import Path
import re

from bs4 import BeautifulSoup
from dotenv import dotenv_values, find_dotenv
from langchain.tools import tool
import requests
from tavily import TavilyClient


def load_project_env() -> None:
    """Load .env values into os.environ only when unset or empty."""
    here = Path(__file__).resolve()
    candidates: list[Path] = [here.parent / ".env", here.parents[1] / ".env"]
    found = find_dotenv(usecwd=True)
    if found:
        candidates.append(Path(found))

    for candidate in candidates:
        if not candidate.exists():
            continue
        for key, val in dotenv_values(candidate).items():
            if val is None or not str(val).strip():
                continue
            if not (os.getenv(key) or "").strip():
                os.environ[key] = str(val).strip()


def redact_secrets(text: str) -> str:
    """Mask API keys or known secret tokens before logging, saving, or displaying errors."""
    out = str(text or "")
    for env_name in ("GROQ_API_KEY", "TAVILY_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY"):
        secret = (os.getenv(env_name) or "").strip()
        if secret and len(secret) >= 6:
            out = out.replace(secret, f"[REDACTED_{env_name}]")
    out = re.sub(r"gsk_[0-9A-Za-z_\-]{20,}", "[REDACTED_GROQ_KEY]", out)
    out = re.sub(r"tvly-[0-9A-Za-z_\-]{10,}", "[REDACTED_TAVILY_KEY]", out)
    out = re.sub(r"AIza[0-9A-Za-z_\-]{20,}", "[REDACTED_GOOGLE_KEY]", out)
    return out


load_project_env()

_tavily: TavilyClient | None = None


def _get_tavily() -> TavilyClient:
    global _tavily
    if _tavily is None:
        load_project_env()
        api_key = (os.getenv("TAVILY_API_KEY") or "").strip()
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
    """Search the web for USD/INR exchange rate, crude/petroleum benchmarks, and Indian bitumen pricing news. Returns titles, URLs, dates, and snippets."""
    items = fetch_search_results(query)
    return "\n----\n".join(str(x) for x in items)


@tool
def scrape_url(url: str) -> str:
    """Scrape clean text from a URL for deeper reading."""
    return fetch_url_text(url)
