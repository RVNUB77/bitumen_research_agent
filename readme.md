# W³ India Bitumen FX & Petroleum Research Agent

Automated market intelligence pipeline that researches how US Dollar (`USD/INR`) exchange-rate movements and global/domestic petroleum pricing (Brent/WTI crude, HSFO/fuel oil, Indian crude basket, and PSU fortnightly revisions) affect the Indian bitumen market, with a Streamlit dashboard and institutional `W³` PDF monograph generator.

## Features

- **USD/INR & Petroleum Macro Research (`pipeline.py`, `agents.py`)**: Collects dated news and price benchmarks via Tavily search and URL scraping across `usd_inr_fx`, `petroleum_crude_hsfo`, and `indian_bitumen_pricing`.
- **Structured What / How / Future Impact Synthesis (`schemas.py`)**: Synthesizes `FxPetroleumResearchBrief` and `CommodityImpactOutlook` covering currency pass-through, import-parity economics (`INR/MT`), IOCL/BPCL/HPCL 1st & 16th fortnightly revisions, bulk-vs-drum spreads, and Bear/Base/Bull scenarios.
- **Institutional W³ PDF Monograph (`pdf_report.py`)**: Generates a publication-grade multi-page PDF (`runs/YYYY-MM-DD.pdf`) featuring the `W³` vector monogram crest, KPI summary strip, side-by-side FX & petroleum baseline cards, scenario matrix, driver briefs, and verified citations.
- **LLM Synthesis**: Built with LangChain (`ChatGroq`) using `llama-3.3-70b-versatile` with a `llama-3.1-8b-instant` fallback and JSON-repair recovery.
- **Streamlit UI (`app.py`)**: Browse historical snapshots in `runs/` or trigger `run_macro_pipeline` on demand.

## Tech Stack

- **Language**: Python
- **Orchestration & LLMs**: LangChain, Groq (`ChatGroq`)
- **Search & Scraping**: Tavily Search API, `requests`, `beautifulsoup4`
- **UI**: Streamlit
- **PDF Engine**: Custom multi-page PDF 1.4 generator (`pdf_report.py`)

## Setup

1. **Create and activate a virtual environment**
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```

2. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

3. **Configure environment variables**
   Create a `.env` file in the project root with `GROQ_API_KEY` and `TAVILY_API_KEY`. Do not commit `.env` to version control.

## Usage

Launch the Streamlit dashboard:

```bash
streamlit run app.py
```

Or run the pipeline directly from the CLI:

```bash
python pipeline.py
```

Run the test suite:

```bash
pytest -q
```
