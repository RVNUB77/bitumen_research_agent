from typing import Any, Literal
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
    headline: str
    driver_category: str
    what: str
    how: str
    future_impact: str
    demand_signal: Literal["positive", "negative", "mixed", "unclear"]
    price_signal: Literal["bullish", "bearish", "mixed", "unclear"]
    source_url: str
    published_date: str = "unknown"
    retrieved_at: str


class FxPetroleumResearchBrief(BaseModel):
    topic: str = "usd_inr_petroleum_indian_bitumen"
    executive_summary: str
    usd_inr_snapshot: str
    petroleum_benchmark_snapshot: str
    what_summary: str
    how_summary: str
    future_impact_summary: str
    news_items: list[MacroPricingNewsItem] = Field(default_factory=list)
    evidence: list[EvidenceItem] = Field(default_factory=list)
    data_gaps: list[str] = Field(default_factory=list)


class CommodityImpactOutlook(BaseModel):
    horizon: Literal["1M", "3M"]
    demand_bias: Literal["increasing", "decreasing", "mixed", "unclear"]
    demand_outlook_summary: str
    demand_mechanisms: list[str] = Field(default_factory=list)
    commodity_price_bias: Literal["bullish", "bearish", "mixed", "unclear"]
    commodity_price_what: str
    commodity_price_how: str
    commodity_price_future_impact: str
    observed_reference_prices: list[str] = Field(default_factory=list)
    scenario_bear: str
    scenario_base: str
    scenario_bull: str
    confidence: int = Field(ge=0, le=100)
    key_catalysts: list[str] = Field(default_factory=list)
    invalidation_triggers: list[str] = Field(default_factory=list)
    contradictions: list[str] = Field(default_factory=list)
    data_gaps: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Phase 4: Structured Extraction & Infographic Report Data Contract
# ---------------------------------------------------------------------------

FactKind = Literal["reported", "forecast", "opinion"]
DirectionLabel = Literal["Rising", "Falling", "Steady", "Mixed", "Unclear"]
BlockType = Literal[
    "text",
    "stat",
    "bar",
    "line",
    "share",
    "comparison",
    "timeline",
    "process",
    "matrix",
    "table",
    "quote",
    "callout",
]


class CollectedSource(BaseModel):
    id: str
    title: str
    publisher: str
    url: str
    published_at: str = "unknown"
    accessed_at: str
    query_group: str = ""
    snippet: str = ""
    cleaned_text: str = ""
    content_hash: str = ""
    fetch_status: Literal["ok", "snippet_only", "blocked", "error"] = "ok"
    error: str = ""


class RawExtractedFact(BaseModel):
    metric: str = Field(
        description=(
            "Normalized metric slug: usd_inr, brent_crude, wti_crude, indian_crude_basket, "
            "hsfo, bitumen_vg10, bitumen_vg30, bitumen_vg40, bitumen_fob, psu_revision, "
            "import_parity, road_demand, rbi_policy, or other."
        )
    )
    value: str = Field(
        description="Exact numeric or concise string value that appears verbatim inside `quote` (e.g. '92.97', '$93', '50 bps', '84,822', 'withdrawn')."
    )
    unit: str = Field(
        default="",
        description="Unit string such as 'INR/USD', 'USD/bbl', 'INR/MT', 'USD/MT', '%', 'bps', 'lakh MT', or empty string.",
    )
    date: str = Field(
        default="unknown",
        description="Date associated with this fact (YYYY-MM-DD if stated, or 'unknown').",
    )
    basis: str = Field(
        default="",
        description="Pricing/data basis such as 'spot', 'futures', 'closing', 'consensus', 'ex-refinery', 'FOB', 'forecast', or empty.",
    )
    location_or_grade: str = Field(
        default="",
        description="Location, benchmark, or grade such as 'VG-30 Bulk', 'IOCL Mathura', 'All-India', or empty.",
    )
    statement: str = Field(
        description="Concise 1-sentence factual summary grounded strictly in the quote."
    )
    quote: str = Field(
        description="Exact verbatim substring copied from the supplied source text containing `value`."
    )
    kind: FactKind


class SourceFactList(BaseModel):
    facts: list[RawExtractedFact] = Field(default_factory=list)


class ExtractedFact(BaseModel):
    id: str
    source_id: str
    metric: str
    value: str
    numeric_value: float | None = None
    unit: str = ""
    date: str = "unknown"
    basis: str = ""
    location_or_grade: str = ""
    statement: str
    quote: str
    kind: FactKind


class FactConflict(BaseModel):
    metric: str
    unit: str = ""
    description: str
    fact_ids: list[str] = Field(default_factory=list)


class ConfidenceAssessment(BaseModel):
    level: Literal["High", "Medium", "Low"]
    reason: str
    independent_sources: int = 0
    recent_sources: int = 0
    disagreement_count: int = 0


class AnalysisFindingDraft(BaseModel):
    headline: str = Field(description="Concise finding headline (max 12 words). State the finding, not a generic label.")
    detail: str = Field(description="Analytical detail (max 40 words) referencing fact IDs like [F1].")
    fact_ids: list[str] = Field(default_factory=list)


class AnalysisSectionDraft(BaseModel):
    section_id: Literal["usd-inr", "crude", "indian-bitumen-price", "demand"]
    heading: str = Field(description="Headline stating the finding (never 'What', 'How', or 'Future Impact').")
    takeaway: str = Field(description="One-sentence takeaway (max 25 words).")
    narrative: str = Field(description="Cohesive analysis paragraph(s) citing fact IDs like [F1]. Never invent any number.")
    fact_ids: list[str] = Field(default_factory=list)


class ProcessStepNote(BaseModel):
    step: Literal["crude_feedstock", "usd_inr_fx", "import_refinery_cost", "indian_bitumen_price", "road_demand"]
    summary: str = Field(description="1 concise sentence explaining this transmission link, citing fact IDs.")
    fact_ids: list[str] = Field(default_factory=list)


class ScenarioNarrativeDraft(BaseModel):
    case: Literal["Bear", "Base", "Bull"]
    direction: DirectionLabel
    conditions: str = Field(description="Trigger conditions and impact on Indian bitumen costs/demand in plain words, citing fact IDs.")
    price_range: str = Field(
        default="Not found",
        description="Explicit price range ONLY if a source fact states a range; otherwise 'Not found'.",
    )
    fact_ids: list[str] = Field(default_factory=list)


class RecommendationDraft(BaseModel):
    action: str
    why: str
    fact_ids: list[str] = Field(default_factory=list)


class WatchItemDraft(BaseModel):
    date: str = Field(description="YYYY-MM-DD or explicit window from facts.")
    event: str
    why_it_matters: str
    fact_ids: list[str] = Field(default_factory=list)


class AnalysisNarrative(BaseModel):
    title: str = Field(description="Informative report title stating the core finding (max 90 chars).")
    answer: str = Field(description="Direct answer to the user's question (max 60 words), citing fact IDs.")
    price_direction: DirectionLabel
    demand_direction: DirectionLabel
    key_findings: list[AnalysisFindingDraft] = Field(default_factory=list)
    sections: list[AnalysisSectionDraft] = Field(default_factory=list)
    process_notes: list[ProcessStepNote] = Field(default_factory=list)
    scenarios: list[ScenarioNarrativeDraft] = Field(default_factory=list)
    recommendations: list[RecommendationDraft] = Field(default_factory=list)
    watch_items: list[WatchItemDraft] = Field(default_factory=list)
    invalidation_triggers: list[str] = Field(default_factory=list)
    additional_gaps: list[str] = Field(default_factory=list)


class ReportSource(BaseModel):
    id: str
    title: str
    publisher: str
    url: str
    published_at: str = "unknown"
    accessed_at: str


class ReportKeyFinding(BaseModel):
    headline: str
    detail: str
    source_ids: list[str] = Field(default_factory=list)
    fact_ids: list[str] = Field(default_factory=list)


class ReportKeyNumber(BaseModel):
    value: str
    unit: str = ""
    label: str
    as_of: str = "unknown"
    source_ids: list[str] = Field(default_factory=list)
    fact_id: str = ""
    kind: FactKind = "reported"
    forecast_source: str = ""


class ReportRecommendation(BaseModel):
    action: str
    why: str
    source_ids: list[str] = Field(default_factory=list)
    fact_ids: list[str] = Field(default_factory=list)


class ReportBlock(BaseModel):
    type: BlockType
    title: str = ""
    unit: str = ""
    as_of: str = ""
    source_ids: list[str] = Field(default_factory=list)
    fact_ids: list[str] = Field(default_factory=list)
    data: dict[str, Any] = Field(default_factory=dict)


class ReportSection(BaseModel):
    id: str
    heading: str
    takeaway: str
    blocks: list[ReportBlock] = Field(default_factory=list)


class ReportDocument(BaseModel):
    title: str
    question: str
    horizon: Literal["1M", "3M"] = "1M"
    generated_at: str
    answer: str
    price_direction: DirectionLabel
    demand_direction: DirectionLabel
    confidence: ConfidenceAssessment
    key_findings: list[ReportKeyFinding] = Field(default_factory=list)
    key_numbers: list[ReportKeyNumber] = Field(default_factory=list)
    sections: list[ReportSection] = Field(default_factory=list)
    recommendations: list[ReportRecommendation] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)
    sources: list[ReportSource] = Field(default_factory=list)
