from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock, patch

from langchain_core.messages import AIMessage
import pytest
from pydantic import ValidationError

from agents import _coerce_text, invoke_with_json_repair
from pdf_report import generate_daily_pdf
import pipeline
from schemas import (
    CommodityImpactOutlook,
    EvidenceItem,
    FxPetroleumResearchBrief,
    MacroPricingNewsItem,
)
import tools


def _sample_research_brief() -> FxPetroleumResearchBrief:
    return FxPetroleumResearchBrief(
        executive_summary=(
            "A firmer US dollar near Rs. 85.40/USD combined with resilient Brent crude and HSFO crack spreads "
            "is elevating Indian landed import-parity bitumen costs. Fortnightly PSU pricing revisions by IOCL, "
            "BPCL, and HPCL remain sensitive to both Indian crude basket levels and rupee depreciation."
        ),
        usd_inr_snapshot="USD/INR traded around Rs. 85.40/USD amid broad DXY strength and RBI liquidity smoothing.",
        petroleum_benchmark_snapshot="Brent crude held near $74.20/bbl with Singapore 380cst HSFO firmer, raising FOB bitumen parity.",
        what_summary="The Indian rupee weakened against the US dollar while crude and HSFO benchmarks firmed ahead of the mid-month PSU pricing window.",
        how_summary="Because imported Middle East and Singapore bitumen cargoes are invoiced in USD, every Re. 1/USD depreciation raises landed INR/MT cost directly and feeds into PSU import-parity formulas.",
        future_impact_summary="Over 1M-3M, elevated landed import costs tighten importer margins unless domestic PSU rack prices adjust upward, supporting firm VG-30 realizations during active post-monsoon highway paving.",
        news_items=[
            MacroPricingNewsItem(
                headline="Rupee Depreciation Near Rs. 85.40/USD Lifts Imported Bitumen Parity",
                driver_category="USD/INR Exchange Rate",
                what="USD/INR edged toward Rs. 85.40/USD over the past week, increasing USD-denominated cargo settlement costs for west-coast bitumen importers.",
                how="Higher INR conversion rates raise landed import parity in INR/MT on FOB Persian Gulf parcels, narrowing the discount of imported bulk VG-30 versus domestic PSU refineries.",
                future_impact="Importers may slow unhedged spot bookings over 1M-3M, shifting marginal road EPC contractor demand back toward IOCL, BPCL, and HPCL bulk racks.",
                demand_signal="mixed",
                price_signal="bullish",
                source_url="https://example.com/usd-inr-bitumen",
                published_date="2026-12-07",
                retrieved_at="2026-12-09T09:00:00+00:00",
            )
        ],
        evidence=[
            EvidenceItem(
                claim="USD/INR traded near Rs. 85.40/USD while Brent crude averaged $74.20/bbl in early December 2026.",
                source_url="https://example.com/usd-inr-bitumen",
                published_date="2026-12-07",
                retrieved_at="2026-12-09T09:00:00+00:00",
            )
        ],
        data_gaps=["Exact 16 December PSU fortnightly circular is pending official release."],
    )


def _sample_commodity_impact() -> CommodityImpactOutlook:
    return CommodityImpactOutlook(
        horizon="1M",
        demand_bias="increasing",
        demand_outlook_summary="Post-monsoon NHAI and MoRTH highway paving keeps baseline VG-30/VG-40 demand resilient even as contractors monitor PSU price revisions.",
        demand_mechanisms=[
            "Expectation of upward PSU fortnightly revisions accelerates pre-revision contractor bulk lifting.",
            "Costlier USD-priced imports shift marginal procurement toward domestic PSU refineries.",
        ],
        commodity_price_bias="bullish",
        commodity_price_what="Observed USD/INR near Rs. 85.40/USD, Brent at $74.20/bbl, and reference VG-30 Bulk at ₹48,900/MT.",
        commodity_price_how="Higher USD/INR and firmer HSFO feedstock expand the import-parity floor and lift PSU refinery transfer realizations on 1st/16th revisions.",
        commodity_price_future_impact="Indian VG-30 and VG-40 INR/MT prices carry an upward bias over 1M-3M unless crude retreats sharply or the rupee appreciates.",
        observed_reference_prices=[
            "USD/INR Spot: Rs. 85.40/USD (example FX desk, 2026-12-07)",
            "Brent Crude: $74.20/bbl (example benchmark, 2026-12-07)",
            "VG-30 Bulk Ex-Refinery: ₹48,900/MT (example benchmark, 2026-12-07)",
        ],
        scenario_bear="Brent drops below $68/bbl alongside rupee appreciation below 84.0, prompting PSU downward revisions and cautious buyer destocking.",
        scenario_base="Brent holds $72-76/bbl and USD/INR remains 85.0-85.8, yielding modest upward PSU adjustments and steady highway paving offtake.",
        scenario_bull="Crude spikes above $80/bbl or USD/INR breaches 86.5, driving sharp landed import cost inflation and aggressive pre-revision restocking.",
        confidence=72,
        key_catalysts=["16 December IOCL/BPCL/HPCL fortnightly price circular", "RBI FX intervention near 85.50/USD", "Brent & Singapore HSFO crack spread"],
        invalidation_triggers=["Sustained Brent crude decline below $68/bbl", "Sudden MoRTH highway project execution slowdown"],
        contradictions=["Firm domestic paving demand persists despite higher imported bitumen landed costs."],
        data_gaps=["Official 16 Dec PSU fortnightly bitumen circular not yet published."],
    )


def test_schemas_validation():
    brief = _sample_research_brief()
    impact = _sample_commodity_impact()
    assert brief.topic == "usd_inr_petroleum_indian_bitumen"
    assert impact.confidence == 72

    with pytest.raises(ValidationError):
        CommodityImpactOutlook(**{**impact.model_dump(), "confidence": 120})


def test_fetch_url_text_skips_binary_and_strips_scripts():
    pdf_resp = MagicMock()
    pdf_resp.is_redirect = False
    pdf_resp.is_permanent_redirect = False
    pdf_resp.status_code = 200
    pdf_resp.headers = {"Content-Type": "application/pdf"}
    pdf_resp.raise_for_status.return_value = None

    with (
        patch("tools.validate_public_http_url", return_value="https://example.com/report.pdf"),
        patch("tools.requests.get", return_value=pdf_resp),
    ):
        res = tools.fetch_url_text("https://example.com/report.pdf")
    assert res.startswith("SCRAPE_ERROR: unsupported content-type")

    html_resp = MagicMock()
    html_resp.is_redirect = False
    html_resp.is_permanent_redirect = False
    html_resp.status_code = 200
    html_resp.headers = {"Content-Type": "text/html; charset=utf-8"}
    html_resp.text = "<html><script>bad()</script><body><p>USD INR and crude bitumen news.</p></body></html>"
    html_resp.raise_for_status.return_value = None

    with (
        patch("tools.validate_public_http_url", return_value="https://example.com/news"),
        patch("tools.requests.get", return_value=html_resp),
    ):
        res_html = tools.fetch_url_text("https://example.com/news")
    assert "USD INR and crude bitumen news." in res_html
    assert "bad()" not in res_html


def test_gather_macro_evidence_deduplicates_and_recovers():
    duplicate_hit = {
        "title": "USD INR Bitumen Update",
        "url": "https://example.com/shared",
        "published_date": "2026-12-07",
        "retrieved_at": "2026-12-09T10:00:00+00:00",
        "snippet": "Rupee weakness affects bitumen import parity.",
    }
    bad_hit = {
        "title": "Blocked Site",
        "url": "https://example.com/blocked",
        "published_date": "unknown",
        "retrieved_at": "2026-12-09T10:00:00+00:00",
        "snippet": "Some snippet.",
    }

    with (
        patch("pipeline.fetch_search_results", side_effect=[[duplicate_hit, bad_hit], [duplicate_hit], [{"error": "timeout"}], []]),
        patch("pipeline.fetch_url_text", side_effect=["Body text for shared.", "SCRAPE_ERROR: 403 Forbidden"]),
    ):
        evidence_text, errors = pipeline._gather_macro_evidence()

    assert evidence_text.count("https://example.com/shared") == 1
    assert any("403 Forbidden" in e for e in errors)
    assert any("timeout" in e for e in errors)


def test_invoke_with_json_repair_fallback_handles_list_content():
    failing_chain = MagicMock()
    failing_chain.invoke.side_effect = ValueError("Malformed structured output")

    expected = _sample_research_brief()
    raw_msg = AIMessage(content=[{"type": "thinking", "thinking": "hmm"}, {"type": "text", "text": "not json"}])
    repaired_msg = AIMessage(
        content=[
            {"type": "thinking", "thinking": "repairing"},
            {"type": "text", "text": f"```json\n{expected.model_dump_json()}\n```"},
        ]
    )

    fake_prompt = MagicMock()
    raw_runnable = MagicMock()
    raw_runnable.invoke.return_value = raw_msg
    repair_runnable = MagicMock()
    repair_runnable.invoke.return_value = repaired_msg
    fake_prompt.__or__.return_value = raw_runnable

    with (
        patch("agents.json_repair_prompt") as mock_repair_prompt,
        patch("agents.get_fallback_llm", return_value=object()),
    ):
        mock_repair_prompt.__or__.return_value = repair_runnable
        out = invoke_with_json_repair(failing_chain, fake_prompt, {"x": 1}, FxPetroleumResearchBrief)

    assert out.what_summary == expected.what_summary
    assert _coerce_text(repaired_msg).startswith("```json")


def test_gather_macro_evidence_triggers_fallback_when_empty():
    fallback_hit = {
        "title": "Fallback Macro Bitumen News",
        "url": "https://example.com/fallback",
        "published_date": "2026-10-01",
        "retrieved_at": "2026-12-09T10:00:00+00:00",
        "snippet": "Crude and USD/INR impact on Indian VG-30 bitumen.",
    }
    with (
        patch("pipeline.fetch_search_results", side_effect=[[], [], [], [], [fallback_hit]]),
        patch("pipeline.fetch_url_text", return_value="Fallback body."),
    ):
        evidence_text, errors = pipeline._gather_macro_evidence()

    assert "https://example.com/fallback" in evidence_text
    assert errors == []


def test_generate_daily_pdf_handles_none_fields(tmp_path: Path):
    artifact = {
        "as_of_date": "2026-12-09",
        "horizon": "1M",
        "custom_focus": None,
        "macro_research": {
            "executive_summary": None,
            "usd_inr_snapshot": None,
            "petroleum_benchmark_snapshot": None,
            "what_summary": "FX and crude update.",
            "how_summary": "Import parity transmission.",
            "future_impact_summary": "Supports firm INR/MT pricing.",
            "news_items": None,
            "evidence": None,
            "data_gaps": None,
        },
        "commodity_impact": {
            "demand_bias": "increasing",
            "demand_outlook_summary": "Steady demand.",
            "demand_mechanisms": None,
            "commodity_price_bias": "mixed",
            "commodity_price_what": "No verified price.",
            "commodity_price_how": "FX pass-through.",
            "commodity_price_future_impact": "Range-bound.",
            "observed_reference_prices": None,
            "scenario_bear": "Crude drop.",
            "scenario_base": "Balanced.",
            "scenario_bull": "Rupee weakens.",
            "confidence": 55,
            "key_catalysts": None,
            "invalidation_triggers": None,
            "contradictions": None,
            "data_gaps": None,
        },
        "errors": None,
    }
    pdf_file = generate_daily_pdf(artifact, str(tmp_path / "2026-12-09.pdf"))
    assert pdf_file.exists()
    assert pdf_file.read_bytes().startswith(b"%PDF-1.4")


def test_generate_daily_pdf_valid_structure_with_w3_symbol(tmp_path: Path):
    brief = _sample_research_brief()
    impact = _sample_commodity_impact()
    extra_items = [
        MacroPricingNewsItem(
            headline=f"Brent & HSFO Crack Shift Impacting PSU Revision Cycle {i}",
            driver_category="Petroleum & Crude Benchmark",
            what="Brent crude and Singapore 380cst HSFO spreads firmed ahead of the fortnightly PSU pricing review.",
            how="Refinery gate transfer formulas incorporate trailing Indian crude basket and HSFO benchmarks converted via USD/INR.",
            future_impact="Raises probability of upward VG-30/VG-40 bulk revision over the 1M-3M paving window.",
            demand_signal="positive",
            price_signal="bullish",
            source_url=f"https://example.com/macro-{i}",
            published_date="2026-12-07",
            retrieved_at="2026-12-09T09:00:00+00:00",
        )
        for i in range(1, 6)
    ]
    brief.news_items.extend(extra_items)

    artifact = {
        "as_of_date": "2026-12-09",
        "horizon": "1M",
        "custom_focus": "USD/INR and Brent crude",
        "macro_research": brief.model_dump(),
        "commodity_impact": impact.model_dump(),
        "errors": [],
    }
    pdf_file = generate_daily_pdf(artifact, tmp_path / "2026-12-09.pdf")
    raw = pdf_file.read_bytes()
    assert pdf_file.exists()
    assert raw.startswith(b"%PDF-1.4")
    assert b"/Times-Roman" in raw and b"/Helvetica-Bold" in raw
    assert b"EXECUTIVE ABSTRACT" in raw and b"Table 1:" in raw and b"Table 2:" in raw
    assert b"USD / INR EXCHANGE RATE BASELINE" in raw and b"PETROLEUM & CRUDE BENCHMARKS" in raw
    assert b"Page 1 of " in raw and b"Page 2 of " in raw
    assert b"W\xb3" in raw  # WinAnsi W³ symbol
    assert b"(W) Tj" in raw and b"(3) Tj" in raw  # Vector W³ crest elements
    assert b"xref" in raw
    assert raw.rstrip().endswith(b"%%EOF")
    assert b"Rs. 48,900/MT" in raw
    assert b"WHAT" in raw and b"HOW" in raw and b"FUTURE IMPACT" in raw


def test_run_macro_pipeline_dry_run(tmp_path: Path):
    import json
    from schemas import AnalysisNarrative, CollectedSource, SourceFactList, RawExtractedFact

    fixture = json.loads(Path("tests/fixtures/real_run_fixture.json").read_text(encoding="utf-8"))
    sources = [CollectedSource.model_validate(s) for s in fixture["collected_sources"]]
    narrative = AnalysisNarrative.model_validate(fixture["analysis_narrative"])

    def _fake_extract(source_id: str, **kwargs):
        matching = [
            RawExtractedFact(
                metric=f["metric"],
                value=f["value"],
                unit=f["unit"],
                date=f["date"],
                basis=f["basis"],
                location_or_grade=f["location_or_grade"],
                statement=f["statement"],
                quote=f["quote"],
                kind=f["kind"],
            )
            for f in fixture["extracted_facts"]
            if f["source_id"] == source_id
        ]
        return SourceFactList(facts=matching), {"task": f"extract_{source_id}", "total_tokens": 100}

    with (
        patch("pipeline.collect_sources", return_value=(sources, [])),
        patch("pipeline.extract_facts_from_source", side_effect=_fake_extract),
        patch("pipeline.write_analysis_narrative", return_value=(narrative, [{"task": "write_analysis", "total_tokens": 500}])),
        patch("pipeline.FACT_CACHE_PATH", tmp_path / ".fact_cache.json"),
    ):
        artifact = pipeline.run_research_pipeline(
            question=fixture["question"],
            horizon="1M",
            runs_dir=tmp_path,
            generate_pdf=False,
        )

    json_path = Path(artifact["artifact_path"])
    assert json_path.exists()
    assert artifact["status"] == "completed"
    assert artifact["report"]["confidence"]["level"] in ("High", "Medium", "Low")
    assert len(artifact["merged_facts"]) == len(fixture["merged_facts"])


def test_redact_secrets_masks_api_keys(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_DummyGroqSecretValue1234567890")
    monkeypatch.setenv("TAVILY_API_KEY", "tvly-dummy-secret-token-xyz")
    msg = "Error calling gsk_DummyGroqSecretValue1234567890 and tvly-dummy-secret-token-xyz"
    redacted = tools.redact_secrets(msg)
    assert "gsk_DummyGroqSecretValue1234567890" not in redacted
    assert "tvly-dummy-secret-token-xyz" not in redacted
    assert "[REDACTED_GROQ_API_KEY]" in redacted
    assert "[REDACTED_TAVILY_API_KEY]" in redacted


def test_validate_groq_models_reports_unavailable_model(monkeypatch):
    import agents

    monkeypatch.setenv("GROQ_API_KEY", "gsk_DummyGroqSecretValue1234567890")
    monkeypatch.setenv("GROQ_MODEL", "missing-model-id")
    fake_models = MagicMock()
    fake_models.data = [MagicMock(id="openai/gpt-oss-120b"), MagicMock(id="openai/gpt-oss-20b")]
    fake_client = MagicMock()
    fake_client.models.list.return_value = fake_models

    with patch("agents.Groq", return_value=fake_client):
        with pytest.raises(RuntimeError) as exc_info:
            agents.validate_groq_models()

    assert "GROQ_MODEL=missing-model-id" in str(exc_info.value)
    assert "openai/gpt-oss-120b" in str(exc_info.value)

