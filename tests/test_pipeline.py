from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock, patch

from langchain_core.messages import AIMessage
import pytest
from pydantic import ValidationError

from agents import _coerce_text, invoke_with_json_repair
from pdf_report import generate_daily_pdf
import pipeline
from schemas import CommodityImpactOutlook, EvidenceItem, StorageNewsItem, StorageResearchBrief
import tools


def _sample_research_brief() -> StorageResearchBrief:
    return StorageResearchBrief(
        executive_summary="Heated mobile tank adoption and port tankage upgrades are expanding bulk bitumen buffer capacity.",
        what_summary="Manufacturers introduced modular thermal-oil heated tanks and a coastal terminal added heated storage.",
        how_summary="Insulated heated tanks cut reheating fuel losses and allow bulk bitumen stocking ahead of paving bursts.",
        future_impact_summary="Lower demurrage and smoother bulk availability support higher paving offtake and cap extreme price spikes.",
        news_items=[
            StorageNewsItem(
                headline="Modular Heated Bitumen Storage Tanks Deployed at Western Corridor",
                device_or_infrastructure_type="Portable thermal-oil heated tank",
                what="Contractors deployed 60 KL skid-mounted heated bitumen tanks near highway batching plants.",
                how="Maintains VG-30/VG-40 at 150-165C with lower diesel burner consumption and eliminates drum decanting loss.",
                future_impact="Raises bulk bitumen share over drummed supply and stabilizes peak-season project demand over 1M-3M.",
                demand_signal="positive",
                price_signal="mixed",
                source_url="https://example.com/modular-tank-news",
                published_date="2026-12-06",
                retrieved_at="2026-12-08T09:00:00+00:00",
            )
        ],
        evidence=[
            EvidenceItem(
                claim="Modular 60 KL heated tanks reduce decanting losses versus packed drums.",
                source_url="https://example.com/modular-tank-news",
                published_date="2026-12-06",
                retrieved_at="2026-12-08T09:00:00+00:00",
            )
        ],
        data_gaps=["Exact nationwide heated port tankage utilization percentage is not published."],
    )


def _sample_commodity_impact() -> CommodityImpactOutlook:
    return CommodityImpactOutlook(
        horizon="1M",
        demand_bias="increasing",
        demand_outlook_summary="Improved heated tank availability supports pre-monsoon and post-monsoon bulk bitumen offtake.",
        demand_mechanisms=[
            "Portable site storage cuts contractor downtime and raises daily paving throughput.",
            "Heated port tankage allows larger bulk parcel imports without immediate road-tanker bottlenecks.",
        ],
        commodity_price_bias="mixed",
        commodity_price_what="Observed VG-30 Bulk reference cited at ₹85,440/MT; current fortnightly PSU revision pending.",
        commodity_price_how="Expanded storage dampens localized scarcity premiums while lifting steady bulk procurement.",
        commodity_price_future_impact="Bulk-to-drum spread narrows over 1M-3M as heated storage replaces drummed logistics.",
        observed_reference_prices=["VG-30 Bulk: ₹85,440/MT (example benchmark, 2026-12-06)"],
        scenario_bear="Weak highway execution leaves new heated tanks underutilized, pressuring bulk spot realizations.",
        scenario_base="Steady paving demand absorbs added tankage capacity; commodity prices track crude/HSFO within a stable range.",
        scenario_bull="Pre-monsoon stocking surge fills coastal heated tanks rapidly, tightening near-term bulk availability.",
        confidence=68,
        key_catalysts=["Coastal terminal heated tankage commissioning", "Shift from packed drums to bulk heated storage"],
        invalidation_triggers=["Delayed MoRTH/NHAI paving releases causing tankage inventory overhang"],
        contradictions=["Higher terminal capacity eases bottlenecks even as contractor stocking raises near-term offtake."],
        data_gaps=["Official 01 Dec PSU fortnightly circular missing."],
    )


def test_schemas_validation():
    brief = _sample_research_brief()
    impact = _sample_commodity_impact()
    assert brief.topic == "bitumen_storage_devices"
    assert impact.confidence == 68

    with pytest.raises(ValidationError):
        CommodityImpactOutlook(**{**impact.model_dump(), "confidence": 120})


def test_fetch_url_text_skips_binary_and_strips_scripts():
    pdf_resp = MagicMock()
    pdf_resp.headers = {"Content-Type": "application/pdf"}
    pdf_resp.raise_for_status.return_value = None

    with patch("tools.requests.get", return_value=pdf_resp):
        res = tools.fetch_url_text("https://example.com/report.pdf")
    assert res.startswith("SCRAPE_ERROR: unsupported content-type")

    html_resp = MagicMock()
    html_resp.headers = {"Content-Type": "text/html; charset=utf-8"}
    html_resp.text = "<html><script>bad()</script><body><p>Heated bitumen tank news.</p></body></html>"
    html_resp.raise_for_status.return_value = None

    with patch("tools.requests.get", return_value=html_resp):
        res_html = tools.fetch_url_text("https://example.com/news")
    assert "Heated bitumen tank news." in res_html
    assert "bad()" not in res_html


def test_gather_storage_evidence_deduplicates_and_recovers():
    duplicate_hit = {
        "title": "Bitumen Tank Update",
        "url": "https://example.com/shared",
        "published_date": "2026-12-07",
        "retrieved_at": "2026-12-08T10:00:00+00:00",
        "snippet": "Heated tank expansion.",
    }
    bad_hit = {
        "title": "Blocked Site",
        "url": "https://example.com/blocked",
        "published_date": "unknown",
        "retrieved_at": "2026-12-08T10:00:00+00:00",
        "snippet": "Some snippet.",
    }

    with (
        patch("pipeline.fetch_search_results", side_effect=[[duplicate_hit, bad_hit], [duplicate_hit], [{"error": "timeout"}]]),
        patch("pipeline.fetch_url_text", side_effect=["Body text for shared.", "SCRAPE_ERROR: 403 Forbidden"]),
    ):
        evidence_text, errors = pipeline._gather_storage_evidence()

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
        out = invoke_with_json_repair(failing_chain, fake_prompt, {"x": 1}, StorageResearchBrief)

    assert out.what_summary == expected.what_summary
    assert _coerce_text(repaired_msg).startswith("```json")


def test_gather_storage_evidence_triggers_fallback_when_empty():
    fallback_hit = {
        "title": "Fallback Storage News",
        "url": "https://example.com/fallback",
        "published_date": "2026-10-01",
        "retrieved_at": "2026-12-08T10:00:00+00:00",
        "snippet": "Heated tank terminal news.",
    }
    with (
        patch("pipeline.fetch_search_results", side_effect=[[], [], [], [fallback_hit]]),
        patch("pipeline.fetch_url_text", return_value="Fallback body."),
    ):
        evidence_text, errors = pipeline._gather_storage_evidence()

    assert "https://example.com/fallback" in evidence_text
    assert errors == []


def test_generate_daily_pdf_handles_none_fields(tmp_path: Path):
    artifact = {
        "as_of_date": "2026-12-08",
        "horizon": "1M",
        "custom_focus": None,
        "storage_research": {
            "executive_summary": None,
            "what_summary": "Tank update.",
            "how_summary": "Reduces heating loss.",
            "future_impact_summary": "Supports bulk demand.",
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
            "commodity_price_how": "Buffer effect.",
            "commodity_price_future_impact": "Range-bound.",
            "observed_reference_prices": None,
            "scenario_bear": "Slow execution.",
            "scenario_base": "Balanced.",
            "scenario_bull": "Peak stocking.",
            "confidence": 55,
            "key_catalysts": None,
            "invalidation_triggers": None,
            "contradictions": None,
            "data_gaps": None,
        },
        "errors": None,
    }
    pdf_file = generate_daily_pdf(artifact, str(tmp_path / "2026-12-08.pdf"))
    assert pdf_file.exists()
    assert pdf_file.read_bytes().startswith(b"%PDF-1.4")


def test_generate_daily_pdf_valid_structure(tmp_path: Path):
    brief = _sample_research_brief()
    impact = _sample_commodity_impact()
    # Add extra news items to exercise multi-page pagination and running headers
    extra_items = [
        StorageNewsItem(
            headline=f"Heated Coastal Tankage Expansion Phase {i}",
            device_or_infrastructure_type="Heated port tankage terminal",
            what="Terminal operators added insulated vertical heated tanks with thermal-oil coils.",
            how="Cuts parcel discharge demurrage and preserves VG-30/VG-40 penetration and viscosity.",
            future_impact="Expands regional bulk supply buffer ahead of post-monsoon highway paving demand.",
            demand_signal="positive",
            price_signal="mixed",
            source_url=f"https://example.com/terminal-{i}",
            published_date="2026-12-06",
            retrieved_at="2026-12-08T09:00:00+00:00",
        )
        for i in range(1, 6)
    ]
    brief.news_items.extend(extra_items)

    artifact = {
        "as_of_date": "2026-12-08",
        "horizon": "1M",
        "custom_focus": "portable heated tanks",
        "storage_research": brief.model_dump(),
        "commodity_impact": impact.model_dump(),
        "errors": [],
    }
    pdf_file = generate_daily_pdf(artifact, tmp_path / "2026-12-08.pdf")
    raw = pdf_file.read_bytes()
    assert pdf_file.exists()
    assert raw.startswith(b"%PDF-1.4")
    assert b"/Times-Roman" in raw and b"/Helvetica-Bold" in raw
    assert b"ABSTRACT" in raw and b"Table 1:" in raw and b"Table 2:" in raw
    assert b"Page 1 of " in raw and b"Page 2 of " in raw
    assert b"xref" in raw
    assert raw.rstrip().endswith(b"%%EOF")
    assert b"Rs. 85,440/MT" in raw
    assert b"WHAT" in raw and b"HOW" in raw and b"FUTURE IMPACT" in raw


def test_run_storage_pipeline_dry_run(tmp_path: Path):
    brief = _sample_research_brief()
    impact = _sample_commodity_impact()

    with (
        patch("pipeline._gather_storage_evidence", return_value=("Sample evidence block", [])),
        patch("pipeline.get_storage_research_chain", return_value=MagicMock()),
        patch("pipeline.get_commodity_impact_chain", return_value=MagicMock()),
        patch("pipeline.invoke_with_json_repair", side_effect=[brief, impact]),
    ):
        artifact = pipeline.run_storage_pipeline(
            horizon="3M",
            cooldown_sec=0.0,
            custom_focus="thermal oil tanks",
            runs_dir=tmp_path,
        )

    today = datetime.now().strftime("%Y-%m-%d")
    json_path = Path(artifact["artifact_path"])
    pdf_path = Path(artifact["pdf_path"])

    assert json_path.exists()
    assert pdf_path.exists()
    assert pdf_path.name == f"{today}.pdf"
    assert "outlooks" not in artifact
    assert artifact["commodity_impact"]["commodity_price_bias"] == "mixed"
