from functools import lru_cache
import json
import os
from pathlib import Path
import re
from typing import Any, TypeVar

from dotenv import dotenv_values
from groq import Groq
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.rate_limiters import InMemoryRateLimiter
from langchain_groq import ChatGroq
from pydantic import BaseModel

from schemas import CommodityImpactOutlook, FxPetroleumResearchBrief
from tools import load_project_env, redact_secrets

T = TypeVar("T", bound=BaseModel)

load_project_env()

rate_limiter = InMemoryRateLimiter(
    requests_per_second=0.2,
    check_every_n_seconds=0.5,
    max_bucket_size=1,
)


def _get_groq_api_key() -> str:
    load_project_env()
    api_key = (os.getenv("GROQ_API_KEY") or "").strip()
    if not api_key:
        legacy_key = (os.getenv("GEMINI_API_KEY") or "").strip()
        if legacy_key.startswith("gsk_"):
            api_key = legacy_key
    if not api_key:
        raise RuntimeError(
            "GROQ_API_KEY is missing. Set it in .env before running research."
        )
    os.environ.setdefault("GROQ_API_KEY", api_key)
    return api_key


def _make_llm(model_name: str, temperature: float = 0.1) -> ChatGroq:
    api_key = _get_groq_api_key()
    kwargs: dict[str, Any] = {
        "model_name": model_name,
        "temperature": temperature,
        "groq_api_key": api_key,
        "max_tokens": 6000,
        "max_retries": 2,
        "rate_limiter": rate_limiter,
    }
    if "gpt-oss" in model_name:
        kwargs["reasoning_effort"] = "low"
    return ChatGroq(**kwargs)


MODEL_ENV_VARS = (
    "GROQ_MODEL",
    "GROQ_EXTRACT_MODEL",
    "GROQ_SYNTHESIS_MODEL",
    "GROQ_FALLBACK_MODEL",
)


def get_configured_models() -> dict[str, str]:
    """Read Groq model IDs from environment variables, falling back to .env.example names."""
    load_project_env()
    example_path = Path(__file__).resolve().parent / ".env.example"
    example_vals = dotenv_values(example_path) if example_path.exists() else {}

    resolved: dict[str, str] = {}
    missing: list[str] = []
    for var in MODEL_ENV_VARS:
        val = (os.getenv(var) or example_vals.get(var) or "").strip()
        if not val:
            missing.append(var)
        else:
            resolved[var] = val
    if missing:
        raise RuntimeError(
            f"Missing Groq model environment variable(s): {', '.join(missing)}. "
            "Set them in .env or .env.example."
        )
    return resolved


def validate_groq_models(timeout: float = 8.0) -> dict[str, Any]:
    """Verify configured model IDs against Groq's /models endpoint at startup."""
    configured = get_configured_models()
    api_key = _get_groq_api_key()
    client = Groq(api_key=api_key, timeout=timeout)
    available = sorted(
        m.id for m in (client.models.list().data or []) if getattr(m, "id", None)
    )
    available_set = set(available)
    unavailable = {
        var: model_id
        for var, model_id in configured.items()
        if model_id not in available_set
    }
    if unavailable:
        bad_list = ", ".join(f"{k}={v}" for k, v in unavailable.items())
        raise RuntimeError(
            f"Configured Groq model(s) unavailable on your account: {bad_list}. "
            f"Available models: {', '.join(available) or 'none returned'}. "
            "Update .env (or .env.example) with a valid model ID."
        )
    return {"ok": True, "configured": configured, "available": available}


@lru_cache(maxsize=4)
def get_research_llm() -> ChatGroq:
    return _make_llm(get_configured_models()["GROQ_MODEL"])


@lru_cache(maxsize=4)
def get_extract_llm() -> ChatGroq:
    return _make_llm(get_configured_models()["GROQ_EXTRACT_MODEL"])


@lru_cache(maxsize=4)
def get_fallback_llm() -> ChatGroq:
    return _make_llm(get_configured_models()["GROQ_FALLBACK_MODEL"])


@lru_cache(maxsize=4)
def get_synthesis_llm() -> ChatGroq:
    return _make_llm(get_configured_models()["GROQ_SYNTHESIS_MODEL"])


GROUNDING_RULES = """Use ONLY the supplied evidence.
- Focus exclusively on how the US Dollar (USD/INR exchange rate, DXY, RBI FX intervention/policy) and petroleum pricing (Brent/WTI crude oil, Indian crude basket, HSFO/fuel oil, Singapore/Middle East FOB bitumen, and Indian PSU IOC/BPCL/HPCL fortnightly refinery-gate pricing) affect the Indian bitumen market (demand, import parity, and VG-10/VG-30/VG-40/PMB commodity prices).
- Do NOT analyze or predict individual company stock prices, share valuations, or equity tickers.
- Every evidence item and news item MUST include `source_url`, `published_date` (or "unknown"), and `retrieved_at`.
- Ignore undated price circulars when inferring current commodity price direction; log them explicitly in `data_gaps`.
- Never invent USD/INR rates, Brent/WTI prices ($/bbl), HSFO prices, or Indian bitumen prices (Rs/MT, USD/MT). Put missing benchmarks in `data_gaps`.
- Clearly separate observed empirical facts from forward-looking analytical inference."""

PUBLICATION_STYLE = """WRITING STANDARD (Published Commodity & Macro Research Monograph):
- Write in an authoritative, analytical, objective third-person research tone suitable for an institutional commodity intelligence publication (comparable to S&P Global Commodity Insights, Argus Media, or Platts energy briefs).
- Avoid marketing fluff, bullet-fragment shorthand, or vague generalities. Use complete, cohesive, information-dense paragraphs with precise energy and FX market terminology (e.g., USD/INR pass-through, import-parity pricing, Brent-to-HSFO crack, PSU 1st/16th fortnightly revision cycle, VG-10/VG-30/VG-40, bulk vs packed drum spread, NHAI/MoRTH paving execution, working-capital cost).
- Explicitly trace the quantitative/economic linkage from USD/INR and crude/petroleum benchmarks to Indian landed cargo costs, domestic refinery margins, contractor procurement elasticity, and INR/MT bitumen price formation.
- Ensure `executive_summary`, `what_summary`, `how_summary`, and `future_impact_summary` are substantive and thorough rather than single-sentence summaries."""

macro_research_prompt = ChatPromptTemplate.from_messages([
    (
        "system",
        "You are a Principal Energy Macro & Indian Bitumen Market Strategist authoring a formal commodity research paper.\n"
        "Analyze how US Dollar (USD/INR) dynamics and global/domestic petroleum pricing affect the Indian bitumen market.\n"
        "Organize ALL research rigorously around:\n"
        "  1. WHAT: Concrete developments in USD/INR exchange rate, Brent/crude oil and HSFO/fuel oil benchmarks, Indian PSU (IOCL/BPCL/HPCL) fortnightly bitumen price revisions, and import cargo economics observed in dated sources.\n"
        "  2. HOW: Macroeconomic and refining transmission mechanisms—how currency depreciation/appreciation and crude/HSFO shifts flow through import-parity formulas (FOB USD/MT + ocean freight * USD/INR + duties/handling), PSU pricing lags, refinery yield economics (bitumen vs HSFO/coker), and road EPC working capital.\n"
        "  3. FUTURE IMPACT: Forward-looking assessment over the target horizon of how FX and petroleum trajectories reshape Indian bitumen paving demand, domestic-vs-import market share, and VG-10/VG-30/VG-40 commodity pricing.\n\n"
        + PUBLICATION_STYLE
        + "\n\n"
        + GROUNDING_RULES,
    ),
    (
        "human",
        "As of (UTC): {as_of_date}\nHorizon: {horizon}\nOptional User Focus: {custom_focus}\n\n"
        "Retrieved Evidence:\n{evidence}\n\n"
        "Produce a publication-grade `FxPetroleumResearchBrief` containing:\n"
        "- A cohesive formal `executive_summary` (Abstract).\n"
        "- Strictly grounded `usd_inr_snapshot` and `petroleum_benchmark_snapshot` summaries.\n"
        "- Thorough multi-sentence `what_summary`, `how_summary`, and `future_impact_summary`.\n"
        "- Detailed `news_items` for each distinct FX, petroleum, or Indian bitumen pricing development present in the evidence (each with its own substantive `what`, `how`, and `future_impact`).\n"
        "- Verbatim-grounded `evidence` citations and transparent `data_gaps`.\n"
        "Return valid JSON only matching the `FxPetroleumResearchBrief` schema.",
    ),
])

commodity_impact_prompt = ChatPromptTemplate.from_messages([
    (
        "system",
        "You are a Senior Energy, FX & Indian Bitumen Commodity Strategist authoring the Pricing & Demand Outlook section of a published research monograph.\n"
        "Evaluate how the researched USD/INR exchange rate movements and petroleum/crude oil pricing drive aggregate Indian bitumen DEMAND and Indian bitumen COMMODITY PRICES (VG-10, VG-30, VG-40, PMB; bulk vs packed drum; domestic PSU vs imported).\n"
        "Do NOT output individual stock prices, equity tickers, or corporate equity recommendations.\n\n"
        "Analytical Structure Required:\n"
        "- Demand Outlook: Explain structural and cyclical demand mechanisms (e.g., EPC contractor margin sensitivity under fixed-price vs price-variation clauses, pre-monsoon/post-monsoon restocking ahead of expected PSU revisions, substitution between domestic PSU bulk and imported cargoes).\n"
        "- Commodity Price Transmission (WHAT / HOW / FUTURE IMPACT): Ground `commodity_price_what` strictly in observed FX rates, Brent/HSFO benchmarks, and Indian bitumen price markers; explain in `commodity_price_how` how USD/INR pass-through, crude/HSFO crack spreads, ocean freight, and PSU 1st/16th fortnightly revisions transmit into INR/MT bitumen prices; project in `commodity_price_future_impact` how outright INR/MT prices, domestic-vs-import parity spreads, and bulk-vs-drum differentials evolve over {horizon}.\n"
        "- Scenario Matrix: Provide substantive, internally consistent `scenario_bear`, `scenario_base`, and `scenario_bull` narratives with explicit FX and crude/petroleum triggers.\n"
        "- Grounding Discipline: If exact spot FX, crude, or bitumen prices are absent from the evidence, do NOT fabricate Rs/MT, $/bbl, or USD/INR numbers; leave `observed_reference_prices` empty (or include only explicitly cited ones), express scenarios qualitatively/conditionally, calibrate `confidence` conservatively, and record missing price benchmarks in `data_gaps`.\n\n"
        + PUBLICATION_STYLE
        + "\n\n"
        + GROUNDING_RULES,
    ),
    (
        "human",
        "As of (UTC): {as_of_date}\nHorizon: {horizon}\n\n"
        "USD/INR & Petroleum Research Brief (JSON):\n{research_json}\n\n"
        "Produce a rigorous, publication-ready `CommodityImpactOutlook` over the {horizon} horizon. "
        "Return valid JSON only matching the `CommodityImpactOutlook` schema.",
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


def get_macro_research_chain():
    return (
        macro_research_prompt | get_research_llm().with_structured_output(FxPetroleumResearchBrief, method="json_schema")
    ).with_fallbacks([
        macro_research_prompt | get_fallback_llm().with_structured_output(FxPetroleumResearchBrief, method="json_schema")
    ])


def get_commodity_impact_chain():
    return (
        commodity_impact_prompt | get_synthesis_llm().with_structured_output(CommodityImpactOutlook, method="json_schema")
    ).with_fallbacks([
        commodity_impact_prompt | get_fallback_llm().with_structured_output(CommodityImpactOutlook, method="json_schema")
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
                    redact_secrets(
                        f"Structured output failed ({primary_err}); JSON repair failed ({repair_err})"
                    )
                ) from repair_err
