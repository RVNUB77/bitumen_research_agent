from functools import lru_cache
import json
import os
from pathlib import Path
import re
from typing import Any, TypeVar

from dotenv import find_dotenv, load_dotenv
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.rate_limiters import InMemoryRateLimiter
from langchain_google_genai import ChatGoogleGenerativeAI
from pydantic import BaseModel

from schemas import CommodityImpactOutlook, StorageResearchBrief

T = TypeVar("T", bound=BaseModel)


def _load_project_env() -> None:
    here = Path(__file__).resolve()
    for candidate in (here.parent / ".env", here.parents[1] / ".env"):
        if candidate.exists():
            load_dotenv(candidate, override=False)
    found = find_dotenv(usecwd=True)
    if found:
        load_dotenv(found, override=False)


_load_project_env()

rate_limiter = InMemoryRateLimiter(
    requests_per_second=0.2,
    check_every_n_seconds=0.5,
    max_bucket_size=1,
)


def _get_gemini_api_key() -> str:
    _load_project_env()
    api_key = (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or "").strip()
    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY (or GOOGLE_API_KEY) is missing. Set it in .env before running research."
        )
    os.environ.setdefault("GOOGLE_API_KEY", api_key)
    return api_key


def _make_llm(model_name: str, temperature: float = 0.1) -> ChatGoogleGenerativeAI:
    api_key = _get_gemini_api_key()
    return ChatGoogleGenerativeAI(
        model=model_name,
        temperature=temperature,
        google_api_key=api_key,
        max_retries=5,
        rate_limiter=rate_limiter,
    )


@lru_cache(maxsize=4)
def get_research_llm() -> ChatGoogleGenerativeAI:
    return _make_llm(os.getenv("GEMINI_MODEL", "gemini-4-hydrogen"))


@lru_cache(maxsize=4)
def get_fallback_llm() -> ChatGoogleGenerativeAI:
    return _make_llm(os.getenv("GEMINI_FALLBACK_MODEL", "gemini-3.5-flash-lite"))


@lru_cache(maxsize=4)
def get_synthesis_llm() -> ChatGoogleGenerativeAI:
    return _make_llm(os.getenv("GEMINI_SYNTHESIS_MODEL", "gemini-4-hydrogen"))


GROUNDING_RULES = """Use ONLY the supplied evidence.
- Focus exclusively on bitumen storage devices, heated storage tanks, portable/mobile bitumen storage units, bitumen melting/decanter equipment, PMB/emulsion agitated storage, port/terminal heated tankage, and their direct link to aggregate bitumen demand and bitumen as a commodity price.
- Do NOT analyze or predict individual company stock prices, share valuations, or equity tickers.
- Every evidence item and news item MUST include `source_url`, `published_date` (or "unknown"), and `retrieved_at`.
- Ignore undated price circulars when inferring current commodity price direction; log them explicitly in `data_gaps`.
- Never invent commodity prices (e.g., Rs/MT, USD/MT), tank capacities, utilization rates, or volumes. Put missing facts in `data_gaps`.
- Clearly separate observed empirical facts from forward-looking analytical inference."""

PUBLICATION_STYLE = """WRITING STANDARD (Published Commodity Research Monograph):
- Write in an authoritative, analytical, objective third-person research tone suitable for an institutional commodity intelligence publication (comparable to S&P Global Commodity Insights or Argus Media research briefs).
- Avoid marketing fluff, bullet-fragment shorthand, or vague generalities. Use complete, cohesive, information-dense paragraphs with precise engineering and market terminology (e.g., VG-10/VG-30/VG-40, PMB, thermal-oil heating coils, viscosity retention, demurrage, bulk-to-drum arbitrage, import-parity pricing, working-capital turnover, pre-monsoon inventory buffering).
- Explicitly connect technical storage characteristics (insulation, thermal efficiency, heating medium, mobility, agitation, terminal throughput) to commercial market outcomes (bitumen offtake elasticity, regional supply buffers, and commodity price formation).
- Ensure `what_summary`, `how_summary`, `future_impact_summary`, and `executive_summary` are substantive and thorough rather than single-sentence summaries."""

storage_research_prompt = ChatPromptTemplate.from_messages([
    (
        "system",
        "You are a Principal Bitumen Storage Infrastructure & Commodity Research Analyst authoring a formal market research paper.\n"
        "Organize ALL research rigorously around:\n"
        "  1. WHAT: Concrete storage-device innovations, equipment deployments, terminal/port heated tankage expansions, and operational developments observed in dated sources.\n"
        "  2. HOW: Engineering, thermodynamic, and logistical transmission mechanisms—how these storage systems alter heating costs, oxidation/viscosity degradation, drum-decanting losses, port vessel turnaround, and supply-chain buffering.\n"
        "  3. FUTURE IMPACT: Forward-looking assessment over the target horizon of how these storage shifts reshape aggregate bitumen paving demand and bitumen commodity pricing.\n\n"
        + PUBLICATION_STYLE
        + "\n\n"
        + GROUNDING_RULES,
    ),
    (
        "human",
        "As of (UTC): {as_of_date}\nHorizon: {horizon}\nOptional User Focus: {custom_focus}\n\n"
        "Retrieved Evidence:\n{evidence}\n\n"
        "Produce a publication-grade `StorageResearchBrief` containing:\n"
        "- A cohesive formal `executive_summary` (Abstract).\n"
        "- Thorough multi-sentence `what_summary`, `how_summary`, and `future_impact_summary`.\n"
        "- Detailed `news_items` for every distinct storage-device or tankage development present in the evidence (each with its own substantive `what`, `how`, and `future_impact`).\n"
        "- Verbatim-grounded `evidence` citations and transparent `data_gaps`.",
    ),
])

commodity_impact_prompt = ChatPromptTemplate.from_messages([
    (
        "system",
        "You are a Senior Energy & Bitumen Commodity Strategist authoring the Pricing & Demand Outlook section of a published research monograph.\n"
        "Evaluate how the researched bitumen storage devices and heated tankage developments drive aggregate bitumen DEMAND and bitumen as a COMMODITY PRICE (VG-10, VG-30, VG-40; bulk vs packed drum).\n"
        "Do NOT output individual stock prices, equity tickers, or corporate equity recommendations.\n\n"
        "Analytical Structure Required:\n"
        "- Demand Outlook: Explain both structural and seasonal demand mechanisms (e.g., extending the paving window, enabling remote hot-mix plants via mobile heated tanks, bulk parcel absorption ahead of monsoon/post-monsoon surges).\n"
        "- Commodity Price Transmission (WHAT / HOW / FUTURE IMPACT): Ground `commodity_price_what` strictly in observed prices/cost signals; explain in `commodity_price_how` how storage capacity, thermal energy efficiency, demurrage savings, and bulk-vs-drum substitution transmit into bitumen commodity prices; project in `commodity_price_future_impact` how price volatility, regional basis, and bulk-drum spreads evolve over {horizon}.\n"
        "- Scenario Matrix: Provide substantive, internally consistent `scenario_bear`, `scenario_base`, and `scenario_bull` narratives with explicit triggers.\n"
        "- Grounding Discipline: If exact spot commodity prices are absent from the evidence, do NOT fabricate Rs/MT or USD/MT numbers; leave `observed_reference_prices` empty (or include only explicitly cited ones), express scenarios qualitatively/conditionally, calibrate `confidence` conservatively, and record missing price benchmarks in `data_gaps`.\n\n"
        + PUBLICATION_STYLE
        + "\n\n"
        + GROUNDING_RULES,
    ),
    (
        "human",
        "As of (UTC): {as_of_date}\nHorizon: {horizon}\n\n"
        "Storage Device Research Brief (JSON):\n{research_json}\n\n"
        "Produce a rigorous, publication-ready `CommodityImpactOutlook` over the {horizon} horizon.",
    ),
])

json_repair_prompt = ChatPromptTemplate.from_messages([
    (
        "system",
        "Extract and repair the response into a valid JSON object matching this JSON schema exactly. "
        "Return ONLY raw JSON with no markdown fences.\nSchema:\n{schema_json}",
    ),
    ("human", "Raw output to repair:\n{raw_text}"),
])


def get_storage_research_chain():
    return (
        storage_research_prompt | get_research_llm().with_structured_output(StorageResearchBrief)
    ).with_fallbacks([
        storage_research_prompt | get_fallback_llm().with_structured_output(StorageResearchBrief)
    ])


def get_commodity_impact_chain():
    return (
        commodity_impact_prompt | get_synthesis_llm().with_structured_output(CommodityImpactOutlook)
    ).with_fallbacks([
        commodity_impact_prompt | get_fallback_llm().with_structured_output(CommodityImpactOutlook)
    ])


def _coerce_text(value: Any) -> str:
    """Safely extract plain text from AIMessage objects, strings, or multimodal content lists."""
    if value is None:
        return ""
    if hasattr(value, "content"):
        content = getattr(value, "content")
        if content:
            text = _coerce_text(content)
            if text:
                return text
        msg_text = getattr(value, "text", None)
        if isinstance(msg_text, str):
            return msg_text
        return str(value)
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        parts: list[str] = []
        for item in value:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                if item.get("type") == "thinking":
                    continue
                if isinstance(item.get("text"), str):
                    parts.append(item["text"])
                elif isinstance(item.get("content"), str):
                    parts.append(item["content"])
        return "\n".join(p for p in parts if p).strip()
    if isinstance(value, dict):
        if isinstance(value.get("text"), str):
            return value["text"]
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def _extract_json_block(value: Any) -> str:
    cleaned = _coerce_text(value).strip()
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned)
    if fence:
        return fence.group(1).strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        return cleaned[start : end + 1]
    return cleaned


def _parse_and_validate(text: Any, schema_cls: type[T]) -> T:
    raw_json = _extract_json_block(text)
    data = json.loads(raw_json)
    if isinstance(data, dict):
        for field_name, field_info in schema_cls.model_fields.items():
            if field_name in data and data[field_name] is None:
                if field_name == "published_date":
                    data[field_name] = "unknown"
                elif getattr(field_info.annotation, "__origin__", None) is list:
                    data[field_name] = []
        if "confidence" in data and isinstance(data["confidence"], float):
            data["confidence"] = max(0, min(100, int(round(data["confidence"]))))
    return schema_cls.model_validate(data)


def invoke_with_json_repair(chain, prompt, payload: dict, schema_cls: type[T]) -> T:
    """Invoke a structured chain with a JSON-repair fallback if validation fails."""
    try:
        result = chain.invoke(payload)
        if isinstance(result, schema_cls):
            return result
        return schema_cls.model_validate(result)
    except Exception as primary_err:
        repair_llm = get_fallback_llm()
        try:
            raw_msg = (prompt | repair_llm).invoke(payload)
        except Exception:
            repair_llm = get_research_llm()
            raw_msg = (prompt | repair_llm).invoke(payload)

        raw_text = _coerce_text(raw_msg)
        try:
            return _parse_and_validate(raw_text, schema_cls)
        except Exception:
            try:
                repaired_msg = (json_repair_prompt | repair_llm).invoke(
                    {
                        "schema_json": json.dumps(schema_cls.model_json_schema()),
                        "raw_text": raw_text,
                    }
                )
                return _parse_and_validate(repaired_msg, schema_cls)
            except Exception as repair_err:
                raise RuntimeError(
                    f"Structured output failed ({primary_err}); JSON repair failed ({repair_err})"
                ) from repair_err
