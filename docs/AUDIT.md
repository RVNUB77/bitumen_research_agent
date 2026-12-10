# Phase 1 Audit — India Bitumen FX & Petroleum Research App

**Date:** 2026-12-10  
**Branch:** `ui-report-rebuild`  
**Before PDF sample:** `docs/before_sample.pdf` (generated from `runs/2026-12-10_120207.json`; archived storage PDF also inspected at `runs/2026-12-08.pdf`)  
**Before UI screenshots:** `docs/screenshots/before/` (`desktop_1440_*.png`, `mobile_390_*.png`)  

---

## 1. Current Stack, Framework, Styling, Run Commands, Routes & Components

### Framework & Runtime
- **Language / Runtime:** Python `3.12.16` in `.research_agent/.venv/` (note: a stale Windows `.venv/` directory is also tracked in the repo root).
- **Web UI Framework:** `streamlit 1.68.0` (`app.py`), served over `uvicorn` + `starlette` on `127.0.0.1:8501`.
- **LLM & Orchestration:** `langchain 1.5.3`, `langchain-core 1.9.2`, `langchain-groq 1.2.1`, `groq 1.7.0`, `pydantic 2.14.4`.
- **Search & Scraping:** `tavily-python 0.8.5`, `requests 2.34.2`, `beautifulsoup4 4.15.0`.
- **PDF Engine:** Hand-written raw PDF 1.4 byte-stream generator in `pdf_report.py` using standard Type1 PostScript fonts (`/Helvetica`, `/Helvetica-Bold`, `/Times-Roman`, `/Times-Bold`, `/Times-Italic`) with `/WinAnsiEncoding`.
- **Chromium Availability (verified in Phase 1):** `/Applications/Google Chrome.app/Contents/MacOS/Google Chrome` is installed on the host, and `playwright 1.65.3` is installed in `.research_agent/.venv` and verified able to drive headless Chrome on `127.0.0.1:8501`.
- **Fonts:** No self-hosted WOFF2 fonts exist yet; the UI uses Streamlit's default system/Source Sans fonts and the PDF uses Type1 WinAnsi fonts.

### Styling Method
- Pure Streamlit default light theme (`st.set_page_config(..., layout="wide")`), with **no** `.streamlit/config.toml`, **no** design tokens, and **no** custom CSS.
- Semantic status badges rely on Streamlit Markdown color badges (`:green-badge[...]`, `:red-badge[...]`, `:orange-badge[...]`, `:gray-badge[...]`).
- PDF styling uses hardcoded RGB tuples (`NAVY`, `DEEP_NAVY`, `GOLD`, `BULL_GREEN`, `BEAR_RED`, etc.) and hardcoded point sizes inside `pdf_report.py`.

### Run Commands
- **Web UI:** `.research_agent/.venv/bin/streamlit run app.py`
- **CLI Pipeline:** `.research_agent/.venv/bin/python pipeline.py`
- **Tests:** `.research_agent/.venv/bin/pytest -v` (9 unit/mocked tests currently passing)

### Routes & UI Components (`app.py`)
Streamlit exposes a **single route** (`/`) structured into:
- **Sidebar (`st.sidebar`):**
  - `st.radio("Horizon", ["1M", "3M"])`
  - `st.text_input("Macro / pricing focus (optional)")`
  - `st.slider("Cooldown between calls (s)", 0.0, 5.0, 2.0, 0.5)`
  - `st.button("Run FX & Petroleum Research", type="primary")`
  - `st.selectbox("Load snapshot")` reading `runs/*.json`
  - Model caption reading `GROQ_MODEL` / `GROQ_SYNTHESIS_MODEL` (currently still shows stale fallback string `llama-3.3-70b-versatile` in `app.py` lines 79-80)
- **Main Area (`stAppViewContainer`):**
  - `st.title(...)` + `st.caption(...)`
  - 4-column KPI strip (`st.metric` × 4: Demand Bias, Price Bias, Confidence/Horizon, As Of/Warnings)
  - PDF saved banner (`st.success`) + `st.download_button("Download W³ PDF")`
  - 4 horizontal tabs (`st.tabs`):
    1. `What / How / Future Impact` — Executive Abstract, 2-column FX & Petroleum Baseline cards, 3-column What/How/Future cards, 2-column Contradictions & Data Gaps
    2. `Indian Bitumen Price & Demand` — 2-column Demand & Price blocks, 3-column Bear/Base/Bull scenarios, 2-column Catalysts & Invalidation Triggers
    3. `FX & Petroleum Drivers` (or `Storage Device News` for legacy runs) — stacked `st.container(border=True)` cards with 3-column What/How/Future text
    4. `PDF, Evidence & Raw JSON` — `st.bar_chart` of `timings_sec`, bullet list of `evidence`, `st.code` warnings, `Download JSON`, raw JSON expander

---

## 2. Query-to-PDF Data Path & Shapes

```
User (app.py sidebar / CLI pipeline.py)
  │  inputs: horizon ("1M" | "3M"), custom_focus (str), cooldown_sec (float)
  ▼
pipeline.run_macro_pipeline()
  ├─► 1. pipeline._gather_macro_evidence(custom_focus)
  │        └─► tools.fetch_search_results(query, max_results=4, time_range)  [Tavily API]
  │        └─► tools.fetch_url_text(url, timeout=8, max_chars=2200)           [requests + BeautifulSoup]
  │        └─► returns (evidence_text: str[:6500], errors: list[str])
  │
  ├─► 2. agents.invoke_with_json_repair(get_macro_research_chain(), macro_research_prompt, ...)
  │        └─► ChatGroq("openai/gpt-oss-120b", reasoning_effort="low", max_tokens=6000)
  │            with_structured_output(FxPetroleumResearchBrief, method="json_schema")
  │            fallback: "openai/gpt-oss-20b" + json_repair_prompt
  │        └─► output shape: FxPetroleumResearchBrief
  │            { topic, executive_summary, usd_inr_snapshot, petroleum_benchmark_snapshot,
  │              what_summary, how_summary, future_impact_summary,
  │              news_items: [MacroPricingNewsItem], evidence: [EvidenceItem], data_gaps: [str] }
  │
  ├─► 3. time.sleep(cooldown_sec) + research_json = json.dumps(macro_brief)[:5500]
  │
  ├─► 4. agents.invoke_with_json_repair(get_commodity_impact_chain(), commodity_impact_prompt, ...)
  │        └─► ChatGroq("qwen/qwen3.8-27b", max_tokens=6000)
  │            with_structured_output(CommodityImpactOutlook, method="json_schema")
  │            fallback: "openai/gpt-oss-20b" + json_repair_prompt
  │        └─► output shape: CommodityImpactOutlook
  │            { horizon, demand_bias, demand_outlook_summary, demand_mechanisms,
  │              commodity_price_bias, commodity_price_what, commodity_price_how,
  │              commodity_price_future_impact, observed_reference_prices,
  │              scenario_bear, scenario_base, scenario_bull, confidence,
  │              key_catalysts, invalidation_triggers, contradictions, data_gaps }
  │
  ├─► 5. pdf_report.generate_daily_pdf(artifact, runs/{YYYY-MM-DD}.pdf)
  │
  └─► 6. JSON persisted to runs/{YYYY-MM-DD_HHMMSS}.json
```

### Root Causes Diagnosed for "Report Not Generating / Showing Error"
1. **Invalid Groq model IDs (`404 model_not_found`):** `llama-3.3-70b-versatile` and `llama-3.1-8b-instant` do not exist on the configured Groq account; available models are `openai/gpt-oss-120b`, `openai/gpt-oss-20b`, and `qwen/qwen3.8-27b`.
2. **Groq 8,000 TPM limit (`413 rate_limit_exceeded`) & reasoning-token truncation:** Feeding 14,000 chars of evidence + `gpt-oss-120b` default reasoning effort exceeded 8,000 TPM or truncated tool-call JSON mid-stream (`tool_use_failed`). Fixed in `agents.py` / `pipeline.py` during Phase 1 diagnostic by switching to `openai/gpt-oss-120b` (`reasoning_effort="low"`) + `qwen/qwen3.8-27b` with `method="json_schema"` and trimming prompt payloads to `6500` / `5500` chars (`pipeline.py` then succeeded end-to-end in 47s, creating `runs/2026-12-10.pdf`).
3. **Sandbox network restriction on earlier Streamlit process (`task-159`):** The earlier Streamlit daemon was launched inside the sandbox (blocking outbound DNS to Tavily/Groq) and still held stale module imports.

---

## 3. How the PDF Is Made Now & Why It Looks Unstructured

`pdf_report.py` constructs raw PDF 1.4 content streams manually via `_ResearchPaperCanvas`, positioning lines using approximate character-width heuristics (`_char_unit_width`) and WinAnsi encoding (`cp1252`).

### Specific Structural & Visual Failures Observed in `docs/before_sample.pdf` and `runs/2026-12-08.pdf`
1. **Broken Unicode & Symbol Corruption (`?` everywhere):** Non-breaking hyphens (`\u2011`) and narrow non-breaking spaces (`\u202f`) emitted by the LLM fail `cp1252` encoding with `errors="replace"`, producing `low?92s`, `state?run`, `Middle?East`, `3?4?December`, `50?bps`, `FOB USD/MT?+?ocean freight?×?USD/INR?+?duties` across Pages 1–4 of `docs/before_sample.pdf`. Standard Type1 WinAnsi fonts also cannot render `₹` (forced to `Rs. `), Devanagari, or Gujarati.
2. **Prose Poured Verbatim With Severe Repetition:** Because the LLM schema asks for prose paragraphs without structural separation or chart blocks, in `runs/2026-12-10_120207.json` `qwen/qwen3.8-27b` literally copied `executive_summary`, `what_summary`, `how_summary`, and `future_impact_summary` word-for-word into `commodity_impact` (`demand_outlook_summary`, `commodity_price_what/how/future_impact`), while leaving `demand_mechanisms`, `key_catalysts`, `invalidation_triggers`, `contradictions`, and `observed_reference_prices` empty (`[]`) and `confidence: 0`. The PDF prints the same 4 paragraphs twice.
3. **Zero Data Visuals / Infographics:** Even when dated numeric figures exist in the evidence (`92.97`, `93.00`, consensus `91.25`, Brent `$93/bbl`, scenario bands `92.50–93.50` / `$90–$95`), the PDF renders zero charts, timelines, or stat callouts—only repetitive stacked callout boxes.
4. **Pagination, Orphan, and Clipping Bugs:**
   - In `docs/before_sample.pdf`: Section `3.2` splits mid-card across Pages 3 and 4; Section 4 starts directly at `4.2` (skipping `4.1` because `contradictions` was empty); `Table 2` wraps dates across two lines (`Thu, 03 Dec\n2026`).
   - In `runs/2026-12-08.pdf`: single-line metadata text overflows off the right page margin (`Published: Wed, 18 Nov 2026 13:3...`); `Table 1` splits across Pages 3–4; `Table 2` breaks badges mid-word (`POSITIV / E`, `BEARIS / H`, `UNCLEA / R`); double-numbered list items appear (`1. 1. ...`).
5. **Visual Identity & Hierarchy:** Dense serif walls inside gray/yellow boxes look like an unedited text dump rather than an executive brief; there is no cover page, no "report on one page" Page 2 summary, no working TOC links, and no shared design token system with the web app.

---

## 4. Usability Problems Ranked by User Impact

### Critical (Blocks task completion or corrupts output)
1. **Cross-platform path bug in archived snapshots (`app.py:132-135`):** Archived JSONs store a Windows `pdf_path` (`D:\Internship\bitumen research agent\research_agent\runs\2026-12-08.pdf`). Loading that snapshot on macOS writes a literal directory named `D:\Internship\...` in the repo root and shows a broken Windows path in the UI (`desktop_1440_tab1_overview.png`).
2. **Synchronous blocking run with no cancel or refresh persistence (`app.py:83-99`):** Clicking Run blocks the Streamlit script thread; refreshing or closing the browser loses the in-flight run, there is no cancel control, and progress only shows a generic spinner with zero stage breakdown or elapsed time.
3. **Silent schema degradation (`confidence: 0`, empty arrays, duplicated prose):** `CommodityImpactOutlook` allowed empty lists and `0` confidence without rejection or repair, producing a PDF with `BEARISH (0% conf.)` and duplicated paragraphs (`docs/before_sample.pdf` pages 1–2).
4. **No user question input or focus entry (`app.py:52`):** There is no central research question box (only an optional sidebar keyword field labeled `Macro / pricing focus`), no `Enter` to submit, and no clickable example questions—first-time users don't know what to type or what the tool does.
5. **Broken characters (`?`) in PDF (`pdf_report.py:47`):** Unicode punctuation (`\u2011`, `\u202f`) renders as `?` throughout the PDF, making it unforwardable to a senior stakeholder.

### High (Severely hurts comprehension, navigation, or mobile usability)
6. **Mobile (`390px`) buries all controls and breaks tabs/charts (`mobile_390_tab1_overview.png`, `mobile_390_tab2.png`, `mobile_390_tab4.png`):** All run controls and history live inside a collapsed sidebar behind `>>`. Tabs overflow horizontally with `<` / `>` arrows (`Indian Bitumen Price & Dema>`). The `Stage Latency` bar chart clips its x-axis labels vertically (`commodity_impact`, `storage_research`).
7. **No History view or search/delete:** Saved runs sit inside a narrow sidebar `selectbox` showing raw timestamps (`2026-12-10_120207`) with no question text, status, source count, search filter, or delete confirmation.
8. **No Report Reader structure:** Citations aren't clickable, there is no sticky table of contents tracking scroll position, no dedicated sources drawer, and the web view looks completely different from the PDF.
9. **Stale model label in UI (`app.py:79-80`):** Sidebar still displays `llama-3.3-70b-versatile` as fallback even though the backend uses `openai/gpt-oss-120b` and `qwen/qwen3.8-27b`.
10. **Raw/unhelpful error handling (`app.py:99`):** Errors dump raw API strings into `st.error` without explaining what failed, what was saved, or offering a clear "Try again" action.

### Medium (Polishes trust, readability, and accessibility)
11. **Technical clutter exposed in primary UI (`app.py:56`, `273`):** `Cooldown between calls (s)` slider and raw JSON / stage latency bar chart sit in primary UX instead of under "More options" or internal diagnostics.
12. **Visual inconsistency & readability:** Streamlit's default red accent, bright green success box, unstyled `st.metric` sizes, and wide prose lines (>95 chars) violate reading-width, contrast, and token hierarchy; PDF and UI share zero tokens.
13. **WCAG 2.2 AA gaps:** Missing custom `:focus-visible` rings, missing live-region progress announcements, missing text alternatives on charts, and touch targets below 44×44px in mobile tabs/controls.
14. **Same-day PDF overwrite (`pipeline.py:150`):** `pdf_path` uses `{as_of_date}.pdf`, overwriting earlier runs from the same day instead of `{short-topic}_{YYYY-MM-DD}.pdf`.

---

## 5. Architecture Decision & File-Level Rebuild Plan

### Key Stack Decision (Requires Confirmation Before Phase 2)
The existing repo uses **Streamlit** (`app.py`) over **Uvicorn + Starlette** (both already installed in `.research_agent/.venv`). However, Sections 3–5 and 9 require:
- `Enter` to submit / `Shift+Enter` for newline on a centered question box
- Exact token system (`#E8F0ED`, `#082C33`, `#FF5C39`), self-hosted WOFF2 fonts (`Bricolage Grotesque`, `IBM Plex Sans`), and zero Streamlit red chrome
- 3-column desktop Report Reader (scroll-tracking TOC left, infographic report center, clickable sources right) + `<1024px` bottom/side sheets
- Real background run tracking (refresh-safe, cancelable, live stage updates)
- Shared HTML + inline SVG components between the Report Reader and Headless Chromium PDF

**Recommended Presentation Layer:** Build a lightweight **Starlette + Jinja2 + Vanilla HTML/CSS/JS** web app (`server.py` + `templates/` + `static/`, runnable via `uvicorn server:app` or `python app.py`) using the `starlette`, `uvicorn`, and `Jinja2` packages **already installed** in `.research_agent/.venv`, while keeping `pipeline.py`, `agents.py`, `schemas.py`, `tools.py`, and `runs/*.json` 100% intact! *(Alternatively, we can force-fit inside Streamlit via custom HTML/iframe components if you strictly want `streamlit run app.py`, though Streamlit fights scroll-tracking, Enter-submit, and mobile sheets.)*

### File-Level Plan (Phases 2–7)

| Phase | Files to Add / Update | Purpose |
|---|---|---|
| **Phase 2: Tokens & Base Components** | `design/tokens.json`, `static/tokens.css`, `static/base.css`, `static/fonts/*.woff2`, `static/icons.svg` | Single source of truth for `#E8F0ED`, `#082C33`, `#FF5C39` + 5 mixed tones; self-hosted Bricolage Grotesque & IBM Plex Sans WOFF2; button, input, textarea, select, tabs, dialog, toast, tooltip, table, progress steps, stat, empty/error/skeleton states. |
| **Phase 3: App Screens** | `server.py` (or updated `app.py`), `run_manager.py`, `templates/base.html`, `templates/index.html`, `templates/run.html`, `templates/report.html`, `templates/history.html`, `static/app.js` | New Research (focused textarea, Enter/Shift+Enter, 3 real bitumen/FX/crude example questions, More options, recent runs), Live Progress (real stages + elapsed time + cancel + refresh persistence + partial error recovery), 3-column Report Reader + `<1024px` sheets, searchable History rows with delete confirmation. |
| **Phase 4: Report Data Contract** | `schemas.py`, `agents.py`, `report_builder.py`, `pipeline.py` | Add `ReportDocument`, typed `ReportBlock` (`text`, `stat`, `bar`, `line`, `share`, `comparison`, `timeline`, `process`, `matrix`, `table`, `quote`, `callout`), `ReportSource`; server-side validation, 1 repair retry, source-ID verification, markdown stripping (`**`, `##`), deterministic Python math for totals/%/changes, `"Not found"` for missing metrics. Keep existing `FxPetroleumResearchBrief` / `CommodityImpactOutlook` intact for backward compatibility. |
| **Phase 5: Infographic Report & PDF** | `report_renderer.py`, `svg_charts.py`, `templates/report_document.html`, `pdf_chromium.py`, remove old `pdf_report.py` after parity verified | Shared HTML + inline SVG renderer (cover, Page 2 "Report on One Page", conditional TOC >6 pages, varied section layouts, recommendations, gaps, numbered sources); A4 portrait `@page` (`18mm` sides, `20mm` top/bottom), Chromium Playwright PDF (`prefer_css_page_size=True`, `print_background=True`, `tagged=True`, `outline=True`), `{short-topic}_{YYYY-MM-DD}.pdf` naming. |
| **Phase 6: Responsive, A11y & Prod** | `.env.example`, `static/favicon.svg`, `readme.md`, sanitizer in `report_renderer.py` | HTML sanitization of scraped/LLM text, env-var config (no hardcoded localhost), `44×44px` targets, `100dvh`/`100vh`, `prefers-reduced-motion`, ARIA live progress, chart `alt`/descriptions, tests at `360/768/1024/1440px`, production deploy steps in `readme.md`. |
| **Phase 7: Verify & Report** | `tests/test_pipeline.py`, `tests/test_report_contract.py`, `docs/screenshots/after/` | Generate & visually inspect all 4 real PDFs (normal, data-heavy, sparse numbers, long headings/many sources), verify every checklist item in Section 10, test all desktop & mobile user flows, report before/after screenshots & weaknesses. |
