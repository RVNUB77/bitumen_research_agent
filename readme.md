# India Bitumen Research Agent

Automated market intelligence pipeline for tracking the Indian bitumen sector across four research pillars, NSE/BSE equity snapshots, and PSU pricing revisions, with a Streamlit dashboard for browsing and triggering runs.

## Features

- **Four Research Pillars**: Tracks `bitumen_petroleum` (weekly window for fortnightly PSU bitumen price revisions), `logistics_freight`, `geopolitics_policy`, and `storage_supply_demand` (monthly window) using runtime-dated Tavily search queries and URL scraping.
- **Market Watchlist**: Pulls NSE/BSE snapshots via `yfinance` across pure-play bitumen firms (such as Agarwal Industrial Corp `AGARIND.NS` and Omnipotent Industries), PSU refiners (IOC, BPCL, HPCL), and road EPC contractors (PNC Infratech, KNR Constructions, H.G. Infra Engineering).
- **LLM Synthesis**: Built with LangChain (`ChatGoogleGenerativeAI`) using `gemini-4-hydrogen` with a `gemini-3.5-flash-lite` fallback.
- **Snapshot Artifacts**: Saves timestamped JSON outputs to `runs/YYYY-MM-DD_HHMMSS.json` alongside a human-readable `runs/bitumen_log.txt` summary.
- **Streamlit UI**: Browse historical research snapshots and trigger `run_bitumen_pipeline` on demand via `app.py`.

## Tech Stack

- **Language**: Python
- **Orchestration & LLMs**: LangChain, Google Gemini (`ChatGoogleGenerativeAI`)
- **Search & Market Data**: Tavily Search API, `yfinance`
- **UI**: Streamlit

## Setup

1. **Clone the repository**
   ```bash
   git clone https://github.com/RVNUB77/bitumen_research_agent.git
   cd bitumen_research_agent
   ```

2. **Create and activate a virtual environment**
   ```powershell
   python -m venv .venv
   .venv\Scripts\Activate.ps1
   ```

3. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

4. **Configure environment variables**
   Create a `.env` file in the project root with your API keys (e.g., Google Gemini and Tavily API keys). Do not commit `.env` to version control.

## Usage

Launch the Streamlit dashboard:

```bash
streamlit run app.py
```

From the UI, you can inspect saved runs in `runs/` or trigger a fresh `run_bitumen_pipeline` execution.
