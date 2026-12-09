import json
import os
from pathlib import Path

import pandas as pd
import streamlit as st

from pdf_report import generate_daily_pdf
from pipeline import RUNS_DIR, run_storage_pipeline

st.set_page_config(page_title="Bitumen Storage & Commodity Intelligence", layout="wide")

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


st.title("Bitumen Storage Devices & Commodity Intelligence")
st.caption(
    "Focused on bitumen storage devices, heated tankage news, aggregate bitumen demand, "
    "and bitumen commodity pricing (What / How / Future Impact) — not financial advice."
)

with st.sidebar:
    st.header("Run Controls")
    horizon = st.radio("Horizon", ["1M", "3M"], horizontal=True)
    custom_focus = st.text_input(
        "Storage focus keywords (optional)",
        placeholder="e.g. portable heated tanks, port tankage, VG-30",
    )
    cooldown_sec = st.slider("Cooldown between calls (s)", 0.0, 5.0, 2.0, 0.5)

    run_clicked = st.button(
        "Run Storage Research",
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
        f"Research: `{os.getenv('GEMINI_MODEL', 'gemini-4-hydrogen')}`  \n"
        f"Commodity Impact: `{os.getenv('GEMINI_SYNTHESIS_MODEL', 'gemini-4-hydrogen')}`"
    )

if run_clicked:
    with st.status("Searching storage device news, analyzing commodity impact, and generating daily PDF...", expanded=True) as status:
        try:
            artifact = run_storage_pipeline(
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
            st.error(str(e))
            with st.expander("Error details"):
                st.exception(e)

artifact: dict | None = st.session_state.get("active_artifact")
if chosen_file is not None:
    if artifact is None or artifact.get("artifact_path") != str(chosen_file):
        artifact = load_artifact(chosen_file)
        artifact.setdefault("artifact_path", str(chosen_file))
        st.session_state["active_artifact"] = artifact

if not artifact:
    st.info("Click **Run Storage Research** in the sidebar, or run `python pipeline.py` to generate today's report and PDF.")
    st.stop()

if "storage_research" not in artifact or "commodity_impact" not in artifact:
    st.warning(
        "This saved run uses the legacy 4-pillar equity schema. "
        "Click **Run Storage Research** to generate a storage-device & commodity-price report."
    )
    with st.expander("Legacy Raw JSON"):
        st.json(artifact)
    st.stop()

research = artifact.get("storage_research") or {}
impact = artifact.get("commodity_impact") or {}
errors = artifact.get("errors") or []
as_of = artifact.get("as_of_date") or str(artifact.get("started_at", ""))[:10] or "report"

pdf_path_str = artifact.get("pdf_path") or str(RUNS_DIR / f"{as_of}.pdf")
pdf_path = Path(pdf_path_str)
if not pdf_path.exists():
    generate_daily_pdf(artifact, pdf_path)

m1, m2, m3, m4 = st.columns(4)
m1.metric("Bitumen Demand Bias", str(impact.get("demand_bias") or "unclear").upper())
m2.metric("Commodity Price Bias", str(impact.get("commodity_price_bias") or "unclear").upper())
m3.metric("Confidence / Horizon", f"{int(impact.get('confidence') or 0)}% ({artifact.get('horizon', '1M')})")
m4.metric("As Of / Warnings", f"{as_of} / {len(errors)}")

pdf_col1, pdf_col2 = st.columns([3, 1])
with pdf_col1:
    st.success(f"Daily PDF saved: `{pdf_path}`")
with pdf_col2:
    st.download_button(
        "Download Daily PDF",
        data=pdf_path.read_bytes(),
        file_name=pdf_path.name,
        mime="application/pdf",
        width="stretch",
    )

tab_whf, tab_commodity, tab_news, tab_evidence = st.tabs(
    ["What / How / Future Impact", "Commodity Price & Demand", "Storage Device News", "PDF, Evidence & Raw JSON"]
)

with tab_whf:
    st.subheader("Executive Summary")
    st.write(research.get("executive_summary") or "Not reported.")

    c_what, c_how, c_future = st.columns(3, border=True)
    with c_what:
        st.subheader("WHAT")
        st.caption("Latest storage device & tankage developments")
        st.write(research.get("what_summary") or "Not reported.")
    with c_how:
        st.subheader("HOW")
        st.caption("Operational & market transmission")
        st.write(research.get("how_summary") or "Not reported.")
    with c_future:
        st.subheader("FUTURE IMPACT")
        st.caption("Forward outlook on demand & pricing")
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
        st.subheader("Bitumen Demand Impact")
        st.markdown(f"**Demand Bias:** {DEMAND_BIAS_BADGE.get(impact.get('demand_bias', 'unclear'), '')}")
        st.write(impact.get("demand_outlook_summary") or "Not reported.")
        mechanisms = impact.get("demand_mechanisms") or []
        if mechanisms:
            st.markdown("**Key Demand Mechanisms:**")
            for m in mechanisms:
                st.markdown(f"- {m}")

    with p_col:
        st.subheader("Bitumen Commodity Price Impact")
        st.markdown(f"**Price Bias:** {PRICE_BIAS_BADGE.get(impact.get('commodity_price_bias', 'unclear'), '')}")
        st.markdown(f"**What (Observed Baseline):** {impact.get('commodity_price_what') or 'Not reported.'}")
        st.markdown(f"**How (Storage Transmission):** {impact.get('commodity_price_how') or 'Not reported.'}")
        st.markdown(f"**Future Impact:** {impact.get('commodity_price_future_impact') or 'Not reported.'}")
        obs_prices = impact.get("observed_reference_prices") or []
        if obs_prices:
            st.markdown("**Observed Reference Prices:**")
            for p in obs_prices:
                st.markdown(f"- {p}")

    st.subheader("Commodity Demand & Price Scenarios")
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
        st.info("No storage-device news items were extracted in this run.")
    else:
        for idx, item in enumerate(news_items, start=1):
            dev_type = item.get("device_or_infrastructure_type", "Storage Device")
            d_badge = DEMAND_BIAS_BADGE.get(item.get("demand_signal", "unclear"), "")
            p_badge = PRICE_BIAS_BADGE.get(item.get("price_signal", "unclear"), "")
            with st.container(border=True):
                st.markdown(f"### {idx}. {item.get('headline', 'Storage Device Update')}")
                st.markdown(f"**Type:** `{dev_type}` &nbsp;|&nbsp; **Demand:** {d_badge} &nbsp;|&nbsp; **Commodity Price:** {p_badge}")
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
        file_name=Path(artifact.get("artifact_path", "bitumen_storage_run.json")).name,
        mime="application/json",
    )
    with st.expander("Raw JSON"):
        st.json(artifact)
