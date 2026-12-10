from __future__ import annotations

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import re
from typing import Any

from agents import strip_markdown
from schemas import (
    AnalysisNarrative,
    CollectedSource,
    ConfidenceAssessment,
    ExtractedFact,
    FactConflict,
    RawExtractedFact,
    ReportBlock,
    ReportDocument,
    ReportKeyFinding,
    ReportKeyNumber,
    ReportRecommendation,
    ReportSection,
    ReportSource,
)
from tools import normalize_text

METRIC_ALIASES = {
    "usdinr": "usd_inr",
    "usd/inr": "usd_inr",
    "inr_usd": "usd_inr",
    "rupee": "usd_inr",
    "brent": "brent_crude",
    "brent_oil": "brent_crude",
    "wti": "wti_crude",
    "indian_basket": "indian_crude_basket",
    "fuel_oil": "hsfo",
    "furnace_oil": "hsfo",
    "vg10": "bitumen_vg10",
    "vg-10": "bitumen_vg10",
    "vg30": "bitumen_vg30",
    "vg-30": "bitumen_vg30",
    "vg40": "bitumen_vg40",
    "vg-40": "bitumen_vg40",
    "demand": "road_demand",
    "highway_demand": "road_demand",
    "rbi": "rbi_policy",
}

UNIT_ALIASES = {
    "rs/usd": "INR/USD",
    "rs./usd": "INR/USD",
    "inr/usd": "INR/USD",
    "rupees/usd": "INR/USD",
    "₹/usd": "INR/USD",
    "$/bbl": "USD/bbl",
    "usd/barrel": "USD/bbl",
    "$/barrel": "USD/bbl",
    "usd/bbl": "USD/bbl",
    "rs/mt": "INR/MT",
    "rs./mt": "INR/MT",
    "₹/mt": "INR/MT",
    "inr/mt": "INR/MT",
    "$/mt": "USD/MT",
    "usd/mt": "USD/MT",
    "basis points": "bps",
    "percent": "%",
}


def normalize_metric(metric: str) -> str:
    slug = re.sub(r"[^a-z0-9_]+", "_", normalize_text(metric).strip().lower()).strip("_")
    return METRIC_ALIASES.get(slug, slug or "other")


def normalize_unit(unit: str) -> str:
    raw = normalize_text(unit).strip()
    if not raw:
        return ""
    return UNIT_ALIASES.get(raw.lower(), raw)


def normalize_date_str(date_str: str, fallback_date: str = "unknown") -> str:
    s = normalize_text(date_str or "").strip()
    if not s or s.lower() == "unknown":
        return fallback_date
    # Direct YYYY-MM-DD match
    m = re.search(r"\b(\d{4}-\d{2}-\d{2})\b", s)
    if m:
        return m.group(1)
    # RFC 2822 (e.g., Thu, 03 Dec 2026 15:48:55 GMT)
    try:
        dt = parsedate_to_datetime(s)
        return dt.strftime("%Y-%m-%d")
    except Exception:
        pass
    # Common textual dates: "03 Dec 2026", "December 3, 2026", "3 December 2026"
    for fmt in ("%d %b %Y", "%d %B %Y", "%b %d, %Y", "%B %d, %Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(s, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    m2 = re.search(r"\b(\d{1,2})\s+(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+(\d{4})\b", s, re.I)
    if m2:
        try:
            return datetime.strptime(f"{m2.group(1)} {m2.group(2)[:3]} {m2.group(3)}", "%d %b %Y").strftime("%Y-%m-%d")
        except ValueError:
            pass
    return fallback_date


def parse_numeric_value(val: str) -> float | None:
    s = normalize_text(val or "").replace(",", "")
    m = re.search(r"-?\d+(?:\.\d+)?", s)
    if not m:
        return None
    try:
        return float(m.group(0))
    except ValueError:
        return None


def _norm_for_match(text: str) -> str:
    return re.sub(r"\s+", " ", normalize_text(text)).strip().lower()


def verify_extracted_facts(
    raw_facts: list[RawExtractedFact],
    source: CollectedSource,
    start_index: int = 1,
) -> tuple[list[ExtractedFact], list[dict[str, Any]]]:
    """Verify quote is in source text and value is in quote; drop and log invalid facts."""
    source_blob = _norm_for_match(f"{source.title}\n{source.snippet}\n{source.cleaned_text}")
    source_date_norm = normalize_date_str(source.published_at, "unknown")

    verified: list[ExtractedFact] = []
    dropped: list[dict[str, Any]] = []
    idx = start_index

    for rf in raw_facts:
        quote_norm = _norm_for_match(rf.quote)
        val_norm = _norm_for_match(rf.value)

        if not quote_norm or quote_norm not in source_blob:
            dropped.append({
                "source_id": source.id,
                "metric": rf.metric,
                "value": rf.value,
                "quote": rf.quote[:160],
                "reason": "quote_not_in_source",
            })
            continue

        val_ok = bool(val_norm and val_norm in quote_norm)
        if not val_ok:
            # Allow numeric match ignoring currency symbol/commas (e.g. "92.97" vs "Rs. 92.97")
            num_val = parse_numeric_value(rf.value)
            if num_val is not None:
                plain = str(int(num_val)) if num_val.is_integer() else f"{num_val:g}"
                if plain in quote_norm.replace(",", ""):
                    val_ok = True

        if not val_ok:
            dropped.append({
                "source_id": source.id,
                "metric": rf.metric,
                "value": rf.value,
                "quote": rf.quote[:160],
                "reason": "value_not_in_quote",
            })
            continue

        norm_metric = normalize_metric(rf.metric)
        norm_unit = normalize_unit(rf.unit)
        norm_date = normalize_date_str(rf.date, source_date_norm)
        num = parse_numeric_value(rf.value)

        verified.append(
            ExtractedFact(
                id=f"F{idx}",
                source_id=source.id,
                metric=norm_metric,
                value=normalize_text(rf.value).strip(),
                numeric_value=num,
                unit=norm_unit,
                date=norm_date,
                basis=normalize_text(rf.basis).strip().lower(),
                location_or_grade=normalize_text(rf.location_or_grade).strip(),
                statement=strip_markdown(normalize_text(rf.statement)),
                quote=normalize_text(rf.quote).strip(),
                kind=rf.kind,
            )
        )
        idx += 1

    return verified, dropped


def merge_facts(
    facts: list[ExtractedFact],
    sources: list[CollectedSource],
) -> tuple[list[ExtractedFact], list[FactConflict]]:
    """Deduplicate verified facts, renumber F1..Fn, and detect cross-source disagreements."""
    seen: set[tuple[str, str, str, str]] = set()
    deduped: list[ExtractedFact] = []

    for f in facts:
        val_key = (
            f"{f.numeric_value:.4f}" if f.numeric_value is not None else f.value.lower()
        )
        key = (f.metric, val_key, f.date, f.source_id)
        if key in seen:
            continue
        seen.add(key)
        deduped.append(f)

    # Sort deterministically by metric priority then date
    priority = {
        "usd_inr": 1,
        "brent_crude": 2,
        "wti_crude": 3,
        "indian_crude_basket": 4,
        "hsfo": 5,
        "bitumen_vg30": 6,
        "bitumen_vg10": 7,
        "bitumen_vg40": 8,
        "bitumen_fob": 9,
        "psu_revision": 10,
        "import_parity": 11,
        "road_demand": 12,
        "rbi_policy": 13,
    }
    deduped.sort(key=lambda x: (priority.get(x.metric, 99), x.date, x.source_id))
    for i, f in enumerate(deduped, start=1):
        f.id = f"F{i}"

    # Group by (metric, unit, basis) among reported numeric facts to flag disagreements
    conflicts: list[FactConflict] = []
    source_pub = {s.id: s.publisher for s in sources}
    groups: dict[tuple[str, str, str], list[ExtractedFact]] = {}
    for f in deduped:
        if f.kind == "reported" and f.numeric_value is not None:
            groups.setdefault((f.metric, f.unit, f.basis or "general"), []).append(f)

    for (metric, unit, basis), grp in groups.items():
        if len(grp) < 2:
            continue
        distinct_sources = {f.source_id for f in grp}
        if len(distinct_sources) < 2:
            continue
        vals = [f.numeric_value for f in grp if f.numeric_value is not None]
        if not vals or min(vals) <= 0:
            continue
        spread_pct = ((max(vals) - min(vals)) / min(vals)) * 100.0
        if spread_pct >= 1.5:
            pubs = sorted({source_pub.get(f.source_id, f.source_id) for f in grp})
            conflicts.append(
                FactConflict(
                    metric=metric,
                    unit=unit,
                    description=(
                        f"{len(distinct_sources)} sources ({', '.join(pubs)}) report differing "
                        f"{metric} ({basis}) values from {min(vals):g} to {max(vals):g} {unit} "
                        f"({spread_pct:.1f}% spread)."
                    ).strip(),
                    fact_ids=[f.id for f in grp],
                )
            )

    return deduped, conflicts


def compute_confidence(
    sources: list[CollectedSource],
    facts: list[ExtractedFact],
    conflicts: list[FactConflict],
    as_of_date: str,
) -> ConfidenceAssessment:
    """Compute High/Medium/Low confidence strictly from source count, recency, and disagreements."""
    used_source_ids = {f.source_id for f in facts}
    active_sources = [s for s in sources if s.id in used_source_ids] or sources
    publishers = {s.publisher for s in active_sources if s.publisher}
    independent_count = len(publishers)

    recent_count = 0
    try:
        ref_dt = datetime.strptime(as_of_date, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        for s in active_sources:
            d = normalize_date_str(s.published_at, "unknown")
            if d != "unknown":
                dt = datetime.strptime(d, "%Y-%m-%d").replace(tzinfo=timezone.utc)
                if abs((ref_dt - dt).days) <= 14:
                    recent_count += 1
    except Exception:
        recent_count = 0

    bitumen_metrics = {"bitumen_vg10", "bitumen_vg30", "bitumen_vg40", "bitumen_fob", "psu_revision"}
    has_bitumen_price = any(f.metric in bitumen_metrics and f.kind == "reported" for f in facts)
    disagreements = len(conflicts)

    if independent_count >= 5 and recent_count >= 3 and has_bitumen_price and disagreements == 0:
        level = "High"
    elif independent_count >= 3 and recent_count >= 2 and len(facts) >= 4:
        level = "Medium"
    else:
        level = "Low"

    parts = [f"{independent_count} independent source{'s' if independent_count != 1 else ''}"]
    parts.append(f"{recent_count} recent")
    if disagreements:
        parts.append(f"{disagreements} metric disagreement{'s' if disagreements != 1 else ''}")
    if not has_bitumen_price:
        parts.append("no reported Indian bitumen price")

    return ConfidenceAssessment(
        level=level,
        reason=f"{level}: " + ", ".join(parts),
        independent_sources=independent_count,
        recent_sources=recent_count,
        disagreement_count=disagreements,
    )


def _fact_ids_to_source_ids(fact_ids: list[str], fact_map: dict[str, ExtractedFact]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for fid in fact_ids:
        f = fact_map.get(fid)
        if f and f.source_id not in seen:
            seen.add(f.source_id)
            out.append(f.source_id)
    return out


def _format_value_unit(value: str, unit: str) -> str:
    v = (value or "").strip()
    u = (unit or "").strip()
    if not u:
        return v
    if v.lower().endswith(u.lower()):
        return v
    if u == "%" and "%" in v:
        return v
    return f"{v} {u}".strip()


def _replace_fact_markers(text: str, fact_map: dict[str, ExtractedFact], source_num_map: dict[str, int]) -> str:
    """Replace [F1] citations with deduplicated numbered [1] source citations cleanly."""
    def _sub_cluster(match: re.Match) -> str:
        fids = re.findall(r"F\d+", match.group(0))
        nums: list[int] = []
        seen: set[int] = set()
        for fid in fids:
            f = fact_map.get(fid)
            if f:
                num = source_num_map.get(f.source_id)
                if num and num not in seen:
                    seen.add(num)
                    nums.append(num)
        return "".join(f"[{n}]" for n in nums)

    cleaned = re.sub(r"(?:\[F\d+\]\s*)+", _sub_cluster, strip_markdown(text))
    return re.sub(r"\s{2,}", " ", cleaned).strip()


def _pick_key_numbers(
    facts: list[ExtractedFact],
    source_map: dict[str, CollectedSource],
) -> list[ReportKeyNumber]:
    """Select up to 4 strongest sourced numeric facts across distinct metrics."""
    preferred_order = [
        ("usd_inr", "USD / INR exchange rate"),
        ("brent_crude", "Brent crude benchmark"),
        ("bitumen_vg30", "Indian VG-30 bitumen"),
        ("bitumen_vg10", "Indian VG-10 bitumen"),
        ("hsfo", "HSFO / fuel oil"),
        ("wti_crude", "WTI crude benchmark"),
        ("indian_crude_basket", "Indian crude basket"),
        ("psu_revision", "PSU bitumen revision"),
        ("rbi_policy", "RBI policy move"),
    ]
    picked: list[ReportKeyNumber] = []
    used_metrics: set[str] = set()

    # Prefer reported numeric facts first, then forecasts
    for kind_pass in ("reported", "forecast"):
        for metric_slug, default_lbl in preferred_order:
            if len(picked) >= 4 or metric_slug in used_metrics:
                continue
            candidates = [
                f for f in facts
                if f.metric == metric_slug and f.kind == kind_pass and f.numeric_value is not None
            ]
            if not candidates:
                continue
            candidates.sort(key=lambda x: x.date, reverse=True)
            best = candidates[0]
            src = source_map.get(best.source_id)
            pub = src.publisher if src else best.source_id
            lbl = default_lbl
            if best.location_or_grade:
                lbl = f"{default_lbl} ({best.location_or_grade})"
            elif best.basis:
                lbl = f"{default_lbl} ({best.basis})"
            picked.append(
                ReportKeyNumber(
                    value=best.value,
                    unit=best.unit,
                    label=lbl,
                    as_of=best.date,
                    source_ids=[best.source_id],
                    fact_id=best.id,
                    kind=best.kind,
                    forecast_source=pub if best.kind == "forecast" else "",
                )
            )
            used_metrics.add(metric_slug)
    return picked


def _build_metric_chart_block(
    *,
    metric_slugs: list[str],
    title_prefix: str,
    facts: list[ExtractedFact],
    source_map: dict[str, CollectedSource],
    prefer_layout: str = "auto",
) -> ReportBlock | None:
    """Build a strictly fact-backed chart or stat block in Python code."""
    matching = [f for f in facts if f.metric in metric_slugs and f.numeric_value is not None]
    if not matching:
        return None

    # Check if >= 3 dated points share the exact same (metric, unit, basis) for a line chart
    by_series: dict[tuple[str, str, str], list[ExtractedFact]] = {}
    for f in matching:
        if f.date != "unknown":
            by_series.setdefault((f.metric, f.unit, f.basis or "spot"), []).append(f)

    best_line_series: list[ExtractedFact] | None = None
    for series in by_series.values():
        unique_dates = {f.date: f for f in series}
        if len(unique_dates) >= 3:
            ordered = sorted(unique_dates.values(), key=lambda x: x.date)
            if best_line_series is None or len(ordered) > len(best_line_series):
                best_line_series = ordered

    if best_line_series and prefer_layout in ("auto", "line"):
        first_v = best_line_series[0].numeric_value or 0.0
        last_v = best_line_series[-1].numeric_value or 0.0
        delta = round(last_v - first_v, 4)
        pct = round((delta / first_v) * 100.0, 2) if first_v else 0.0
        unit = best_line_series[0].unit
        basis = best_line_series[0].basis or "reported"
        points = [
            {
                "date": f.date,
                "value": f.numeric_value,
                "label": f.value,
                "kind": f.kind,
                "source_id": f.source_id,
                "fact_id": f.id,
            }
            for f in best_line_series
        ]
        direction_word = "rose" if delta > 0 else ("fell" if delta < 0 else "held steady")
        return ReportBlock(
            type="line",
            title=f"{title_prefix} {direction_word} from {best_line_series[0].value} to {best_line_series[-1].value} {unit}".strip(),
            unit=unit,
            as_of=best_line_series[-1].date,
            source_ids=list(dict.fromkeys(f.source_id for f in best_line_series)),
            fact_ids=[f.id for f in best_line_series],
            data={
                "basis": basis,
                "points": points,
                "delta": delta,
                "pct_change": pct,
            },
        )

    # If >= 2 comparable points share the same unit, build a sorted horizontal bar chart (or stat row if < 2)
    by_unit: dict[str, list[ExtractedFact]] = {}
    for f in matching:
        by_unit.setdefault(f.unit, []).append(f)
    primary_unit, unit_facts = max(by_unit.items(), key=lambda kv: len(kv[1]))

    if len(unit_facts) >= 2 and prefer_layout in ("auto", "bar"):
        # Deduplicate labels and sort descending, highlighting the most recent reported value
        bars = []
        seen_lbls: set[str] = set()
        for f in sorted(unit_facts, key=lambda x: (x.kind != "reported", -(x.numeric_value or 0))):
            src = source_map.get(f.source_id)
            pub = src.publisher if src else f.source_id
            tag = "Forecast" if f.kind == "forecast" else (f.basis or "Reported")
            lbl = f"{f.location_or_grade or f.metric.replace('_', ' ').upper()} ({tag}, {f.date})"
            if lbl in seen_lbls:
                lbl = f"{lbl} - {pub}"
            seen_lbls.add(lbl)
            bars.append({
                "label": lbl,
                "value": f.numeric_value,
                "display_value": f.value,
                "kind": f.kind,
                "source_label": f"Forecast: {pub}" if f.kind == "forecast" else pub,
                "source_id": f.source_id,
                "fact_id": f.id,
                "highlight": False,
            })
        if len(bars) >= 2:
            # Highlight the latest reported bar (or first bar)
            bars[0]["highlight"] = True
            vals = [b["value"] for b in bars if b["value"] is not None]
            spread = round(max(vals) - min(vals), 4) if vals else 0.0
            return ReportBlock(
                type="bar",
                title=f"{title_prefix} benchmarks range from {min(vals):g} to {max(vals):g} {primary_unit}".strip(),
                unit=primary_unit,
                as_of=max((f.date for f in unit_facts if f.date != "unknown"), default="unknown"),
                source_ids=list(dict.fromkeys(b["source_id"] for b in bars)),
                fact_ids=[b["fact_id"] for b in bars],
                data={"bars": bars[:6], "spread": spread},
            )

    # Fewer than 2 comparable bar points -> stat block
    best = sorted(matching, key=lambda x: (x.kind != "reported", x.date), reverse=False)[0]
    src = source_map.get(best.source_id)
    pub = src.publisher if src else best.source_id
    return ReportBlock(
        type="stat",
        title=title_prefix,
        unit=best.unit,
        as_of=best.date,
        source_ids=[best.source_id],
        fact_ids=[best.id],
        data={
            "value": best.value,
            "unit": best.unit,
            "label": best.statement,
            "kind": best.kind,
            "publisher": pub,
        },
    )


def build_report_document(
    *,
    question: str,
    horizon: str,
    as_of_date: str,
    generated_at: str,
    sources: list[CollectedSource],
    facts: list[ExtractedFact],
    conflicts: list[FactConflict],
    narrative: AnalysisNarrative,
) -> ReportDocument:
    """Step E: Deterministically assemble and validate the final ReportDocument in code."""
    fact_map = {f.id: f for f in facts}
    source_map = {s.id: s for s in sources}

    # Include only sources referenced by verified facts (or all collected sources if facts are sparse)
    used_src_ids = {f.source_id for f in facts}
    active_sources = [s for s in sources if s.id in used_src_ids] or sources
    source_num_map = {s.id: idx for idx, s in enumerate(active_sources, start=1)}

    report_sources = [
        ReportSource(
            id=s.id,
            title=strip_markdown(s.title),
            publisher=s.publisher,
            url=s.url,
            published_at=normalize_date_str(s.published_at, "unknown"),
            accessed_at=s.accessed_at,
        )
        for s in active_sources
    ]

    confidence = compute_confidence(sources, facts, conflicts, as_of_date)
    key_numbers = _pick_key_numbers(facts, source_map)

    key_findings = [
        ReportKeyFinding(
            headline=strip_markdown(kf.headline),
            detail=_replace_fact_markers(kf.detail, fact_map, source_num_map),
            source_ids=_fact_ids_to_source_ids(kf.fact_ids, fact_map),
            fact_ids=[fid for fid in kf.fact_ids if fid in fact_map],
        )
        for kf in narrative.key_findings
        if _fact_ids_to_source_ids(kf.fact_ids, fact_map)
    ]

    sections: list[ReportSection] = []

    # Section: How It Connects (Process block with numbers ONLY on steps that have verified facts)
    step_defs = [
        ("crude_feedstock", "Crude & feedstock", {"brent_crude", "wti_crude", "indian_crude_basket", "hsfo"}),
        ("usd_inr_fx", "USD / INR exchange rate", {"usd_inr", "rbi_policy"}),
        ("import_refinery_cost", "Import & refinery cost", {"import_parity", "psu_revision"}),
        ("indian_bitumen_price", "Indian bitumen price", {"bitumen_vg10", "bitumen_vg30", "bitumen_vg40", "bitumen_fob"}),
        ("road_demand", "Road paving demand", {"road_demand"}),
    ]
    note_by_step = {n.step: n for n in narrative.process_notes}
    process_steps = []
    proc_sids: list[str] = []
    proc_fids: list[str] = []
    for step_key, step_title, metric_set in step_defs:
        step_facts = [f for f in facts if f.metric in metric_set]
        note = note_by_step.get(step_key)
        numeric_candidates = [f for f in step_facts if f.numeric_value is not None]
        numeric_candidates.sort(
            key=lambda f: (
                1 if f.kind == "reported" else 0,
                0 if f.basis in ("low", "high", "average", "annual change") else 1,
                f.date if f.date != "unknown" else "",
            ),
            reverse=True,
        )
        numeric_fact = numeric_candidates[0] if numeric_candidates else None
        sids = list(dict.fromkeys(
            ([numeric_fact.source_id] if numeric_fact else [])
            + (_fact_ids_to_source_ids(note.fact_ids, fact_map) if note else [])
        ))
        fids = list(dict.fromkeys(
            ([numeric_fact.id] if numeric_fact else [])
            + ([fid for fid in note.fact_ids if fid in fact_map] if note else [])
        ))
        proc_sids.extend(sids)
        proc_fids.extend(fids)
        process_steps.append({
            "step": step_key,
            "title": step_title,
            "figure": _format_value_unit(numeric_fact.value, numeric_fact.unit) if numeric_fact else "Not found",
            "kind": numeric_fact.kind if numeric_fact else "none",
            "note": _replace_fact_markers(note.summary, fact_map, source_num_map) if note else "No direct figure reported in retrieved sources.",
            "source_ids": sids,
        })

    proc_sids = list(dict.fromkeys(proc_sids))
    proc_fids = list(dict.fromkeys(proc_fids))
    if proc_sids:
        sections.append(
            ReportSection(
                id="how-it-connects",
                heading="How dollar and crude shifts transmit into Indian bitumen costs",
                takeaway="Import parity and PSU gate pricing transmit USD/INR and crude moves to road EPC margins.",
                blocks=[
                    ReportBlock(
                        type="process",
                        title="Macro-to-Indian-Bitumen Transmission Chain",
                        as_of=as_of_date,
                        source_ids=proc_sids,
                        fact_ids=proc_fids,
                        data={"steps": process_steps},
                    )
                ],
            )
        )

    # Narrative sections mapped to domain blocks
    sec_by_id = {s.section_id: s for s in narrative.sections}
    gaps: list[str] = list(dict.fromkeys(strip_markdown(g) for g in narrative.additional_gaps if g.strip()))

    # USD/INR
    if "usd-inr" in sec_by_id:
        sec = sec_by_id["usd-inr"]
        sids = _fact_ids_to_source_ids(sec.fact_ids, fact_map)
        blocks: list[ReportBlock] = []
        chart = _build_metric_chart_block(
            metric_slugs=["usd_inr"],
            title_prefix="USD/INR",
            facts=facts,
            source_map=source_map,
            prefer_layout="auto",
        )
        if chart:
            blocks.append(chart)
        blocks.append(
            ReportBlock(
                type="text",
                title=sec.heading,
                as_of=as_of_date,
                source_ids=sids,
                fact_ids=[fid for fid in sec.fact_ids if fid in fact_map],
                data={"paragraphs": [_replace_fact_markers(sec.narrative, fact_map, source_num_map)]},
            )
        )
        sections.append(ReportSection(id="usd-inr", heading=sec.heading, takeaway=sec.takeaway, blocks=blocks))

    # Crude
    if "crude" in sec_by_id:
        sec = sec_by_id["crude"]
        sids = _fact_ids_to_source_ids(sec.fact_ids, fact_map)
        blocks = []
        chart = _build_metric_chart_block(
            metric_slugs=["brent_crude", "wti_crude", "indian_crude_basket", "hsfo"],
            title_prefix="Crude & fuel benchmarks",
            facts=facts,
            source_map=source_map,
            prefer_layout="bar",
        )
        if chart:
            blocks.append(chart)
        blocks.append(
            ReportBlock(
                type="text",
                title=sec.heading,
                as_of=as_of_date,
                source_ids=sids,
                fact_ids=[fid for fid in sec.fact_ids if fid in fact_map],
                data={"paragraphs": [_replace_fact_markers(sec.narrative, fact_map, source_num_map)]},
            )
        )
        sections.append(ReportSection(id="crude", heading=sec.heading, takeaway=sec.takeaway, blocks=blocks))

    # Indian bitumen price
    bitumen_facts = [
        f for f in facts
        if f.metric in {"bitumen_vg10", "bitumen_vg30", "bitumen_vg40", "bitumen_fob", "psu_revision"}
    ]
    if bitumen_facts:
        sec = sec_by_id.get("indian-bitumen-price")
        rows = []
        for f in bitumen_facts:
            src = source_map.get(f.source_id)
            rows.append({
                "grade": f.location_or_grade or f.metric.replace("bitumen_", "").upper(),
                "value": _format_value_unit(f.value, f.unit),
                "basis": f.basis or f.kind,
                "date": f.date,
                "source": src.publisher if src else f.source_id,
                "source_id": f.source_id,
                "fact_id": f.id,
            })
        sids = list(dict.fromkeys(r["source_id"] for r in rows))
        blocks = [
            ReportBlock(
                type="table",
                title="Reported Indian bitumen prices and revisions",
                as_of=as_of_date,
                source_ids=sids,
                fact_ids=[r["fact_id"] for r in rows],
                data={
                    "columns": ["Grade / Location", "Price / Change", "Basis", "Date", "Source"],
                    "rows": [[r["grade"], r["value"], r["basis"], r["date"], r["source"]] for r in rows],
                },
            )
        ]
        if sec:
            blocks.append(
                ReportBlock(
                    type="text",
                    title=sec.heading,
                    as_of=as_of_date,
                    source_ids=_fact_ids_to_source_ids(sec.fact_ids, fact_map) or sids,
                    fact_ids=[fid for fid in sec.fact_ids if fid in fact_map],
                    data={"paragraphs": [_replace_fact_markers(sec.narrative, fact_map, source_num_map)]},
                )
            )
        sections.append(
            ReportSection(
                id="indian-bitumen-price",
                heading=sec.heading if sec else "Reported Indian bitumen prices",
                takeaway=sec.takeaway if sec else "Observed Indian bitumen prices and PSU revision markers.",
                blocks=blocks,
            )
        )
    else:
        msg = "No dated Indian bitumen spot or PSU depot prices were found in the retrieved sources; bitumen price is not estimated from crude."
        if msg not in gaps:
            gaps.append(msg)

    # Demand
    if "demand" in sec_by_id:
        sec = sec_by_id["demand"]
        sids = _fact_ids_to_source_ids(sec.fact_ids, fact_map)
        sections.append(
            ReportSection(
                id="demand",
                heading=sec.heading,
                takeaway=sec.takeaway,
                blocks=[
                    ReportBlock(
                        type="text",
                        title=sec.heading,
                        as_of=as_of_date,
                        source_ids=sids,
                        fact_ids=[fid for fid in sec.fact_ids if fid in fact_map],
                        data={"paragraphs": [_replace_fact_markers(sec.narrative, fact_map, source_num_map)]},
                    )
                ],
            )
        )

    # Scenarios (Bear / Base / Bull side by side)
    if narrative.scenarios:
        scen_sids = list(dict.fromkeys(
            sid for s in narrative.scenarios for sid in _fact_ids_to_source_ids(s.fact_ids, fact_map)
        ))
        scen_fids = list(dict.fromkeys(
            fid for s in narrative.scenarios for fid in s.fact_ids if fid in fact_map
        ))
        if scen_sids:
            by_case = {s.case: s for s in narrative.scenarios}
            rows = []
            for c_name in ("Bear", "Base", "Bull"):
                sc = by_case.get(c_name)
                if sc:
                    rows.append({
                        "case": c_name,
                        "direction": sc.direction,
                        "conditions": _replace_fact_markers(sc.conditions, fact_map, source_num_map),
                        "price_range": sc.price_range or "Not found",
                    })
            sections.append(
                ReportSection(
                    id="scenarios",
                    heading=f"{horizon} price and demand scenarios",
                    takeaway="Conditional paths tied to rupee stability, Brent direction, and PSU revision cadence.",
                    blocks=[
                        ReportBlock(
                            type="comparison",
                            title=f"Bear, Base and Bull paths ({horizon} horizon)",
                            as_of=as_of_date,
                            source_ids=scen_sids,
                            fact_ids=scen_fids,
                            data={"scenarios": rows},
                        )
                    ],
                )
            )

    # What to watch (timeline + invalidation triggers)
    dated_watch = [w for w in narrative.watch_items if _fact_ids_to_source_ids(w.fact_ids, fact_map)]
    if dated_watch or narrative.invalidation_triggers:
        watch_blocks: list[ReportBlock] = []
        watch_sids = list(dict.fromkeys(
            sid for w in dated_watch for sid in _fact_ids_to_source_ids(w.fact_ids, fact_map)
        )) or [s.id for s in active_sources[:1]]
        if dated_watch:
            watch_blocks.append(
                ReportBlock(
                    type="timeline",
                    title="Upcoming catalysts and dated signposts",
                    as_of=as_of_date,
                    source_ids=watch_sids,
                    fact_ids=[fid for w in dated_watch for fid in w.fact_ids if fid in fact_map],
                    data={
                        "events": [
                            {
                                "date": w.date,
                                "event": strip_markdown(w.event),
                                "detail": _replace_fact_markers(w.why_it_matters, fact_map, source_num_map),
                            }
                            for w in dated_watch
                        ]
                    },
                )
            )
        if narrative.invalidation_triggers:
            watch_blocks.append(
                ReportBlock(
                    type="callout",
                    title="What would change this view",
                    as_of=as_of_date,
                    source_ids=watch_sids,
                    data={"items": [strip_markdown(t) for t in narrative.invalidation_triggers]},
                )
            )
        sections.append(
            ReportSection(
                id="what-to-watch",
                heading="Key dates and view-changing triggers to watch",
                takeaway="Monitor RBI FX actions, Brent support/resistance, and PSU 1st/16th circulars.",
                blocks=watch_blocks,
            )
        )

    for c in conflicts:
        if c.description not in gaps:
            gaps.append(f"Sources disagree: {c.description}")

    return ReportDocument(
        title=strip_markdown(narrative.title)[:90],
        question=question,
        horizon=horizon if horizon in ("1M", "3M") else "1M",
        generated_at=generated_at,
        answer=_replace_fact_markers(narrative.answer, fact_map, source_num_map),
        price_direction=narrative.price_direction,
        demand_direction=narrative.demand_direction,
        confidence=confidence,
        key_findings=key_findings,
        key_numbers=key_numbers,
        sections=sections,
        recommendations=[
            ReportRecommendation(
                action=strip_markdown(r.action),
                why=_replace_fact_markers(r.why, fact_map, source_num_map),
                source_ids=_fact_ids_to_source_ids(r.fact_ids, fact_map),
                fact_ids=[fid for fid in r.fact_ids if fid in fact_map],
            )
            for r in narrative.recommendations
            if _fact_ids_to_source_ids(r.fact_ids, fact_map)
        ],
        gaps=gaps,
        sources=report_sources,
    )
