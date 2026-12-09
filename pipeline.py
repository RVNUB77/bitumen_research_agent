from datetime import datetime, timezone
import json
from pathlib import Path
import time

from agents import (
    commodity_impact_prompt,
    get_commodity_impact_chain,
    get_storage_research_chain,
    invoke_with_json_repair,
    storage_research_prompt,
)
from pdf_report import generate_daily_pdf
from schemas import CommodityImpactOutlook, StorageResearchBrief
from tools import fetch_search_results, fetch_url_text

STORAGE_QUERIES: list[tuple[str, str, str]] = [
    (
        "storage_devices",
        "bitumen storage tank heated portable mobile tank equipment news",
        "month",
    ),
    (
        "terminal_tankage",
        "bitumen storage terminal heated tankage port capacity expansion India",
        "month",
    ),
    (
        "commodity_demand_price",
        "India bitumen price VG30 VG10 bulk drum demand storage",
        "week",
    ),
]

RUNS_DIR = Path(__file__).resolve().parent / "runs"


def _gather_storage_evidence(custom_focus: str = "") -> tuple[str, list[str]]:
    queries = list(STORAGE_QUERIES)
    extra = (custom_focus or "").strip()
    if extra:
        queries.append(("custom_focus", f"bitumen storage {extra}", "month"))

    errors: list[str] = []
    blocks: list[str] = []
    seen_urls: set[str] = set()
    scraped = 0

    def _collect(label: str, query: str, window: str) -> None:
        nonlocal scraped
        hits = fetch_search_results(query, max_results=4, time_range=window)
        for h in hits:
            if "error" in h:
                errors.append(f"{label}: {h['error']}")
                continue

            url = h["url"]
            if url in seen_urls:
                continue
            seen_urls.add(url)

            excerpt = ""
            if scraped < 5:
                body = fetch_url_text(url)
                if body.startswith("SCRAPE_ERROR:"):
                    errors.append(f"{label} ({url}): {body}")
                else:
                    excerpt = body[:1800]
                    scraped += 1

            blocks.append(
                f"QueryGroup: {label}\n"
                f"Title: {h['title']}\n"
                f"URL: {url}\n"
                f"Published: {h['published_date']}\n"
                f"Retrieved: {h['retrieved_at']}\n"
                f"Snippet: {h['snippet']}\n"
                f"Excerpt: {excerpt}"
            )

    for label, query, window in queries:
        _collect(label, query, window)

    if not blocks:
        _collect(
            "fallback_storage",
            "bitumen heated storage tank terminal capacity demand price",
            "year",
        )

    evidence_text = "\n\n---\n\n".join(blocks)[:13000] or "No usable search results."
    return evidence_text, errors


def run_storage_pipeline(
    horizon: str = "1M",
    cooldown_sec: float = 2.0,
    custom_focus: str = "",
    runs_dir: Path | None = None,
) -> dict:
    now_utc = datetime.now(timezone.utc)
    now_local = datetime.now()
    started_at = now_utc.isoformat()
    as_of_date = now_local.strftime("%Y-%m-%d")

    errors: list[str] = []
    timings: dict[str, float] = {}

    safe_focus = (custom_focus or "").strip()

    t0 = time.perf_counter()
    evidence_text, gather_errors = _gather_storage_evidence(custom_focus=safe_focus)
    errors.extend(gather_errors)
    timings["evidence_search"] = round(time.perf_counter() - t0, 2)

    t0 = time.perf_counter()
    storage_brief = invoke_with_json_repair(
        get_storage_research_chain(),
        storage_research_prompt,
        {
            "as_of_date": as_of_date,
            "horizon": horizon,
            "custom_focus": safe_focus or "General bitumen storage devices and terminal tankage",
            "evidence": evidence_text,
        },
        StorageResearchBrief,
    ).model_dump()
    timings["storage_research"] = round(time.perf_counter() - t0, 2)
    time.sleep(cooldown_sec)

    research_json = json.dumps(storage_brief, ensure_ascii=False)[:12000]

    t0 = time.perf_counter()
    commodity_impact = invoke_with_json_repair(
        get_commodity_impact_chain(),
        commodity_impact_prompt,
        {
            "as_of_date": as_of_date,
            "horizon": horizon,
            "research_json": research_json,
        },
        CommodityImpactOutlook,
    ).model_dump()
    timings["commodity_impact"] = round(time.perf_counter() - t0, 2)

    target_dir = runs_dir or RUNS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    stamp = now_local.strftime("%Y-%m-%d_%H%M%S")
    json_path = target_dir / f"{stamp}.json"
    pdf_path = target_dir / f"{as_of_date}.pdf"

    artifact = {
        "started_at": started_at,
        "as_of_date": as_of_date,
        "horizon": horizon,
        "custom_focus": safe_focus,
        "storage_research": storage_brief,
        "commodity_impact": commodity_impact,
        "timings_sec": timings,
        "errors": errors,
        "artifact_path": str(json_path),
        "pdf_path": str(pdf_path),
    }

    t0 = time.perf_counter()
    generate_daily_pdf(artifact, pdf_path)
    timings["pdf_report"] = round(time.perf_counter() - t0, 2)

    json_path.write_text(json.dumps(artifact, indent=2, ensure_ascii=False), encoding="utf-8")
    return artifact


if __name__ == "__main__":
    result = run_storage_pipeline(horizon="1M")
    print("Saved JSON:", result["artifact_path"])
    print("Saved PDF :", result["pdf_path"])
