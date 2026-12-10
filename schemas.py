from typing import Literal
from pydantic import BaseModel, Field


class EvidenceItem(BaseModel):
    claim: str = Field(
        description="Specific, verifiable factual claim extracted from the source, preserving exact figures, dates, and units."
    )
    source_url: str = Field(description="Exact source URL from the supplied evidence.")
    published_date: str = Field(
        default="unknown",
        description="Publication date from the source, or 'unknown' if absent.",
    )
    retrieved_at: str = Field(description="UTC retrieval timestamp from the supplied evidence.")


class MacroPricingNewsItem(BaseModel):
    headline: str = Field(
        description="Concise, publication-grade analytical headline describing the USD/INR, petroleum, or Indian bitumen pricing development."
    )
    driver_category: str = Field(
        description=(
            "Primary macro/pricing driver category (e.g., 'USD/INR Exchange Rate', 'Crude Oil & Brent Benchmark', "
            "'HSFO / Feedstock Crack', 'PSU Fortnightly Bitumen Revision', 'Import Parity & Landed Cost', "
            "'Downstream Highway & Paving Demand')."
        )
    )
    what: str = Field(
        description="WHAT: Rigorous factual account (2-4 sentences) of the FX move, crude/HSFO price shift, PSU revision, or policy/import event observed in the source, citing exact numbers, currencies, and dates where available."
    )
    how: str = Field(
        description="HOW: Macroeconomic and refining transmission mechanism (2-4 sentences) explaining how the FX or petroleum movement affects Indian bitumen import-parity cost (INR/MT), PSU refinery gate pricing (1st/16th revisions), bulk-vs-drum economics, or EPC contractor procurement."
    )
    future_impact: str = Field(
        description="FUTURE IMPACT: Forward-looking analysis (2-4 sentences) of the 1M-3M implications for Indian bitumen demand, domestic refinery vs import share, and VG-10/VG-30/VG-40 commodity pricing dynamics, noting key enabling conditions or risks."
    )
    demand_signal: Literal["positive", "negative", "mixed", "unclear"]
    price_signal: Literal["bullish", "bearish", "mixed", "unclear"]
    source_url: str
    published_date: str = "unknown"
    retrieved_at: str


class FxPetroleumResearchBrief(BaseModel):
    topic: str = "usd_inr_petroleum_indian_bitumen"
    executive_summary: str = Field(
        description="Formal research abstract (1-2 cohesive paragraphs, ~130-190 words) summarizing current USD/INR exchange rate dynamics, crude oil and petroleum feedstock pricing, and their transmission into Indian bitumen demand, import parity, and PSU/spot prices."
    )
    usd_inr_snapshot: str = Field(
        description="Concise empirical summary (2-3 sentences) of observed USD/INR exchange rate levels, recent rupee trend, and RBI/FX drivers strictly present in the retrieved evidence; explicitly state if exact spot quotes are absent."
    )
    petroleum_benchmark_snapshot: str = Field(
        description="Concise empirical summary (2-3 sentences) of observed Brent/WTI crude, Indian crude basket, HSFO/fuel oil, or FOB bitumen benchmarks strictly present in the retrieved evidence; explicitly state if missing."
    )
    what_summary: str = Field(
        description="Comprehensive synthesis (1-2 detailed paragraphs) of WHAT is occurring across USD/INR currency movements, global/Indian petroleum pricing, and domestic PSU or imported bitumen revisions based strictly on dated evidence."
    )
    how_summary: str = Field(
        description="Deep analytical explanation (1-2 detailed paragraphs) of HOW dollar strength/weakness and crude/HSFO pricing transmit into India's bitumen market—covering IOC/BPCL/HPCL fortnightly pricing formulas, import-parity landed costs in INR/MT, working-capital financing, and road EPC contractor offtake."
    )
    future_impact_summary: str = Field(
        description="Forward-looking assessment (1-2 detailed paragraphs) of the FUTURE IMPACT of FX and petroleum trajectories on Indian bitumen consumption elasticity, domestic vs import competitiveness, and commodity price volatility over the target horizon."
    )
    news_items: list[MacroPricingNewsItem] = Field(
        default_factory=list,
        description="Structured analytical briefs for each distinct FX, petroleum, or Indian bitumen pricing development found in the evidence.",
    )
    evidence: list[EvidenceItem] = Field(default_factory=list)
    data_gaps: list[str] = Field(
        default_factory=list,
        description="Explicit inventory of missing FX/crude/bitumen price quotes, undated circulars excluded from directional inference, or unverified revision figures.",
    )


class CommodityImpactOutlook(BaseModel):
    horizon: Literal["1M", "3M"]
    demand_bias: Literal["increasing", "decreasing", "mixed", "unclear"]
    demand_outlook_summary: str = Field(
        description="Institutional-grade analysis (1-2 paragraphs) of how USD/INR volatility and petroleum/crude price moves affect aggregate Indian bitumen paving demand, pre-monsoon/post-monsoon stocking, and EPC execution pace."
    )
    demand_mechanisms: list[str] = Field(
        default_factory=list,
        description="3-5 concrete, distinct demand transmission channels linking USD/INR and petroleum pricing to Indian bitumen consumption.",
    )
    commodity_price_bias: Literal["bullish", "bearish", "mixed", "unclear"]
    commodity_price_what: str = Field(
        description="WHAT (Observed FX, Crude & Bitumen Price Baseline): Detailed account of observed USD/INR rate, Brent/HSFO benchmarks, and Indian bitumen prices (VG-10, VG-30, VG-40; bulk vs packed drum; PSU revisions) strictly present in the evidence; explicitly note missing benchmarks without fabricating figures."
    )
    commodity_price_how: str = Field(
        description="HOW (Dollar & Petroleum-to-Bitumen Price Transmission): Analytical explanation of how USD/INR exchange-rate pass-through, crude/HSFO crack spreads, ocean freight in USD, and PSU 1st/16th fortnightly revision lags transmit into Indian refinery-gate and landed bitumen commodity prices."
    )
    commodity_price_future_impact: str = Field(
        description="FUTURE IMPACT (Indian Bitumen Price & Spread Trajectory): Forward-looking assessment over the chosen horizon covering outright INR/MT price direction, import-parity vs domestic PSU basis, bulk-vs-drum spreads, and FX sensitivity."
    )
    observed_reference_prices: list[str] = Field(
        default_factory=list,
        description="Only FX rates, crude/HSFO benchmarks, or bitumen prices explicitly observed in retrieved evidence with metric, unit, source, and date. Leave empty if none verified.",
    )
    scenario_bear: str = Field(
        description="Detailed Bear Case (2-3 sentences) specifying crude/HSFO selloff or rupee appreciation triggers, PSU downward revisions, destocking dynamics, and Indian bitumen INR/MT direction."
    )
    scenario_base: str = Field(
        description="Detailed Base Case (2-3 sentences) specifying baseline USD/INR range, range-bound crude/HSFO, steady MoRTH/NHAI paving demand, and Indian bitumen price behavior."
    )
    scenario_bull: str = Field(
        description="Detailed Bull Case (2-3 sentences) specifying crude/HSFO spike or INR depreciation triggers, higher landed import-parity costs, upward PSU fortnightly revisions, and Indian bitumen price pressure."
    )
    confidence: int = Field(ge=0, le=100)
    key_catalysts: list[str] = Field(
        default_factory=list,
        description="3-5 specific, monitorable FX, OPEC+/crude, PSU fortnightly revision, or highway-demand catalysts over the horizon.",
    )
    invalidation_triggers: list[str] = Field(
        default_factory=list,
        description="3-5 concrete observable conditions that would invalidate the Base Case outlook.",
    )
    contradictions: list[str] = Field(
        default_factory=list,
        description="Divergences or conflicting signals between USD/INR moves, global petroleum benchmarks, domestic PSU pricing, and physical Indian paving demand.",
    )
    data_gaps: list[str] = Field(default_factory=list)
