from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import re
import time
from typing import Any, Callable

from agents import (
    extract_facts_from_source,
    get_daily_token_usage,
    write_analysis_narrative,
)
from pdf_report import generate_daily_pdf
from report_builder import (
    build_report_document,
    merge_facts,
    verify_extracted_facts,
)
from schemas import (
    CollectedSource,
    ExtractedFact,
    RawExtractedFact,
)
from tools import (
    content_hash,
    extract_publisher,
    fetch_search_results,
    fetch_url_text,
    normalize_text,
    redact_secrets,
)

RUNS_DIR = Path(__file__).resolve().parent / "runs"
FACT_CACHE_PATH = RUNS_DIR / ".fact_cache.json"

DEFAULT_QUESTION = (
    "How are US dollar (USD/INR) movements and crude oil / petroleum prices "
    "affecting Indian bitumen prices and demand?"
)

DOMAIN_KEYWORDS = (
    "bitumen",
    "asphalt",
    "vg-10",
    "vg10",
    "vg-30",
    "vg30",
    "vg-40",
    "vg40",
    "pmb",
    "crmb",
    "crude",
    "brent",
    "wti",
    "petroleum",
    "hsfo",
    "fuel oil",
    "furnace oil",
    "oil",
    "refinery",
    "iocl",
    "bpcl",
    "hpcl",
    "omc",
    "psu",
    "usd",
    "inr",
    "dollar",
    "rupee",
    "fx",
    "exchange rate",
    "rbi",
    "road",
    "highway",
    "nhai",
    "morth",
    "paving",
    "epc",
    "import parity",
)


class CancelledRunError(RuntimeError):
    """Raised when a user cancels an active research run at a safe checkpoint."""


def validate_research_question(question: str) -> tuple[bool, str]:
    q = (question or "").strip()
    if len(q) < 6:
        return False, "Please enter a clear research question (at least 6 characters)."
    low = q.lower()
    if not any(kw in low for kw in DOMAIN_KEYWORDS):
        return (
            False,
            "This tool only researches Indian bitumen, crude/petroleum, fuel oil, "
            "USD/INR exchange rates, or Indian road-paving demand. Please reframe your question around those topics.",
        )
    return True, ""


def _short_topic_slug(question: str, max_len: int = 36) -> str:
    words = re.findall(r"[a-z0-9]+", (question or "bitumen-research").lower())
    stop = {"how", "is", "are", "the", "a", "an", "on", "in", "for", "of", "and", "to", "what", "will", "affecting", "affect", "impact"}
    kept = [w for w in words if w not in stop] or words
    slug = "-".join(kept)[:max_len].strip("-")
    return slug or "bitumen-research"


def build_search_queries(question: str, horizon: str = "1M") -> list[tuple[str, str, str]]:
    clean_q = re.sub(r"\s+", " ", (question or DEFAULT_QUESTION).strip())[:160]
    horizon_hint = "outlook 3 months" if horizon == "3M" else "latest"
    return [
        ("question_direct", f"{clean_q} India {horizon_hint}", "month"),
        ("usd_inr_fx", "USD INR exchange rate rupee dollar RBI petroleum imports India", "week"),
        ("petroleum_crude", "Brent crude oil price Indian crude basket HSFO fuel oil bitumen", "week"),
        ("indian_bitumen", "India bitumen price VG30 VG10 IOCL BPCL HPCL road highway demand", "month"),
    ]


def _load_fact_cache() -> dict[str, list[dict[str, Any]]]:
    if not FACT_CACHE_PATH.exists():
        return {}
    try:
        return json.loads(FACT_CACHE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_fact_cache(cache: dict[str, list[dict[str, Any]]]) -> None:
    FACT_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    # Keep bounded cache size
    if len(cache) > 300:
        keys = list(cache.keys())[-250:]
        cache = {k: cache[k] for k in keys}
    FACT_CACHE_PATH.write_text(json.dumps(cache, indent=2, ensure_ascii=False), encoding="utf-8")


def collect_sources(
    question: str,
    horizon: str = "1M",
    max_sources: int = 8,
    on_progress: Callable[[str, str], None] | None = None,
    should_cancel: Callable[[], bool] | None = None,
) -> tuple[list[CollectedSource], list[str]]:
    """Step A: Search and fetch pages, saving cleaned page text and metadata."""
    queries = build_search_queries(question, horizon=horizon)
    seen_urls: set[str] = set()
    raw_hits: list[tuple[str, dict[str, Any]]] = []
    errors: list[str] = []

    if on_progress:
        on_progress("searching", f"Running {len(queries)} targeted web searches...")

    for label, query, window in queries:
        if should_cancel and should_cancel():
            raise CancelledRunError("Research cancelled during search.")
        hits = fetch_search_results(query, max_results=3, time_range=window)
        for h in hits:
            if "error" in h:
                errors.append(redact_secrets(f"{label}: {h['error']}"))
                continue
            url = h["url"]
            if url in seen_urls:
                continue
            seen_urls.add(url)
            raw_hits.append((label, h))
            if len(raw_hits) >= max_sources:
                break
        if len(raw_hits) >= max_sources:
            break

    if not raw_hits:
        hits = fetch_search_results(
            "USD INR Brent crude Indian bitumen VG30 price demand",
            max_results=5,
            time_range="year",
        )
        for h in hits:
            if "error" in h:
                errors.append(redact_secrets(f"fallback: {h['error']}"))
            elif h.get("url") and h["url"] not in seen_urls:
                seen_urls.add(h["url"])
                raw_hits.append(("fallback", h))

    sources: list[CollectedSource] = []
    total = len(raw_hits)
    for idx, (label, h) in enumerate(raw_hits, start=1):
        if should_cancel and should_cancel():
            raise CancelledRunError("Research cancelled while reading sources.")
        if on_progress:
            on_progress("reading", f"Reading source {idx} of {total}: {extract_publisher(h['url'])}")

        url = h["url"]
        body = fetch_url_text(url, max_chars=4500)
        fetch_status = "ok"
        err_msg = ""
        cleaned = ""
        if body.startswith("SCRAPE_ERROR:"):
            fetch_status = "blocked" if "403" in body or "Blocked" in body else "snippet_only"
            err_msg = body
            errors.append(redact_secrets(f"S{idx} ({url}): {body}"))
        else:
            cleaned = body

        text_for_hash = cleaned or h.get("snippet") or h.get("title") or url
        sources.append(
            CollectedSource(
                id=f"S{idx}",
                title=normalize_text(h.get("title") or url),
                publisher=extract_publisher(url),
                url=url,
                published_at=h.get("published_date") or "unknown",
                accessed_at=h.get("retrieved_at") or datetime.now(timezone.utc).isoformat(),
                query_group=label,
                snippet=normalize_text(h.get("snippet") or ""),
                cleaned_text=cleaned,
                content_hash=content_hash(text_for_hash),
                fetch_status=fetch_status,
                error=err_msg,
            )
        )

    return sources, errors


def extract_all_facts(
    sources: list[CollectedSource],
    on_progress: Callable[[str, str], None] | None = None,
    should_cancel: Callable[[], bool] | None = None,
) -> tuple[list[ExtractedFact], list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    """Step B: One small extraction call per source with URL+hash cache and strict quote verification."""
    cache = _load_fact_cache()
    all_verified: list[ExtractedFact] = []
    all_dropped: list[dict[str, Any]] = []
    telemetry: list[dict[str, Any]] = []
    errors: list[str] = []
    next_fact_idx = 1

    total = len(sources)
    for idx, src in enumerate(sources, start=1):
        if should_cancel and should_cancel():
            raise CancelledRunError("Research cancelled while extracting facts.")
        if on_progress:
            on_progress("extracting", f"Extracting verified facts from source {idx} of {total} ({src.publisher})...")

        doc_text = (src.cleaned_text or src.snippet or "").strip()
        if not doc_text:
            continue
        doc_text = doc_text[:3500]

        cache_key = f"{src.url}::{src.content_hash}"
        raw_facts: list[RawExtractedFact] = []
        if cache_key in cache:
            try:
                raw_facts = [RawExtractedFact.model_validate(item) for item in cache[cache_key]]
                telemetry.append({
                    "task": f"extract_{src.id}_cached",
                    "model": "cache",
                    "prompt_tokens": 0,
                    "completion_tokens": 0,
                    "total_tokens": 0,
                    "cached": True,
                })
            except Exception:
                raw_facts = []

        if cache_key not in cache or not raw_facts:
            try:
                fact_list, tel = extract_facts_from_source(
                    source_id=src.id,
                    title=src.title,
                    publisher=src.publisher,
                    published_at=src.published_at,
                    source_text=doc_text,
                )
                raw_facts = fact_list.facts
                telemetry.append(tel)
                cache[cache_key] = [rf.model_dump() for rf in raw_facts]
            except Exception as e:
                errors.append(redact_secrets(f"Extraction failed on {src.id} ({src.publisher}): {e}"))
                continue

        verified, dropped = verify_extracted_facts(raw_facts, src, start_index=next_fact_idx)
        next_fact_idx += len(verified)
        all_verified.extend(verified)
        all_dropped.extend(dropped)

    _save_fact_cache(cache)
    return all_verified, all_dropped, telemetry, errors


def run_research_pipeline(
    question: str = DEFAULT_QUESTION,
    horizon: str = "1M",
    runs_dir: Path | None = None,
    run_id: str | None = None,
    on_progress: Callable[[str, str], None] | None = None,
    should_cancel: Callable[[], bool] | None = None,
    existing_state: dict[str, Any] | None = None,
    generate_pdf: bool = True,
) -> dict[str, Any]:
    """Execute the 5-step Phase 4 research pipeline with per-stage persistence."""
    ok, reason = validate_research_question(question)
    if not ok:
        raise ValueError(reason)

    now_utc = datetime.now(timezone.utc)
    now_local = datetime.now()
    started_at = (existing_state or {}).get("started_at") or now_utc.isoformat()
    as_of_date = (existing_state or {}).get("as_of_date") or now_local.strftime("%Y-%m-%d")
    target_dir = runs_dir or RUNS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)

    stamp = run_id or now_local.strftime("%Y-%m-%d_%H%M%S")
    json_path = target_dir / f"{stamp}.json"
    slug = _short_topic_slug(question)
    pdf_filename = f"{slug}_{now_local.strftime('%Y-%m-%d_%H%M')}.pdf"
    pdf_path = target_dir / pdf_filename

    artifact: dict[str, Any] = dict(existing_state or {})
    artifact.update({
        "run_id": stamp,
        "schema_version": "v2_report_contract",
        "status": "running",
        "started_at": started_at,
        "as_of_date": as_of_date,
        "question": question.strip(),
        "horizon": horizon if horizon in ("1M", "3M") else "1M",
        "artifact_path": str(json_path),
        "pdf_filename": pdf_filename,
        "pdf_path": str(pdf_path),
    })
    errors: list[str] = list(artifact.get("errors") or [])
    timings: dict[str, float] = dict(artifact.get("timings_sec") or {})
    telemetry_calls: list[dict[str, Any]] = list(artifact.get("token_usage") or [])

    def _persist() -> None:
        artifact["errors"] = errors
        artifact["timings_sec"] = timings
        artifact["token_usage"] = telemetry_calls
        artifact["daily_token_usage"] = get_daily_token_usage()
        json_path.write_text(json.dumps(artifact, indent=2, ensure_ascii=False), encoding="utf-8")

    try:
        # Step A: Collect (resume if already saved)
        if artifact.get("collected_sources"):
            sources = [CollectedSource.model_validate(s) for s in artifact["collected_sources"]]
        else:
            t0 = time.perf_counter()
            sources, collect_errs = collect_sources(
                question=question,
                horizon=artifact["horizon"],
                on_progress=on_progress,
                should_cancel=should_cancel,
            )
            errors.extend(collect_errs)
            timings["collect_sources"] = round(time.perf_counter() - t0, 2)
            artifact["collected_sources"] = [s.model_dump() for s in sources]
            _persist()

        # Step B: Extract facts (resume if already saved)
        if artifact.get("extracted_facts") is not None and artifact.get("merged_facts") is not None:
            merged_facts = [ExtractedFact.model_validate(f) for f in artifact["merged_facts"]]
            from schemas import FactConflict
            conflicts = [FactConflict.model_validate(c) for c in (artifact.get("conflicts") or [])]
        else:
            t0 = time.perf_counter()
            verified_facts, dropped_facts, ext_tel, ext_errs = extract_all_facts(
                sources=sources,
                on_progress=on_progress,
                should_cancel=should_cancel,
            )
            errors.extend(ext_errs)
            telemetry_calls.extend(ext_tel)
            timings["extract_facts"] = round(time.perf_counter() - t0, 2)
            artifact["extracted_facts"] = [f.model_dump() for f in verified_facts]
            artifact["dropped_facts"] = dropped_facts

            # Step C: Merge in code
            merged_facts, conflicts = merge_facts(verified_facts, sources)
            artifact["merged_facts"] = [f.model_dump() for f in merged_facts]
            artifact["conflicts"] = [c.model_dump() for c in conflicts]
            _persist()

        if not merged_facts:
            raise RuntimeError(
                "No verifiable facts could be extracted from the retrieved web pages. "
                "Try broadening your question or re-running when sources are reachable."
            )

        if should_cancel and should_cancel():
            raise CancelledRunError("Research cancelled before writing analysis.")

        # Step D: Write analysis on compact facts
        if on_progress:
            on_progress("analyzing", f"Writing grounded analysis from {len(merged_facts)} verified facts...")
        t0 = time.perf_counter()
        narrative, ana_tel = write_analysis_narrative(
            question=question,
            horizon=artifact["horizon"],
            as_of_date=as_of_date,
            facts=merged_facts,
            conflicts=conflicts,
        )
        telemetry_calls.extend(ana_tel)
        timings["write_analysis"] = round(time.perf_counter() - t0, 2)
        artifact["analysis_narrative"] = narrative.model_dump()
        _persist()

        if should_cancel and should_cancel():
            raise CancelledRunError("Research cancelled before building report.")

        # Step E: Build validated ReportDocument in code
        if on_progress:
            on_progress("building", "Building validated report structure and charts...")
        t0 = time.perf_counter()
        report_doc = build_report_document(
            question=question,
            horizon=artifact["horizon"],
            as_of_date=as_of_date,
            generated_at=datetime.now(timezone.utc).isoformat(),
            sources=sources,
            facts=merged_facts,
            conflicts=conflicts,
            narrative=narrative,
        )
        artifact["report"] = report_doc.model_dump()
        timings["build_report"] = round(time.perf_counter() - t0, 2)

        if generate_pdf:
            t0 = time.perf_counter()
            generate_daily_pdf(artifact, pdf_path)
            timings["pdf_report"] = round(time.perf_counter() - t0, 2)

        artifact["status"] = "completed"
        artifact["completed_at"] = datetime.now(timezone.utc).isoformat()
        _persist()
        return artifact

    except CancelledRunError as ce:
        artifact["status"] = "cancelled"
        artifact["error_message"] = str(ce)
        _persist()
        raise
    except Exception as exc:
        artifact["status"] = "failed"
        artifact["error_message"] = redact_secrets(str(exc))
        _persist()
        raise


# ---------------------------------------------------------------------------
# Legacy Compatibility Wrappers (kept until Phase 7)
# ---------------------------------------------------------------------------

MACRO_PRICING_QUERIES = build_search_queries(DEFAULT_QUESTION, horizon="1M")[1:]


def _gather_macro_evidence(custom_focus: str = "") -> tuple[str, list[str]]:
    q = f"{DEFAULT_QUESTION} {custom_focus}".strip()
    sources, errs = collect_sources(q, max_sources=6)
    blocks = []
    for s in sources:
        blocks.append(
            f"QueryGroup: {s.query_group}\n"
            f"Title: {s.title}\n"
            f"URL: {s.url}\n"
            f"Published: {s.published_at}\n"
            f"Retrieved: {s.accessed_at}\n"
            f"Snippet: {s.snippet}\n"
            f"Excerpt: {s.cleaned_text[:700]}"
        )
    return ("\n\n---\n\n".join(blocks)[:6500] or "No usable search results."), errs


def run_macro_pipeline(
    horizon: str = "1M",
    cooldown_sec: float = 0.0,
    custom_focus: str = "",
    runs_dir: Path | None = None,
) -> dict:
    question = (
        f"How are US dollar (USD/INR) movements and petroleum pricing affecting the Indian bitumen market? Focus: {custom_focus}"
        if (custom_focus or "").strip()
        else DEFAULT_QUESTION
    )
    return run_research_pipeline(
        question=question,
        horizon=horizon,
        runs_dir=runs_dir,
    )


if __name__ == "__main__":
    result = run_research_pipeline(question=DEFAULT_QUESTION, horizon="1M")
    print("Saved JSON:", result["artifact_path"])
    print("Report Title:", result["report"]["title"])
    print("Facts count:", len(result["merged_facts"]))
    print("Token calls:", len(result["token_usage"]))
