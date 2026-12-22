"""Week 13 style typed, read-only tool registry."""
import os
import asyncio
import re
from dataclasses import dataclass
from decimal import Decimal, DecimalException
from typing import Awaitable, Callable, Literal
from urllib.parse import urlsplit

import httpx
from pydantic import BaseModel, ConfigDict, Field, field_validator

from .catalogue import discover, hierarchy
from .injection_defence import safe, UnsafeEvidence, guard_evidence


class Args(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Search(Args):
    query: str = Field(min_length=3, max_length=180, pattern=r"^[\p{L}0-9 .,'()/?-]+$")


class PolicyQuestion(Args):
    query: str = Field(min_length=2, max_length=1000)


class RetrievalQuery(PolicyQuestion):
    scheme: str | None = Field(default=None, min_length=2, max_length=160,
        description="Optional exact scheme name for extra candidates during hybrid or lexical reranking. Never a filter.")
    top_k: int = Field(ge=1, le=40, strict=True)
    strategy: Literal["semantic", "lexical", "hybrid"]
    rerank: bool = Field(strict=True)
    use_hyde: bool = Field(default=False, strict=True,
        description="During replanning only, opt in for hybrid or semantic searches when wording differences likely caused a miss.")
    source: str | None = Field(default=None, min_length=1, max_length=250)
    page: int | None = Field(default=None, ge=1, le=100000)


class Nearby(Args):
    service: Literal["passport office", "aadhaar centre", "government hospital", "post office", "epfo office"]
    pin: str = Field(pattern=r"^[1-9][0-9]{5}$")


class Calculation(Args):
    amount: Decimal = Field(gt=0, le=10**10, max_digits=13, decimal_places=2)
    percent: Decimal = Field(ge=0, le=100, max_digits=7, decimal_places=4)


DISCOVERY_KEYWORD = r"^[A-Za-z0-9]{2,32}$"


class Discovery(Args):
    umbrella: str | None = Field(default=None, max_length=160,
        description="Exact parent scheme name or alias for a catalogue hierarchy lookup. Otherwise null.")
    level: Literal["component", "reference"] = Field(default="component",
        description="Choose reference for linked schemes, component for sub-schemes or general discovery.")
    terms: list[str] = Field(min_length=1, max_length=6,
        description='Use separate lowercase keywords such as ["urban","youth"]. All must match. '
                    'Use ["all"] when umbrella is set. Put full scheme names and versions in umbrella or a policy query.')

    @field_validator("terms")
    @classmethod
    def valid(cls, terms):
        if not all(re.fullmatch(DISCOVERY_KEYWORD, t) for t in terms):
            raise ValueError("Use individual keywords")
        return terms


class Result(BaseModel):
    text: str = Field(min_length=1)
    sources: list[str] = Field(default_factory=list)
    error: str | None = None
    cost_usd: float | None = 0
    evidence: list[dict] = Field(default_factory=list)
    retrieved: list[str] = Field(default_factory=list)
    quarantined: int = 0
    hyde: dict = Field(default_factory=dict)
    hits: list[dict] = Field(default_factory=list)
    confidence: float = Field(default=1, ge=0, le=1)


@dataclass(frozen=True)
class Tool:
    description: str
    schema: type[Args]
    run: Callable[[Args], Awaitable[Result]]
    external: bool = False
    idempotent: bool = True

    async def call(self, arguments):
        args = self.schema.model_validate(arguments)
        if not safe(args.model_dump_json()):
            raise UnsafeEvidence()
        result = Result.model_validate(await self.run(args))
        if not safe(result.text) or any(
            not (official(ref) if self.run is web else safe(ref)) for ref in result.sources
        ):
            raise UnsafeEvidence()
        return result


async def calculate(args):
    try:
        value = (args.amount * args.percent / 100).quantize(Decimal("0.01"))
    except DecimalException as exc:
        raise ValueError("Invalid decimal") from exc
    return Result(text=f"{args.percent}% of {args.amount} = INR {value}. Arithmetic only, eligibility not assessed.")


async def catalogue(args):
    if args.umbrella:
        entries = await asyncio.to_thread(hierarchy, args.umbrella, args.level)
        if not entries:
            return Result(text="No matching catalogue rows.", error="no_match", confidence=0)
        lines = [f"{parent} -> {name} [{src} p.{page}]" for name,parent,src,page in entries]
        return Result(text=f"Candidate {args.level} relationships. Verify against the sources.\n"
                      + "\n".join(lines), sources=[f"{src} p.{page}" for _,_,src,page in entries])
    total, hits, matches = await asyncio.to_thread(discover, args.terms)
    if not hits and not matches:
        return Result(text="No matching pages. Try fewer keywords.", error="no_match", confidence=0)
    refs = [f"{src} p.{page}" for _,src,page,_ in matches]
    lines = [f"{name} ({tags}) [{src} p.{page}]" for name,src,page,tags in matches]
    if args.terms != ["all"]:
        lines.append(f"Additional keyword check across {total} PDFs. Verify these passages separately.")
        for name, (page, snippet) in hits.items():
            if safe(snippet):
                lines.append(f"{name} p.{page}: {snippet}")
                refs.append(f"{name} p.{page}")
    if not refs:
        raise UnsafeEvidence()
    return Result(text=f"Tagged entries ({', '.join(args.terms)}): {len(matches)}. "
                       "Partial catalogue, not an eligibility determination.\n"
                       + "\n".join(lines), sources=list(dict.fromkeys(refs)))


async def post(url, headers, payload):
    async with httpx.AsyncClient(timeout=8, follow_redirects=False) as client:
        response = await client.post(url, headers=headers, json=payload)
        response.raise_for_status()
        return response.json()


def official(url):
    parsed = urlsplit(url)
    return bool(parsed.scheme == "https" and parsed.hostname and not parsed.username
                and parsed.hostname.endswith((".gov.in", ".nic.in"))
                and re.fullmatch(r"[A-Za-z0-9.-]+", parsed.netloc)
                and not re.search(r"[\s<>\[\]()\\]", url))


def unit_price(variable):
    value = os.getenv(variable)
    if not value:
        return None
    price = Decimal(value)
    return float(price) if price.is_finite() and 0 <= price <= 1000 else None


async def web(args):
    key = os.environ["TAVILY_API_KEY"]
    data = await post("https://api.tavily.com/search", {"Authorization": "Bearer " + key},
                      {"query": args.query, "include_domains": ["gov.in", "nic.in"], "max_results": 5})
    rows = [r for r in data["results"] if official(r["url"]) and safe(r["title"])]
    return Result(text="Official-domain search leads. Verify issue dates and applicability.\n" +
                  "\n".join(r["title"] for r in rows), sources=[r["url"] for r in rows],
                  error=None if rows else "no_match", cost_usd=unit_price("TAVILY_USD_PER_CALL"))


async def nearby(args):
    key = os.environ["GOOGLE_PLACES_API_KEY"]
    data = await post("https://places.googleapis.com/v1/places:searchText",
                      {"X-Goog-Api-Key": key, "X-Goog-FieldMask": "places.displayName,places.formattedAddress,places.id"},
                      {"textQuery": f"{args.service} near {args.pin}, India", "regionCode": "IN", "pageSize": 5})
    places = [r for r in data.get("places", []) if re.fullmatch(r"[\w-]+", r["id"])]
    return Result(text="Place matches near the PIN. Confirm service availability.\n" +
                  "\n".join(f"{r['displayName']['text']} - {r['formattedAddress']}" for r in places),
                  sources=["Google Places " + r["id"] for r in places],
                  error=None if places else "no_match", cost_usd=unit_price("PLACES_USD_PER_CALL"))


async def policy_diagnostics(query):
    from src.pipeline.pipeline import ask_rag, load_settings
    settings = load_settings().rag.model_copy(deep=True)
    settings.semantic_cache.enabled = False
    settings.citation_prompt_enabled = True
    settings.validate_answer_citations = True
    return await ask_rag(query, rag_settings=settings, evidence_guard=guard_evidence)


async def retrieve_documents(args):
    from .retrieval import search
    return await search(args)


TOOLS = {
    "discover_schemes": Tool(
        'Find candidate schemes across the catalogue by beneficiary, sector or location. '
        'Example: schemes for urban youth uses terms ["urban","youth"] and umbrella null. '
        'For an explicit catalogue relationship lookup, put the exact name in umbrella '
        'and use terms ["all"]. Catalogue relationships alone cannot establish policy facts '
        'such as eligibility, counts or exceptions.',
        Discovery, catalogue),
    "calculate_benefit": Tool(
        "Perform explicitly requested percentage arithmetic using a confirmed INR amount and rate. "
        "Dates, counts and scheme versions alone do not request a calculation.",
        Calculation, calculate),
    "search_government_web": Tool(
        "Search official government sites only when the user explicitly requests a web search "
        "or recent updates. Exclude requests limited to supplied guidelines.",
        Search, web, True),
    "find_nearby_services": Tool(
        "Locate a supported public facility near a six-digit Indian PIN supplied in this question. "
        "Use only for explicit requests to find a physical service location.",
        Nearby, nearby, True),
    "policy": Tool(
        "Retrieve source passages for factual, procedural and scenario questions about policies or schemes. "
        "Start here for a named scheme or supplied document, including comparisons, counts, verticals, "
        "components, objectives, eligibility, exclusions, exceptions, benefits, rates and procedures. "
        "Preserve the scheme name and version. Only use exact known source or page filters. "
        "Leave unused filters null.",
        RetrievalQuery, retrieve_documents),
}
