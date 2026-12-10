from pathlib import Path
import json
from unittest.mock import MagicMock, patch

import pytest

from agents import strip_markdown, validate_analysis_narrative
from design.tokens_loader import build_tokens_css, load_tokens
import pipeline
from report_builder import (
    build_report_document,
    compute_confidence,
    merge_facts,
    normalize_date_str,
    verify_extracted_facts,
)
from schemas import (
    AnalysisFindingDraft,
    AnalysisNarrative,
    AnalysisSectionDraft,
    CollectedSource,
    ExtractedFact,
    ProcessStepNote,
    RawExtractedFact,
    ScenarioNarrativeDraft,
)
import tools


def test_ssrf_url_validation_blocks_private_and_non_http():
    with pytest.raises(ValueError):
        tools.validate_public_http_url("file:///etc/passwd", resolve_dns=False)
    with pytest.raises(ValueError):
        tools.validate_public_http_url("http://127.0.0.1:8000/secret", resolve_dns=False)
    with pytest.raises(ValueError):
        tools.validate_public_http_url("http://localhost/admin", resolve_dns=False)
    with pytest.raises(ValueError):
        tools.validate_public_http_url("http://169.254.169.254/latest/meta-data", resolve_dns=False)
    with pytest.raises(ValueError):
        tools.validate_public_http_url("http://10.0.0.5/internal", resolve_dns=False)


def test_fetch_url_text_blocks_redirect_to_localhost():
    redirect_resp = MagicMock()
    redirect_resp.is_redirect = True
    redirect_resp.is_permanent_redirect = False
    redirect_resp.status_code = 302
    redirect_resp.headers = {"Location": "http://127.0.0.1:8000/internal"}

    with (
        patch("tools.validate_public_http_url", side_effect=["https://example.com/a", ValueError("Blocked private or reserved IP address: 127.0.0.1")]),
        patch("tools.requests.get", return_value=redirect_resp),
    ):
        out = tools.fetch_url_text("https://example.com/a")
    assert out.startswith("SCRAPE_ERROR:")
    assert "Blocked" in out


def test_normalize_text_fixes_unicode_hyphens_and_spaces():
    raw = "low\u201192s and 3\u20114\u202fDecember\u00a02026"
    assert tools.normalize_text(raw) == "low-92s and 3-4 December 2026"


def test_verify_extracted_facts_drops_ungrounded_quotes_and_values():
    src = CollectedSource(
        id="S1",
        title="Rupee and Crude Report",
        publisher="example.com",
        url="https://example.com/report",
        published_at="Thu, 03 Dec 2026 15:48:55 GMT",
        accessed_at="2026-12-10T06:00:00Z",
        cleaned_text="The rupee closed at 92.97 per US dollar while Brent crude held at $93.29 per barrel.",
    )
    raw = [
        RawExtractedFact(
            metric="usd_inr",
            value="92.97",
            unit="INR/USD",
            date="03 Dec 2026",
            basis="closing",
            statement="Rupee closed at 92.97 INR/USD.",
            quote="The rupee closed at 92.97 per US dollar",
            kind="reported",
        ),
        RawExtractedFact(
            metric="brent_crude",
            value="99.99",
            unit="USD/bbl",
            date="2026-12-03",
            statement="Hallucinated value not in quote.",
            quote="Brent crude held at $93.29 per barrel.",
            kind="reported",
        ),
        RawExtractedFact(
            metric="bitumen_vg30",
            value="50000",
            unit="INR/MT",
            date="2026-12-03",
            statement="Quote not present in source.",
            quote="VG-30 bitumen was 50000 INR/MT.",
            kind="reported",
        ),
    ]
    verified, dropped = verify_extracted_facts(raw, src)
    assert len(verified) == 1
    assert verified[0].value == "92.97"
    assert verified[0].date == "2026-12-03"
    assert len(dropped) == 2
    reasons = {d["reason"] for d in dropped}
    assert reasons == {"value_not_in_quote", "quote_not_in_source"}


def test_merge_facts_detects_disagreement_and_computes_confidence():
    sources = [
        CollectedSource(id="S1", title="A", publisher="pub-a.com", url="https://pub-a.com/1", published_at="2026-12-09", accessed_at="2026-12-10T00:00:00Z"),
        CollectedSource(id="S2", title="B", publisher="pub-b.com", url="https://pub-b.com/2", published_at="2026-12-08", accessed_at="2026-12-10T00:00:00Z"),
        CollectedSource(id="S3", title="C", publisher="pub-c.com", url="https://pub-c.com/3", published_at="2026-12-07", accessed_at="2026-12-10T00:00:00Z"),
    ]
    facts = [
        ExtractedFact(id="F1", source_id="S1", metric="brent_crude", value="93.29", numeric_value=93.29, unit="USD/bbl", date="2026-12-09", basis="spot", statement="Brent at 93.29", quote="93.29", kind="reported"),
        ExtractedFact(id="F2", source_id="S2", metric="brent_crude", value="88.50", numeric_value=88.50, unit="USD/bbl", date="2026-12-08", basis="spot", statement="Brent at 88.50", quote="88.50", kind="reported"),
        ExtractedFact(id="F3", source_id="S3", metric="usd_inr", value="92.97", numeric_value=92.97, unit="INR/USD", date="2026-12-07", basis="closing", statement="INR at 92.97", quote="92.97", kind="reported"),
        ExtractedFact(id="F4", source_id="S3", metric="usd_inr", value="93.00", numeric_value=93.00, unit="INR/USD", date="2026-12-08", basis="closing", statement="INR at 93.00", quote="93.00", kind="reported"),
    ]
    merged, conflicts = merge_facts(facts, sources)
    assert len(merged) == 4
    assert len(conflicts) == 1
    assert conflicts[0].metric == "brent_crude"

    conf = compute_confidence(sources, merged, conflicts, "2026-12-10")
    assert conf.level == "Medium"
    assert "disagreement" in conf.reason
    assert "no reported Indian bitumen price" in conf.reason


def test_validate_analysis_narrative_rejects_duplicates_and_missing_citations():
    facts = [
        ExtractedFact(id="F1", source_id="S1", metric="usd_inr", value="92.97", numeric_value=92.97, unit="INR/USD", date="2026-12-07", basis="closing", statement="Rupee at 92.97", quote="92.97", kind="reported"),
        ExtractedFact(id="F2", source_id="S2", metric="brent_crude", value="93.29", numeric_value=93.29, unit="USD/bbl", date="2026-12-08", basis="spot", statement="Brent at 93.29", quote="93.29", kind="reported"),
        ExtractedFact(id="F3", source_id="S2", metric="road_demand", value="steady", unit="", date="2026-12-08", statement="Road paving demand steady", quote="steady", kind="opinion"),
    ]
    dup_para = "The rupee closed near 92.97 INR/USD while Brent crude reached 93.29 USD/bbl, raising import costs for Indian bitumen."
    bad_narrative = AnalysisNarrative(
        title="Rupee and crude lift costs",
        answer=dup_para,
        price_direction="Rising",
        demand_direction="Steady",
        key_findings=[
            AnalysisFindingDraft(headline="Rupee fell", detail="INR weakened [F1].", fact_ids=["F1"]),
            AnalysisFindingDraft(headline="Brent rose", detail="Brent climbed [F2].", fact_ids=["F2"]),
            AnalysisFindingDraft(headline="No citation", detail="Uncited claim.", fact_ids=[]),
        ],
        sections=[
            AnalysisSectionDraft(section_id="usd-inr", heading="What -- USD/INR", takeaway="Rupee fell.", narrative=dup_para, fact_ids=["F1"]),
        ],
        scenarios=[
            ScenarioNarrativeDraft(case="Bear", direction="Rising", conditions="Weak INR [F1].", fact_ids=["F1"]),
            ScenarioNarrativeDraft(case="Base", direction="Steady", conditions="Range-bound [F2].", fact_ids=["F2"]),
            ScenarioNarrativeDraft(case="Bull", direction="Falling", conditions="Crude drops [F2].", fact_ids=["F2"]),
        ],
    )
    errs = validate_analysis_narrative(bad_narrative, facts)
    assert any("no valid fact_ids" in e for e in errs)
    assert any("forbidden label" in e for e in errs)
    assert any("Repeated or near-identical text" in e for e in errs)
    assert any("missing even though facts exist" in e for e in errs)


def test_validate_research_question_blocks_off_topic():
    ok, _ = pipeline.validate_research_question("How is USD/INR affecting VG-30 bitumen prices?")
    assert ok is True
    bad_ok, msg = pipeline.validate_research_question("What is the best pizza recipe in Naples?")
    assert bad_ok is False
    assert "Indian bitumen" in msg


def test_tokens_css_matches_tokens_json():
    tokens = load_tokens()
    expected_css = build_tokens_css(tokens)
    actual_css = Path("static/tokens.css").read_text(encoding="utf-8")
    assert actual_css == expected_css
    assert tokens["colors"]["canvas"] in actual_css
    assert tokens["colors"]["accent"] in actual_css
