import json
import os
from pathlib import Path

import pandas as pd
import streamlit as st

from pdf_report import generate_daily_pdf
from pipeline import RUNS_DIR, run_macro_pipeline
from tools import load_project_env, redact_secrets

load_project_env()

st.set_page_config(page_title="W³ Indian Bitumen FX & Petroleum Intelligence", layout="wide")

PRICE_BIAS_BADGE = {
    "bullish": ":green-badge[BULLISH]",
    "bearish": ":red-badge[BEARISH]",
    "mixed": ":orange-badge[MIXED]",
    "unclear": ":gray-badge[UNCLEAR]",
}

DEMAND_BIAS_BADGE = {
    "increasing": ":green-badge[INCREASING]",
    "positive": ":green-badge[POSITIVE]",
    "decreasing": ":red-badge[DECREASING]",
    "negative": ":red-badge[NEGATIVE]",
    "mixed": ":orange-badge[MIXED]",
    "unclear": ":gray-badge[UNCLEAR]",
}


def list_run_files() -> list[Path]:
    if not RUNS_DIR.exists():
        return []
    return sorted(RUNS_DIR.glob("*.json"), reverse=True)


def load_artifact(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


st.title("W³ | US Dollar, Petroleum Pricing & Indian Bitumen Intelligence")
st.caption(
    "Tracks how USD/INR exchange-rate moves, Brent/crude & HSFO benchmarks, and Indian PSU revisions "
    "transmit into Indian bitumen demand, import parity, and VG-10/VG-30/VG-40 pricing — not financial advice."
)

with st.sidebar:
    st.header("Run Controls")
    horizon = st.radio("Horizon", ["1M", "3M"], horizontal=True)
    custom_focus = st.text_input(
        "Macro / pricing focus (optional)",
        placeholder="e.g. USD/INR, Brent crude, IOCL VG-30, import parity",
    )
    cooldown_sec = st.slider("Cooldown between calls (s)", 0.0, 5.0, 2.0, 0.5)

    run_clicked = st.button(
        "Run FX & Petroleum Research",
        type="primary",
        width="stretch",
    )

    st.divider()
    st.subheader("Saved Runs")
    run_files = list_run_files()
    chosen_file: Path | None = None
    if run_files:
        chosen_file = st.selectbox(
            "Load snapshot",
            options=run_files,
            format_func=lambda p: p.stem,
        )
    else:
        st.info("No saved runs yet.")

    st.divider()
    st.caption(
        f"Research: `{os.getenv('GROQ_MODEL', 'llama-3.3-70b-versatile')}`  \n"
        f"Commodity Impact: `{os.getenv('GROQ_SYNTHESIS_MODEL', 'llama-3.3-70b-versatile')}`"
    )

if run_clicked:
    with st.status("Searching USD/INR & petroleum pricing news, analyzing Indian bitumen impact, and generating W³ PDF...", expanded=True) as status:
        try:
            artifact = run_macro_pipeline(
                horizon=horizon,
                cooldown_sec=cooldown_sec,
                custom_focus=custom_focus,
            )
            st.session_state["active_artifact"] = artifact
            status.update(
                label=f"Saved JSON & PDF ({Path(artifact['pdf_path']).name})",
                state="complete",
            )
            st.rerun()
        except Exception as e:
            status.update(label="Pipeline failed", state="error")
            st.error(redact_secrets(str(e)))

artifact: dict | None = st.session_state.get("active_artifact")
if chosen_file is not None:
    if artifact is None or artifact.get("artifact_path") != str(chosen_file):
        artifact = load_artifact(chosen_file)
        artifact.setdefault("artifact_path", str(chosen_file))
        st.session_state["active_artifact"] = artifact

if not artifact:
    st.info("Click **Run FX & Petroleum Research** in the sidebar, or run `python pipeline.py` to generate today's W³ report and PDF.")
    st.stop()

is_macro_mode = "macro_research" in artifact
is_storage_legacy = "storage_research" in artifact and not is_macro_mode

if (not is_macro_mode and not is_storage_legacy) or "commodity_impact" not in artifact:
    st.warning(
        "This saved run uses an older legacy schema. "
        "Click **Run FX & Petroleum Research** to generate a USD/INR & petroleum pricing report."
    )
    with st.expander("Legacy Raw JSON"):
        st.json(artifact)
    st.stop()

if is_storage_legacy:
    st.info("Viewing an archived Storage Devices snapshot. Click **Run FX & Petroleum Research** to run the USD/INR & Petroleum Pricing pipeline.")

research = (artifact.get("macro_research") if is_macro_mode else artifact.get("storage_research")) or {}
impact = artifact.get("commodity_impact") or {}
errors = artifact.get("errors") or []
as_of = artifact.get("as_of_date") or str(artifact.get("started_at", ""))[:10] or "report"

pdf_path_str = artifact.get("pdf_path") or str(RUNS_DIR / f"{as_of}.pdf")
pdf_path = Path(pdf_path_str)
if not pdf_path.exists():
    generate_daily_pdf(artifact, pdf_path)

m1, m2, m3, m4 = st.columns(4)
m1.metric("India Bitumen Demand Bias", str(impact.get("demand_bias") or "unclear").upper())
m2.metric("Bitumen Price Bias", str(impact.get("commodity_price_bias") or "unclear").upper())
m3.metric("Confidence / Horizon", f"{int(impact.get('confidence') or 0)}% ({artifact.get('horizon', '1M')})")
m4.metric("As Of / Warnings", f"{as_of} / {len(errors)}")

pdf_col1, pdf_col2 = st.columns([3, 1])
with pdf_col1:
    st.success(f"W³ Daily PDF saved: `{pdf_path}`")
with pdf_col2:
    st.download_button(
        "Download W³ PDF",
        data=pdf_path.read_bytes(),
        file_name=pdf_path.name,
        mime="application/pdf",
        width="stretch",
    )

news_tab_label = "FX & Petroleum Drivers" if is_macro_mode else "Storage Device News"
tab_whf, tab_commodity, tab_news, tab_evidence = st.tabs(
    ["What / How / Future Impact", "Indian Bitumen Price & Demand", news_tab_label, "PDF, Evidence & Raw JSON"]
)

with tab_whf:
    st.subheader("Executive Abstract")
    st.write(research.get("executive_summary") or "Not reported.")

    if is_macro_mode:
        fx_col, pet_col = st.columns(2, border=True)
        with fx_col:
            st.subheader("USD / INR Exchange Rate Baseline")
            st.write(research.get("usd_inr_snapshot") or "Not reported in retrieved evidence.")
        with pet_col:
            st.subheader("Petroleum & Crude Benchmarks")
            st.write(research.get("petroleum_benchmark_snapshot") or "Not reported in retrieved evidence.")

    c_what, c_how, c_future = st.columns(3, border=True)
    with c_what:
        st.subheader("WHAT")
        st.caption("Observed FX, crude & PSU pricing moves" if is_macro_mode else "Latest storage device & tankage developments")
        st.write(research.get("what_summary") or "Not reported.")
    with c_how:
        st.subheader("HOW")
        st.caption("Import parity & refinery transmission" if is_macro_mode else "Operational & market transmission")
        st.write(research.get("how_summary") or "Not reported.")
    with c_future:
        st.subheader("FUTURE IMPACT")
        st.caption("Forward Indian bitumen demand & pricing" if is_macro_mode else "Forward outlook on demand & pricing")
        st.write(research.get("future_impact_summary") or "Not reported.")

    left, right = st.columns(2, border=True)
    with left:
        st.subheader("Contradictions")
        contradictions = impact.get("contradictions") or []
        if contradictions:
            for item in contradictions:
                st.markdown(f"- {item}")
        else:
            st.caption("None flagged.")

    with right:
        st.subheader("Data Gaps")
        gaps = list(dict.fromkeys(list(research.get("data_gaps") or []) + list(impact.get("data_gaps") or [])))
        if gaps:
            for g in gaps:
                st.markdown(f"- {g}")
        else:
            st.caption("None flagged.")

with tab_commodity:
    d_col, p_col = st.columns(2, border=True)
    with d_col:
        st.subheader("Indian Bitumen Demand Impact")
        st.markdown(f"**Demand Bias:** {DEMAND_BIAS_BADGE.get(impact.get('demand_bias', 'unclear'), '')}")
        st.write(impact.get("demand_outlook_summary") or "Not reported.")
        mechanisms = impact.get("demand_mechanisms") or []
        if mechanisms:
            st.markdown("**Key Demand Mechanisms:**")
            for m in mechanisms:
                st.markdown(f"- {m}")

    with p_col:
        st.subheader("Indian Bitumen Commodity Price Impact")
        st.markdown(f"**Price Bias:** {PRICE_BIAS_BADGE.get(impact.get('commodity_price_bias', 'unclear'), '')}")
        st.markdown(f"**What (Observed Baseline):** {impact.get('commodity_price_what') or 'Not reported.'}")
        st.markdown(f"**How (FX & Crude Transmission):** {impact.get('commodity_price_how') or 'Not reported.'}")
        st.markdown(f"**Future Impact:** {impact.get('commodity_price_future_impact') or 'Not reported.'}")
        obs_prices = impact.get("observed_reference_prices") or []
        if obs_prices:
            st.markdown("**Observed Reference Benchmarks:**")
            for p in obs_prices:
                st.markdown(f"- {p}")

    st.subheader("Indian Bitumen Demand & Price Scenarios")
    s1, s2, s3 = st.columns(3, border=True)
    with s1:
        st.markdown("**:red[Bear Scenario]**")
        st.write(impact.get("scenario_bear") or "Not reported.")
    with s2:
        st.markdown("**:blue[Base Scenario]**")
        st.write(impact.get("scenario_base") or "Not reported.")
    with s3:
        st.markdown("**:green[Bull Scenario]**")
        st.write(impact.get("scenario_bull") or "Not reported.")

    cat_col, inv_col = st.columns(2, border=True)
    with cat_col:
        st.subheader("Key Catalysts")
        for c in impact.get("key_catalysts") or []:
            st.markdown(f"- {c}")
    with inv_col:
        st.subheader("Invalidation Triggers")
        for t in impact.get("invalidation_triggers") or []:
            st.markdown(f"- {t}")

    st.caption("Commodity scenario analysis reflects structured research synthesis, not financial or trading advice.")

with tab_news:
    news_items = research.get("news_items") or []
    if not news_items:
        st.info("No driver briefs were extracted in this run.")
    else:
        for idx, item in enumerate(news_items, start=1):
            cat_label = item.get("driver_category") or item.get("device_or_infrastructure_type") or "Driver"
            d_badge = DEMAND_BIAS_BADGE.get(item.get("demand_signal", "unclear"), "")
            p_badge = PRICE_BIAS_BADGE.get(item.get("price_signal", "unclear"), "")
            with st.container(border=True):
                st.markdown(f"### {idx}. {item.get('headline', 'Market Driver Update')}")
                st.markdown(f"**Driver:** `{cat_label}` &nbsp;|&nbsp; **Demand:** {d_badge} &nbsp;|&nbsp; **Bitumen Price:** {p_badge}")
                w_col, h_col, f_col = st.columns(3)
                with w_col:
                    st.markdown("**What**")
                    st.write(item.get("what", ""))
                with h_col:
                    st.markdown("**How**")
                    st.write(item.get("how", ""))
                with f_col:
                    st.markdown("**Future Impact**")
                    st.write(item.get("future_impact", ""))
                url = item.get("source_url", "")
                pub = item.get("published_date", "unknown")
                if url:
                    st.caption(f"Published: {pub} — [source]({url})")
                else:
                    st.caption(f"Published: {pub}")

with tab_evidence:
    st.subheader("Stage Latency (seconds)")
    timings = artifact.get("timings_sec") or {}
    if timings:
        timing_df = pd.DataFrame(
            [{"Stage": k, "Seconds": v} for k, v in timings.items()]
        ).set_index("Stage")
        st.bar_chart(timing_df)
    else:
        st.caption("No timing data recorded.")

    ev_list = research.get("evidence") or []
    if ev_list:
        st.subheader(f"Verified Evidence ({len(ev_list)})")
        for ev in ev_list:
            url = ev.get("source_url", "")
            pub = ev.get("published_date", "unknown")
            claim = ev.get("claim", "")
            if url:
                st.markdown(f"- {claim} ({pub}) — [source]({url})")
            else:
                st.markdown(f"- {claim} ({pub})")

    if errors:
        st.subheader("Scrape & Data Warnings")
        for err in errors:
            st.code(err, language="text")

    raw_json = json.dumps(artifact, indent=2, ensure_ascii=False)
    st.download_button(
        "Download JSON",
        data=raw_json,
        file_name=Path(artifact.get("artifact_path", "bitumen_macro_run.json")).name,
        mime="application/json",
    )
    with st.expander("Raw JSON"):
        st.json(artifact)
