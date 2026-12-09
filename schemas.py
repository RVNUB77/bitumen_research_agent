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


class StorageNewsItem(BaseModel):
    headline: str = Field(
        description="Concise, publication-grade analytical headline describing the storage device or tankage development."
    )
    device_or_infrastructure_type: str = Field(
        description="Specific technology or asset class (e.g., 'Skid-Mounted Thermal-Oil Tank', 'Heated Port Tankage Terminal', 'Bitumen Drum Decanter / Melter', 'PMB Agitated Storage Silo')."
    )
    what: str = Field(
        description="WHAT: Rigorous factual account (2-4 sentences) of the equipment, capacity, project, policy, or operational event observed in the source, citing exact capacities, temperatures, or dates where available."
    )
    how: str = Field(
        description="HOW: Technical and commercial transmission mechanism (2-4 sentences) explaining how this device or tankage affects thermal efficiency, viscosity/grade integrity, bulk-vs-drum logistics, demurrage, or working-capital turnover."
    )
    future_impact: str = Field(
        description="FUTURE IMPACT: Forward-looking analysis (2-4 sentences) of the 1M-3M implications for regional bitumen demand, supply buffering, and commodity pricing dynamics, noting key enabling conditions or bottlenecks."
    )
    demand_signal: Literal["positive", "negative", "mixed", "unclear"]
    price_signal: Literal["bullish", "bearish", "mixed", "unclear"]
    source_url: str
    published_date: str = "unknown"
    retrieved_at: str


class StorageResearchBrief(BaseModel):
    topic: str = "bitumen_storage_devices"
    executive_summary: str = Field(
        description="Formal research abstract (1-2 cohesive paragraphs, ~120-180 words) summarizing the current state of bitumen storage-device technology and tankage infrastructure, core operational mechanisms, and overarching implications for bitumen demand and commodity pricing."
    )
    what_summary: str = Field(
        description="Comprehensive synthesis (1-2 detailed paragraphs) of WHAT is occurring across bitumen storage equipment, heated tankage terminals, and mobile/decanter systems based strictly on dated evidence."
    )
    how_summary: str = Field(
        description="Deep analytical explanation (1-2 detailed paragraphs) of HOW storage infrastructure and heating devices transmit into refinery dispatch flexibility, import parcel absorption, bulk-vs-drum conversion, thermal losses, and seasonal inventory buffering."
    )
    future_impact_summary: str = Field(
        description="Forward-looking assessment (1-2 detailed paragraphs) of the FUTURE IMPACT of these storage developments on paving demand elasticity, supply tightness/buffers, and commodity price volatility over the target horizon."
    )
    news_items: list[StorageNewsItem] = Field(
        default_factory=list,
        description="Structured case briefs for each distinct storage-device or heated-tankage development found in the evidence.",
    )
    evidence: list[EvidenceItem] = Field(default_factory=list)
    data_gaps: list[str] = Field(
        default_factory=list,
        description="Explicit inventory of missing metrics, undated circulars excluded from directional inference, or unverified capacity/price figures.",
    )


class CommodityImpactOutlook(BaseModel):
    horizon: Literal["1M", "3M"]
    demand_bias: Literal["increasing", "decreasing", "mixed", "unclear"]
    demand_outlook_summary: str = Field(
        description="Institutional-grade analysis (1-2 paragraphs) of how storage device availability, heated port tankage, and mobile site storage affect aggregate bitumen paving demand and bulk procurement patterns."
    )
    demand_mechanisms: list[str] = Field(
        default_factory=list,
        description="3-5 concrete, numbered/distinct demand transmission channels linking storage hardware to bitumen consumption.",
    )
    commodity_price_bias: Literal["bullish", "bearish", "mixed", "unclear"]
    commodity_price_what: str = Field(
        description="WHAT (Observed Price & Cost Baseline): Detailed account of observed bitumen commodity benchmarks (VG-10, VG-30, VG-40, bulk vs packed drum) and storage-related cost markers strictly present in the evidence; explicitly note missing benchmarks without fabricating figures."
    )
    commodity_price_how: str = Field(
        description="HOW (Storage-to-Price Transmission): Analytical explanation of how heated tankage utilization, thermal energy costs, demurrage avoidance, and bulk-vs-drum arbitrage transmit into refinery gate and landed bitumen commodity prices."
    )
    commodity_price_future_impact: str = Field(
        description="FUTURE IMPACT (Commodity Price & Spread Trajectory): Forward-looking assessment over the chosen horizon covering outright price direction, bulk-vs-drum spread compression/widening, and regional import-parity dynamics."
    )
    observed_reference_prices: list[str] = Field(
        default_factory=list,
        description="Only commodity prices explicitly observed in retrieved evidence with grade, unit, source, and date. Leave empty if none verified.",
    )
    scenario_bear: str = Field(
        description="Detailed Bear Case (2-3 sentences) specifying macro/storage triggers, inventory overhang or demand stall dynamics, and commodity price direction."
    )
    scenario_base: str = Field(
        description="Detailed Base Case (2-3 sentences) specifying expected tankage absorption, steady paving offtake, and baseline bitumen commodity price behavior."
    )
    scenario_bull: str = Field(
        description="Detailed Bull Case (2-3 sentences) specifying stocking bottlenecks, heated-capacity constraints or demand surges, and upward commodity price pressure."
    )
    confidence: int = Field(ge=0, le=100)
    key_catalysts: list[str] = Field(
        default_factory=list,
        description="3-5 specific, monitorable storage, policy, or seasonal catalysts over the horizon.",
    )
    invalidation_triggers: list[str] = Field(
        default_factory=list,
        description="3-5 concrete observable conditions that would invalidate the Base Case outlook.",
    )
    contradictions: list[str] = Field(
        default_factory=list,
        description="Divergences or conflicting signals between equipment/tankage news, demand indicators, and observed commodity pricing.",
    )
    data_gaps: list[str] = Field(default_factory=list)
