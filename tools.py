from datetime import datetime, timezone
import hashlib
import ipaddress
import os
from pathlib import Path
import re
import socket
from urllib.parse import urljoin, urlparse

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


def normalize_text(text: str) -> str:
    """Normalize non-breaking spaces/hyphens and clean control characters."""
    if not text:
        return ""
    replacements = {
        "\u2011": "-",
        "\u2010": "-",
        "\u2012": "-",
        "\u2013": "-",
        "\u2014": "--",
        "\u202f": " ",
        "\u00a0": " ",
        "\u200b": "",
        "\ufeff": "",
    }
    out = str(text)
    for src, dst in replacements.items():
        out = out.replace(src, dst)
    return out


def extract_publisher(url: str) -> str:
    try:
        host = (urlparse(url).hostname or "").lower()
        if host.startswith("www."):
            host = host[4:]
        return host or "unknown"
    except Exception:
        return "unknown"


def content_hash(text: str) -> str:
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()[:16]


def _is_disallowed_ip(ip_str: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return True
    return bool(
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def validate_public_http_url(url: str, resolve_dns: bool = True) -> str:
    """Allow only public http/https URLs and block private or local network targets."""
    parsed = urlparse((url or "").strip())
    if parsed.scheme.lower() not in ("http", "https"):
        raise ValueError(f"Blocked non-HTTP(S) URL scheme: {parsed.scheme or 'none'}")
    host = (parsed.hostname or "").strip().lower()
    if not host:
        raise ValueError("Blocked URL with missing hostname")
    if host in ("localhost", "localhost.localdomain") or host.endswith((".local", ".internal", ".localhost")):
        raise ValueError(f"Blocked local hostname: {host}")

    # Direct IP literal check
    try:
        ipaddress.ip_address(host)
        if _is_disallowed_ip(host):
            raise ValueError(f"Blocked private or reserved IP address: {host}")
        return url
    except ValueError as err:
        if str(err).startswith("Blocked"):
            raise

    if resolve_dns:
        port = parsed.port or (443 if parsed.scheme.lower() == "https" else 80)
        try:
            infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        except socket.gaierror as e:
            raise ValueError(f"DNS lookup failed for {host}: {e}") from e
        if not infos:
            raise ValueError(f"No DNS addresses resolved for {host}")
        for _, _, _, _, sockaddr in infos:
            ip_str = sockaddr[0]
            if _is_disallowed_ip(ip_str):
                raise ValueError(f"Blocked private or reserved resolved IP ({ip_str}) for {host}")
    return url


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
        return [{"error": redact_secrets(str(e)), "query": query, "retrieved_at": retrieved_at}]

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
                "title": normalize_text(str(r.get("title") or "").strip()),
                "url": url,
                "published_date": normalize_text(str(r.get("published_date") or "unknown")),
                "retrieved_at": retrieved_at,
                "snippet": normalize_text(str(r.get("content") or ""))[:600],
            }
        )
    return items


def fetch_url_text(
    url: str,
    timeout: int = 8,
    max_chars: int = 4500,
    max_redirects: int = 5,
) -> str:
    """Fetch public HTTP/HTTPS page text, validating every redirect hop against private networks."""
    current_url = url
    try:
        for _ in range(max_redirects + 1):
            validate_public_http_url(current_url, resolve_dns=True)
            resp = requests.get(
                current_url,
                timeout=timeout,
                headers={"User-Agent": "Mozilla/5.0"},
                allow_redirects=False,
            )
            if resp.is_redirect or resp.is_permanent_redirect or (300 <= resp.status_code < 400 and resp.headers.get("Location")):
                loc = resp.headers.get("Location", "").strip()
                if not loc:
                    return "SCRAPE_ERROR: empty redirect location"
                current_url = urljoin(current_url, loc)
                continue

            resp.raise_for_status()
            ctype = (resp.headers.get("Content-Type") or "").lower()
            if ctype and not any(t in ctype for t in ("text/html", "text/plain", "application/xhtml")):
                return f"SCRAPE_ERROR: unsupported content-type {ctype}"
            soup = BeautifulSoup(resp.text, "html.parser")
            for tag in soup(["script", "style", "nav", "footer", "aside"]):
                tag.decompose()
            return normalize_text(soup.get_text(separator=" ", strip=True))[:max_chars]
        return "SCRAPE_ERROR: too many redirects"
    except Exception as e:
        return f"SCRAPE_ERROR: {redact_secrets(str(e))}"


@tool
def web_search(query: str) -> str:
    """Search the web for USD/INR exchange rate, crude/petroleum benchmarks, and Indian bitumen pricing news. Returns titles, URLs, dates, and snippets."""
    items = fetch_search_results(query)
    return "\n----\n".join(str(x) for x in items)


@tool
def scrape_url(url: str) -> str:
    """Scrape clean text from a URL for deeper reading."""
    return fetch_url_text(url)
