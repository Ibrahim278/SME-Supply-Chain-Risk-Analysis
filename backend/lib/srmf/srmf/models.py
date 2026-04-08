"""Shared domain models for SRMF pipeline.

Contains:
- EntityProfile: resolved entity identity
- ScoringOutcome, PipelineInput: Pydantic models for typed store persistence
- RiskFramework, SourceTrustCatalog: config accessor classes
- EpiIndex, ItucIndex, GsiIndex, TipIndex, CpiData, WgiIndex,
  ChildLaborIndex, UflpaData, IlabData, ModernSlaveryUkData: reference data accessors
"""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, field_validator

from srmf.tools.models import PersonRecord, ScreeningResult


class SubsidiaryRecord(BaseModel):
    """A subsidiary or in-country operating entity discovered by the identity agent."""

    model_config = ConfigDict(extra="forbid")

    name: str
    entity_type: str | None = None  # e.g. "100% Foreign-Owned Subsidiary"
    country: str | None = None  # ISO-2
    address: str | None = None
    phone: str | None = None
    officers: list[str] = []
    source: str | None = None


class EntityProfile(BaseModel):
    """Resolved entity identity -- populated by pre-compute and identity agent, consumed by scoring."""

    model_config = ConfigDict(extra="forbid")

    # --- Identity resolution (set by pre-compute) ---
    legal_name: str | None = None
    registered_country: str | None = None  # ISO-2
    registered_country_iso3: str | None = None  # ISO-3, auto-resolved
    lei: str | None = None
    registry_id: str | None = None
    registry_found: bool | None = None
    resolution_depth: str | None = None  # "lei" | "registry" | "name_only"
    parent_lei: str | None = None
    parent_name: str | None = None

    # --- Entity enrichment (set by identity agent) ---
    entity_type: str | None = None  # e.g. "Public Company", "Private Company"
    sector: str | None = None  # enriched sector/industry description
    ticker: str | None = None  # stock ticker symbol
    cik: str | None = None  # SEC CIK number
    hq_country: str | None = None  # ISO-2 of actual HQ country
    hq_address: str | None = None  # full headquarters address
    incorporation_jurisdiction: str | None = None
    board_size: int | None = None
    executive_officers_count: int | None = None
    subsidiaries: list[SubsidiaryRecord] = []
    source: str | None = None  # data sources used for enrichment

    @field_validator("subsidiaries", mode="before")
    @classmethod
    def _coerce_subsidiaries(cls, v: Any) -> list:
        """LLMs sometimes emit bare strings instead of SubsidiaryRecord dicts."""
        if not isinstance(v, list):
            return v
        return [{"name": item} if isinstance(item, str) else item for item in v]
    last_updated: str | None = None  # date of last profile update (YYYY-MM-DD)

    # --- People (set by identity agent) ---
    directors: list[PersonRecord] = []
    beneficial_owners: list[PersonRecord] = []
    bo_disclosure_expected: bool | None = None

    # --- Screening (set by pre-compute) ---
    screening: ScreeningResult | None = None
    sanctions_hits: list[str] = []
    pep_hits: list[str] = []
    shell_risk: bool | None = None


# ---------------------------------------------------------------------------
# Pydantic models for typed store persistence
# ---------------------------------------------------------------------------


class ScoringOutcome(BaseModel):
    model_config = ConfigDict(extra="forbid")

    theme_scores: dict[str, float]
    composite_score: float
    traffic_light: str
    confidence_grade: str
    confidence_reasoning: str = ""
    red_flags: list[dict[str, Any]] = []
    research_gaps: list[str] = []
    judgement_reasoning: dict[str, dict[str, Any]] = {}
    indicators_fired: dict[str, list[dict[str, Any]]] = {}


class PipelineInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    supplier_name: str
    country: str
    sector: str


# ---------------------------------------------------------------------------
# Config accessor classes
# ---------------------------------------------------------------------------


class RiskFramework:
    def __init__(self, data: dict):
        self._data = data
        self._indicator_index: dict[str, dict] | None = None

    def _build_indicator_index(self) -> dict[str, dict]:
        if self._indicator_index is None:
            self._indicator_index = {}
            for theme_id, theme in self._data["themes"].items():
                for ind in theme["indicators"]:
                    self._indicator_index[ind["id"]] = {**ind, "_theme": theme_id}
        return self._indicator_index

    def theme_ids(self) -> list[str]:
        return list(self._data["themes"].keys())

    def theme_weight(self, theme_id: str) -> float:
        return self._data["themes"][theme_id]["weight"]

    def theme_name(self, theme_id: str) -> str:
        return self._data["themes"][theme_id]["name"]

    def theme_data_sources(self, theme_id: str) -> list[str]:
        return self._data["themes"][theme_id]["data_sources"]

    def indicators_for_theme(self, theme_id: str) -> list[dict]:
        return self._data["themes"][theme_id]["indicators"]

    def has_mitigating_cap(self, theme_id: str) -> bool:
        return self._data["themes"][theme_id].get("mitigating_cap", False)

    def indicator(self, indicator_id: str) -> dict:
        return self._build_indicator_index()[indicator_id]

    def indicator_points(self, indicator_id: str) -> int | tuple[int, int]:
        scoring = self.indicator(indicator_id)["scoring"]
        if scoring["type"] == "fixed":
            return scoring["points"]
        return tuple(scoring["points_range"])

    def indicator_theme(self, indicator_id: str) -> str:
        return self._build_indicator_index()[indicator_id]["_theme"]

    def is_mitigating(self, indicator_id: str) -> bool:
        return self.indicator(indicator_id).get("is_mitigating", False)

    def ordinal_map(self, indicator_id: str) -> dict | None:
        scoring = self.indicator(indicator_id).get("scoring", {})
        return scoring.get("ordinal_map")

    def traffic_light(self, score: float) -> str:
        for color, band in self._data["traffic_light"].items():
            if band["min"] <= score <= band["max"]:
                return color
        raise ValueError(f"Score {score} not covered by traffic_light bands in config")

    def traffic_light_label(self, score: float) -> str:
        for color, band in self._data["traffic_light"].items():
            if band["min"] <= score <= band["max"]:
                return band["label"]
        raise ValueError(f"Score {score} not covered by traffic_light bands in config")

    def confidence_criteria(self, grade: str) -> dict:
        return self._data["confidence_grades"][grade]

    def red_flag_triggers(self) -> list[dict]:
        return self._data["red_flag_triggers"]

    def red_flag(self, trigger_id: int) -> dict | None:
        for rf in self._data["red_flag_triggers"]:
            if rf["id"] == trigger_id:
                return rf
        return None

    def interpretation(self, key: str) -> dict:
        return self._data["interpretation_rules"][key]

    def feedback_loop_max(self) -> int:
        # Default value; callers needing the configured value should
        # read AgentSettings.graph_max_iterations directly.
        return 2

    def feedback_loop_trigger(self) -> str:
        return self._data["feedback_loop"]["trigger_condition"]

    @property
    def score_cap(self) -> int:
        return self._data["score_cap"]

    @property
    def score_floor(self) -> int:
        return self._data["score_floor"]


class SourceTrustCatalog:
    """Wraps the full source_catalog.json: trust_tiers, sources, and domain_trust."""

    def __init__(self, data: dict):
        self._data = data
        self._domain_trust = data["domain_trust"]
        self._sources = data.get("sources", {})
        self._trust_tiers = data.get("trust_tiers", {})
        self._sorted_domains: list[tuple[str, int]] | None = None

    def _build_sorted(self) -> list[tuple[str, int]]:
        if self._sorted_domains is None:
            self._sorted_domains = sorted(
                [(d, info["tier"]) for d, info in self._domain_trust["domains"].items()],
                key=lambda x: len(x[0]),
                reverse=True,
            )
        return self._sorted_domains

    def domain_tier(self, domain: str) -> int:
        domain = domain.lower().removeprefix("www.").rstrip("/")
        try:
            domain = domain.encode("ascii").decode("idna")
        except (UnicodeError, UnicodeDecodeError):
            pass
        for known_domain, tier in self._build_sorted():
            if domain == known_domain or domain.endswith("." + known_domain):
                return tier
        return self._domain_trust["default_tier"]

    @property
    def default_tier(self) -> int:
        return self._domain_trust["default_tier"]

    def source_tier(self, source_id: str) -> int | None:
        """Resolve trust tier for a source. Domain sources resolve via domain_trust;
        others use their explicit tier field."""
        src = self._sources.get(source_id)
        if not src:
            return None
        domain = src.get("domain")
        if domain:
            return self.domain_tier(domain)
        return src.get("tier")

    def source_label(self, source_id: str) -> str:
        return self._sources[source_id]["label"]

    def source(self, source_id: str) -> dict | None:
        return self._sources.get(source_id)

    def trust_tier_config(self, tier: int | str) -> dict:
        return self._trust_tiers[str(tier)]

    def entity_multiplier(self, tier: int | str) -> float:
        return self._trust_tiers[str(tier)]["entity_multiplier"]

    def global_sources(self, category: str = "") -> list[dict]:
        """Return global sources, optionally filtered by category."""
        if not category:
            return []
        cat_data = self._data.get("global", {}).get(category)
        if not cat_data:
            return []
        return cat_data.get("sources", [])

    def country_sources(self, country: str, category: str = "") -> list[dict]:
        """Return country-specific sources, optionally filtered by category."""
        country_data = self._data.get("countries", {}).get(country.upper(), {})
        if not category:
            return []
        cat_data = country_data.get(category)
        if not cat_data:
            return []
        return cat_data.get("sources", [])

    def country_tips(self, country: str, category: str = "") -> str | None:
        """Return general_tips for a country/category combo."""
        country_data = self._data.get("countries", {}).get(country.upper(), {})
        cat_data = country_data.get(category) if category else None
        return cat_data.get("general_tips") if cat_data else None

    def country_certifications(self, country: str, category: str = "") -> list[str] | None:
        """Return certifications for a country/category combo."""
        country_data = self._data.get("countries", {}).get(country.upper(), {})
        cat_data = country_data.get(category) if category else None
        certs = cat_data.get("certifications") if cat_data else None
        return certs if certs else None

    def available_categories(self, country: str = "") -> list[tuple[str, int]]:
        """Return available categories with source counts (global + country merged)."""
        merged: dict[str, int] = {}
        for cat, data in self._data.get("global", {}).items():
            merged[cat] = len(data.get("sources", []))
        if country:
            for cat, data in self._data.get("countries", {}).get(country.upper(), {}).items():
                if isinstance(data, dict) and "sources" in data:
                    count = len(data.get("sources", []))
                    merged[cat] = merged.get(cat, 0) + count
        return list(merged.items())


# ---------------------------------------------------------------------------
# Reference data accessor classes
# ---------------------------------------------------------------------------


class EpiIndex:
    def __init__(self, data: dict):
        self._data = data

    def score(self, iso2: str) -> float | None:
        return self._data["scores"].get(iso2.upper())

    @property
    def year(self) -> int:
        return self._data["year"]


class ItucIndex:
    def __init__(self, data: dict):
        self._data = data

    def rating(self, iso2: str) -> int | float | str | None:
        return self._data["ratings"].get(iso2.upper())

    @property
    def year(self) -> int:
        return self._data["year"]


class GsiIndex:
    def __init__(self, data: dict):
        self._data = data

    def country(self, iso2: str) -> dict | None:
        return self._data["countries"].get(iso2.upper())

    def prevalence(self, iso2: str) -> float | None:
        c = self.country(iso2)
        return c.get("prevalence_per_1000") if c else None

    def vulnerability(self, iso2: str) -> float | None:
        c = self.country(iso2)
        return c.get("vulnerability_total") if c else None

    @property
    def year(self) -> int:
        return self._data["year"]


class TipIndex:
    def __init__(self, data: dict):
        self._data = data

    def tier(self, iso2: str) -> str | None:
        return self._data["tiers"].get(iso2.upper())

    @property
    def year(self) -> int:
        return self._data["year"]


class CpiData:
    def __init__(self, data: list[dict]):
        self._records = data
        self._by_iso3: dict[str, list[dict]] | None = None

    def _build_index(self) -> dict[str, list[dict]]:
        if self._by_iso3 is None:
            self._by_iso3: dict[str, list[dict]] = {}
            for r in self._records:
                iso3 = r.get("iso3", "")
                self._by_iso3.setdefault(iso3, []).append(r)
            for records in self._by_iso3.values():
                records.sort(key=lambda x: x.get("year", 0), reverse=True)
        return self._by_iso3

    def latest(self, iso3: str) -> dict | None:
        records = self._build_index().get(iso3.upper(), [])
        return records[0] if records else None

    def by_year(self, iso3: str, year: int) -> dict | None:
        for r in self._build_index().get(iso3.upper(), []):
            if r.get("year") == year:
                return r
        return None

    @property
    def all_records(self) -> list[dict]:
        return self._records


class WgiIndex:
    def __init__(self, data: dict):
        self._data = data

    def country(self, iso2: str) -> dict | None:
        return self._data.get(iso2.upper())

    def wgi_avg(self, iso2: str) -> float | None:
        c = self.country(iso2)
        return c.get("wgi_avg") if c else None

    def latest_values(self, iso2: str) -> dict[str, float] | None:
        c = self.country(iso2)
        if c is None:
            return None
        latest_year = str(c.get("latest_year", ""))
        result: dict[str, float] = {}
        for indicator_name, yearly_values in c.get("indicators", {}).items():
            val = yearly_values.get(latest_year)
            if val is not None:
                result[indicator_name] = val
        return result if result else None


class ChildLaborIndex:
    def __init__(self, data: dict):
        self._data = data

    def country(self, iso2: str) -> dict | None:
        return self._data.get(iso2.upper())

    def rate(self, iso2: str) -> float | None:
        c = self.country(iso2)
        return c.get("rate") if c else None

    def latest_year(self, iso2: str) -> int | None:
        c = self.country(iso2)
        return c.get("latest_year") if c else None


class UflpaData:
    def __init__(self, data: list[dict]):
        self._data = data

    def entities(self) -> list[dict]:
        return self._data

    def names(self) -> list[tuple[str, dict]]:
        result: list[tuple[str, dict]] = []
        for entity in self._data:
            result.append((entity["name"], entity))
            for alias in entity.get("aliases", []):
                result.append((alias, entity))
        return result


class IlabData:
    def __init__(self, data: dict):
        self._data = data
        self._by_country: dict[str, list[dict]] | None = None

    def _build_index(self) -> dict[str, list[dict]]:
        if self._by_country is None:
            self._by_country: dict[str, list[dict]] = {}
            for g in self._data["goods"]:
                key = g["country"].lower()
                self._by_country.setdefault(key, []).append(g)
        return self._by_country

    def search(self, country: str) -> list[dict]:
        return self._build_index().get(country.lower(), [])

    def has_match(self, country: str) -> bool:
        return len(self.search(country)) > 0

    @property
    def source(self) -> str:
        return self._data.get("source", "")


class ModernSlaveryUkData:
    def __init__(self, records: list[dict]):
        self._records = records

    @property
    def all_records(self) -> list[dict]:
        return self._records

    @property
    def count(self) -> int:
        return len(self._records)
