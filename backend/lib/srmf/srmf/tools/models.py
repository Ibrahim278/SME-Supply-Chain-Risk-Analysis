"""Input, output, and helper models for all tools."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


# ---------------------------------------------------------------------------
# Constrained types for FindingRecord
# ---------------------------------------------------------------------------

SourceId = Literal[
    # Identity & registry
    "gleif", "opencorporates", "opensanctions",
    # Web research (all web-sourced findings use "web" regardless of search vs scrape)
    "web",
    # Country indices
    "cpi", "country_indices", "worldbank_esg", "epi", "ituc", "gsi", "tip",
    # Forced labor / supply chain
    "ilab", "uflpa", "uflpa_curated",
    # Modern slavery (per-registry)
    "modern_slavery", "modern_slavery_uk", "modern_slavery_au", "modern_slavery_ca",
    # Sanctions files (XML)
    "sanctions_files", "ofac_xml", "un_xml", "eu_xml", "uk_xml",
]

SourceType = Literal["api", "curated", "web_search", "web_scrape", "registry_check"]

SourceTier = Literal[1, 2, 3, 4]

FindingStatus = Literal["confirmed", "alleged", "negative", "needs_review"]


# ---------------------------------------------------------------------------
# Shared helper / nested models
# ---------------------------------------------------------------------------


class FindingRecord(BaseModel):
    """Canonical finding record — used by save_finding / get_findings."""

    model_config = ConfigDict(extra="forbid")

    finding_id: str
    source_id: SourceId
    source_url: str | None = None
    source_domain: str | None = None
    source_tier: SourceTier
    source_type: SourceType
    theme_tags: list[str]
    indicator_ids: list[str] = []
    category: str
    summary: str
    raw_data: dict[str, Any] = {}  # TODO: type per source_id
    confidence: float
    timestamp: str
    status: FindingStatus


class PersonRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    role: str
    screened: bool = False
    pep_hit: bool = False
    sanctions_hit: bool = False
    interpol_hit: bool = False
    source_refs: list[str] = []

    @field_validator("source_refs", mode="before")
    @classmethod
    def _coerce_source_refs(cls, v: Any) -> list[str]:
        """LLMs often emit a bare string instead of a single-element list."""
        if isinstance(v, str):
            return [v]
        return v


class GleifAddress(BaseModel):
    model_config = ConfigDict(extra="forbid")

    country: str = ""
    city: str = ""


class OpenSanctionsMatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    opensanctions_id: str
    name: str
    score: float
    score_basis: list[str] = []
    datasets: list[str] = []
    topics: list[str] = []


# DEPRECATED: use ScreenEntityMatch and ScreenEntityData instead
class ScreeningMatch(BaseModel):
    """Normalized screening match with policy-based match_status classification."""

    model_config = ConfigDict(extra="forbid")

    opensanctions_id: str
    name: str
    score: float
    score_basis: list[str] = []
    match_status: str  # "confirmed" | "needs_review"
    topics: list[str] = []
    datasets: list[str] = []


# DEPRECATED: use ScreenEntityMatch and ScreenEntityData instead
class ScreeningResult(BaseModel):
    """Aggregated screening outcome from OpenSanctions matches."""

    model_config = ConfigDict(extra="forbid")

    matches: list[ScreeningMatch] = []
    confirmed_count: int = 0
    review_count: int = 0
    needs_human_review: bool = False


class SanctionsMatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    list_name: str
    matched_name: str
    match_type: str  # exact | fuzzy
    score: float = 0.0


class OcMatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    company_number: str
    jurisdiction: str


class CountryIndexEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    value: float | str | None = None
    year: int | None = None


class MatchedGood(BaseModel):
    model_config = ConfigDict(extra="forbid")

    good: str
    child_labor: bool
    forced_labor: bool


class ModernSlaveryHit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    found: bool
    matched_name: str | None = None
    match_score: int | None = None
    statement_url: str | None = None
    year: int | None = None
    quality_indicators: dict[str, bool] | None = None
    match_status: str | None = None  # "confirmed" (score>=90), "needs_review" (80-89)
    registry: str | None = None  # "uk", "au", "ca"
    error: str | None = None  # error message for scrape failures


class SearchHit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str
    url: str
    description: str = ""
    source_domain: str = ""
    source_tier: int = 4
    source_tier_label: str = ""


class PageLink(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: str
    anchor_text: str


# ---------------------------------------------------------------------------
# Phase 16: Structure-aware evidence pipeline models
# ---------------------------------------------------------------------------


class SectionRecord(BaseModel):
    """A parsed section from an HTML or markdown page."""

    model_config = ConfigDict(extra="forbid")

    section_id: str  # e.g. "S-01"
    heading_path: list[str] = []  # e.g. ["About Us", "Leadership"]
    heading_text: str | None = None  # immediate heading text
    text: str  # section body text
    char_start: int = 0  # character offset in source
    char_end: int = 0
    source_format: Literal["html", "markdown", "pdf_text"] = "html"
    metadata: dict[str, Any] = {}


class LinkRecord(BaseModel):
    """A link extracted from an HTML or markdown page with surrounding context."""

    model_config = ConfigDict(extra="forbid")

    link_id: str  # e.g. "L-01"
    href: str
    anchor_text: str = ""
    surrounding_text: str = ""
    nearest_heading: str = ""
    heading_path: list[str] = []
    rel: str = ""  # rel attribute value
    is_same_domain: bool | None = None
    source_section_id: str | None = None
    source_format: Literal["html", "markdown"] = "html"


class EvidenceItem(BaseModel):
    """An item of evidence cited from the page."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["section", "link"]
    id: str
    quote: str = ""
    why_used: str = ""


class RelevantLink(BaseModel):
    """A relevant link selected by the extraction LLM."""

    model_config = ConfigDict(extra="forbid")

    link_id: str = ""
    href: str
    anchor_text: str = ""
    why_relevant: str = ""
    evidence: str = ""


class PageMetadata(BaseModel):
    """Metadata about a scraped page."""

    model_config = ConfigDict(extra="forbid")

    url: str
    final_url: str = ""
    title: str = ""
    source_format: Literal["html", "markdown", "pdf_text"] = "html"
    fetched_at: str = ""


class RankedEvidence(BaseModel):
    """Container for ranked evidence selections."""

    model_config = ConfigDict(extra="forbid")

    sections: list[SectionRecord] = []
    links: list[LinkRecord] = []
    section_scores: list[float] = []
    link_scores: list[float] = []
    total_sections_parsed: int = 0
    total_links_parsed: int = 0



class SourceEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: str | None = None
    name: str
    label: str | None = None
    tier: int | None = None
    kind: str | None = None
    url: str | None = None
    tool: str | None = None
    category: str
    notes: str | None = None
    search_pattern: str | None = None
    coverage: dict[str, Any] | None = None


class IndicatorFired(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    points: float
    evaluation: str  # deterministic | judgemental
    description: str = ""
    reasoning: str = ""


class JudgementalIndicator(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    description: str
    points_range: list[float] = []
    relevant_findings: list[str] = []
    scoring_guidance: str = ""


class RedFlagSource(BaseModel):
    model_config = ConfigDict(extra="forbid")

    finding_id: str
    source_id: str
    source_url: str | None = None


class RedFlag(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: int = 0
    trigger: str = ""
    themes: list[str] = []
    evidence: str = ""
    reasoning: str = ""
    fired: bool = True  # default True for backward compat (old format only had triggered flags)
    sources: list[RedFlagSource] = []


class ThemeAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    theme_id: str
    theme_name: str
    score: float
    traffic_light: str  # green | amber | red
    narrative: str


class SourceCitation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: str
    source_label: str = ""  # human-readable name (e.g. "Transparency International CPI")
    source_type: str  # api | curated | web_search | web_scrape
    source_url: str | None = None
    source_domain: str | None = None
    source_tier: int


class ReportJson(BaseModel):
    model_config = ConfigDict(extra="forbid")

    supplier_name: str
    supplier_country: str
    supplier_sector: str
    assessment_date: str
    composite_score: float
    traffic_light: str  # GREEN | AMBER | RED
    confidence_grade: str  # A | B | C
    confidence_reasoning: str = ""
    theme_scores: dict[str, float]
    theme_assessments: list[ThemeAssessment]
    red_flags: list[RedFlag]
    edd_required: bool
    edd_checklist: list[str] = []
    executive_summary: str
    key_gaps: list[str] = []
    sources: list[SourceCitation] = []
    requires_verification: list[dict[str, Any]] = []


# ---------------------------------------------------------------------------
# INPUT MODELS
# ---------------------------------------------------------------------------

# --- Research: identity ---


class GleifLookupInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    country: str  # ISO-2


class OpenSanctionsMatchInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    schema_: str = "LegalEntity"  # LegalEntity | Person
    country: str  # ISO-2


class OpenSanctionsBatchQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    schema_: str = "Person"  # LegalEntity | Person
    country: str  # ISO-2


class OpenSanctionsBatchMatchInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    queries: list[OpenSanctionsBatchQuery]  # up to 20


class OpenCorporatesLookupInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    supplier_name: str
    country_code: str = ""  # ignored — country is set at pipeline level


# --- Research: country / curated ---


class CpiLookupInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    country_iso2: str


class CountryIndicesInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    country_iso2: str


class WorldbankEsgInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    country_iso2: str


# --- Research: forced labor / UFLPA ---


class CheckForcedLaborInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    country: str
    sector: str


class CheckUflpaInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str


# --- Research: modern slavery ---


class CheckModernSlaveryInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    country: str = ""  # ignored — country is set at pipeline level


# --- Research: sanctions ---


class ScreenSanctionsFilesInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    entity_type: str = "Entity"  # "Entity" or "Individual"


# --- Research: screening orchestrator ---


class PersonScreeningRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    role: str  # "director" | "beneficial_owner"
    country: str = ""  # ISO-2, falls back to entity country if empty


class ScreenEntityInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    schema_: str = "LegalEntity"  # "LegalEntity" | "Person"
    country: str = ""  # ISO-2
    persons: list[PersonScreeningRequest] = []  # directors + beneficial owners


# --- Research: web ---


class BrightdataSearchInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str
    engine: str = "google"
    geo_location: str = ""


class SummarizeInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: str
    extraction_goal: str
    embedding_instruction: str = ""
    embedding_query: str = ""


# DEPRECATED: use SummarizeInput instead
SummarizePageInput = SummarizeInput


class SourceCatalogInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    country: str = ""
    category: str = ""
    sector: str = ""


# --- Findings / store ---


class SaveFindingInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    finding: FindingRecord


class GetFindingsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    theme: str = ""
    category: str = ""
    summary_only: bool = False


class GetEntityProfileInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class GetEntityProfileData(BaseModel):
    model_config = ConfigDict(extra="forbid")
    profile: dict[str, Any]
    found: bool


class SaveEntityProfileInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    profile: dict[str, Any]


class SaveIdentifiedPersonInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    person: dict[str, Any]


# --- Screening disposition ---


class ResolveScreeningMatchInput(BaseModel):
    """Agent's explicit disposition of a needs_review screening match."""

    model_config = ConfigDict(extra="forbid")

    opensanctions_id: str
    disposition: Literal["confirmed_subsidiary", "confirmed_same_entity", "rejected", "unresolved"]
    reasoning: str


class ResolveScreeningMatchData(BaseModel):
    model_config = ConfigDict(extra="forbid")

    resolved: bool
    opensanctions_id: str
    disposition: str
    subsidiary_added: bool = False
    finding_updated: bool = False


# --- Framework info ---


class ListThemesInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ThemeInfo(BaseModel):
    model_config = ConfigDict(extra="forbid")
    theme_id: str
    name: str
    weight: float
    data_sources: list[str] = []


class ListThemesData(BaseModel):
    model_config = ConfigDict(extra="forbid")
    themes: list[ThemeInfo]


# --- Scoring ---


class GetScoringRulesInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    theme_id: str


class CalculateThemeScoreInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    theme_id: str
    findings: list[dict[str, Any]]
    entity_profile: dict[str, Any] = {}
    judgement_overrides: dict[str, dict[str, Any]] = {}


class AssessConfidenceInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    failed_sources: list[str] = []


class CheckRedFlagsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # Accept both list[str] (IDs) and list[dict] (full indicator objects)
    # — tool normalizes to IDs in run().
    indicators_fired: dict[str, list[Any]] = {}
    judgement_overrides: dict[int, dict[str, Any]] = {}


class SaveScoringOutcomeInput(BaseModel):
    model_config = ConfigDict(extra="ignore")
    theme_scores: dict[str, float]
    confidence_grade: str
    confidence_reasoning: str = ""
    research_gaps: list[str] = []
    red_flags: list[dict[str, Any]] = []  # TODO: type as list[RedFlag]
    judgement_reasoning: dict[str, dict[str, Any]] = {}


# --- Batch scoring ---


class ScoreAllThemesInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pass  # reads findings from store, scores all themes


class ThemeScoreResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    theme_id: str
    theme_name: str
    score: float
    traffic_light: str
    indicators_fired: list[IndicatorFired] = []
    research_gaps: list[str] = []


class ScoreAllThemesData(BaseModel):
    model_config = ConfigDict(extra="forbid")
    theme_results: list[ThemeScoreResult] = []
    judgment_needed: list[JudgementalIndicator] = []
    theme_scores: dict[str, float] = {}
    next_step: str = ""


class ApplyJudgmentOverridesInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    overrides: dict[str, dict[str, Any]]
    # key: indicator_id, value: {"points": float, "reasoning": str}

    @model_validator(mode="after")
    def _require_non_empty_overrides(self) -> "ApplyJudgmentOverridesInput":
        if not self.overrides:
            raise ValueError(
                "overrides must not be empty. Pass judgement decisions for each "
                "indicator from the judgment_needed list as "
                '{indicator_id: {"points": N, "reasoning": "..."}}. '
                "If no judgment is needed, skip this tool and call "
                "save_scoring_outcome directly."
            )
        for ind_id, decision in self.overrides.items():
            reasoning = decision.get("reasoning", "")
            if not isinstance(reasoning, str) or not reasoning.strip():
                raise ValueError(
                    f"Override for {ind_id} must include non-empty 'reasoning' "
                    f"explaining why you assigned that point value."
                )
        return self


class ApplyJudgmentOverridesData(BaseModel):
    model_config = ConfigDict(extra="forbid")
    theme_scores: dict[str, float] = {}
    theme_results: list[ThemeScoreResult] = []


# --- Narrative ---


class GetScoresInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pass  # reads from store


class SaveReportInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    executive_summary: str
    narratives: dict[str, str]  # {theme_id: narrative_text} — names/scores/traffic lights derived from framework+outcome
    edd_checklist: list[str] = []
    key_gaps: list[str] = []
    assessment_date: str = ""  # YYYY-MM-DD; defaults to today if empty


# ---------------------------------------------------------------------------
# DATA (OUTPUT) MODELS
# ---------------------------------------------------------------------------

# --- Research: identity ---


class GleifCandidate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lei: str
    legal_name: str
    address: GleifAddress | None = None
    status: str | None = None
    parent_lei: str | None = None


class GleifLookupData(BaseModel):
    model_config = ConfigDict(extra="forbid")
    found: bool
    lei: str | None = None
    legal_name: str | None = None
    address: GleifAddress | None = None
    status: str | None = None
    parent_lei: str | None = None
    parent_name: str | None = None
    candidates: list[GleifCandidate] = []
    suggested_followup: str | None = None
    indicator_hints: list[str] = []
    ownership_status: str | None = None  # "disclosed" | "exempt" | "unknown" | "not_applicable"
    ultimate_parent_lei: str | None = None
    ultimate_parent_name: str | None = None
    reporting_exception_reason: str | None = None
    best_match_score: int | None = None  # name similarity score (0-100) of the top GLEIF candidate


class OpenSanctionsMatchData(BaseModel):
    model_config = ConfigDict(extra="forbid")
    matches: list[OpenSanctionsMatch] = []
    total_matches: int = 0


class OpenSanctionsBatchResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    matches: list[OpenSanctionsMatch] = []
    total_matches: int = 0


class OpenSanctionsBatchMatchData(BaseModel):
    model_config = ConfigDict(extra="forbid")
    results: list[OpenSanctionsBatchResult] = []


class OpenCorporatesLookupData(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str
    country_code: str
    matches: list[OcMatch] = []
    hint: str = ""


# --- Research: country / curated ---


class CpiLookupData(BaseModel):
    model_config = ConfigDict(extra="forbid")
    found: bool
    cpi_score: int | None = None
    rank: int | None = None
    year: int | None = None
    country: str | None = None
    suggested_followup: str | None = None
    indicator_hints: list[str] = []


class CountryIndicesData(BaseModel):
    model_config = ConfigDict(extra="forbid")
    epi: CountryIndexEntry | None = None
    ituc: CountryIndexEntry | None = None
    gsi: CountryIndexEntry | None = None
    tip: CountryIndexEntry | None = None
    gsi_govt_response: float | None = None
    suggested_followup: str | None = None
    indicator_hints: list[str] = []


class WorldbankEsgData(BaseModel):
    model_config = ConfigDict(extra="forbid")
    wgi_indicators: dict[str, float] = {}
    wgi_avg: float | None = None
    wgi_year: int | None = None
    wgi_indicator_count: int | None = None
    child_labor_rate: float | None = None
    child_labor_year: int | None = None
    year: int | None = None
    country_name: str | None = None
    suggested_followup: str | None = None
    indicator_hints: list[str] = []


# --- Research: forced labor / UFLPA ---


class CheckForcedLaborData(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ilab_match: bool
    matched_goods: list[MatchedGood] = []
    child_labor: bool = False
    forced_labor: bool = False
    suggested_followup: str | None = None
    indicator_hints: list[str] = []


class CheckUflpaData(BaseModel):
    model_config = ConfigDict(extra="forbid")
    found: bool
    matched_entity: str | None = None
    score: int | None = None
    basis: str | None = None
    suggested_followup: str | None = None
    indicator_hints: list[str] = []
    match_status: str | None = None  # "confirmed" (score>=90) | "needs_review" (80-89)


# --- Research: modern slavery ---


class CheckModernSlaveryData(BaseModel):
    model_config = ConfigDict(extra="forbid")
    uk: ModernSlaveryHit | None = None
    au: ModernSlaveryHit | None = None
    ca: ModernSlaveryHit | None = None
    any_statement_found: bool = False
    match_status: str | None = None  # "not_applicable" when country not in GB/AU/CA
    suggested_followup: str | None = None
    indicator_hints: list[str] = []


# --- Research: sanctions ---


class ScreenSanctionsFilesData(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ofac: list[SanctionsMatch] = []
    un: list[SanctionsMatch] = []
    eu: list[SanctionsMatch] = []
    uk: list[SanctionsMatch] = []
    any_match: bool = False


# --- Research: screening orchestrator ---


class ScreenEntityMatch(BaseModel):
    """Single screening match with indicator routing applied."""

    model_config = ConfigDict(extra="forbid")

    source_entity_id: str  # ID in the source system (OpenSanctions ID, XML FixedRef, etc.)
    matched_name: str
    query_name: str  # the name that was screened
    score: float  # 0-100 scale
    indicator: str  # framework indicator ID (T2_SANCTIONS, T2_BIS, T2_MDB, T1_PEP_HIT, etc.)
    match_quality: str  # "confirmed" | "needs_review"
    source_id: str  # "opensanctions" | "ofac_xml" | "un_xml" | "eu_xml" | "uk_xml"
    datasets: list[str] = []
    role: str = ""  # "director" | "beneficial_owner" | "" for primary entity


class ScreenEntitySummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    any_sanctions_hit: bool = False  # True if ANY sanctions match exists (confirmed OR needs_review)
    any_sanctions_confirmed: bool = False  # True only if a confirmed sanctions match exists
    confirmed_count: int = 0
    review_count: int = 0
    pep_hit: bool = False
    interpol_hit: bool = False
    persons_screened: int = 0
    persons_failed: int = 0


class ScreenEntityData(BaseModel):
    model_config = ConfigDict(extra="forbid")

    matches: list[ScreenEntityMatch] = []
    summary: ScreenEntitySummary = ScreenEntitySummary()
    failed_sources: list[str] = []
    source_used: str = ""  # "opensanctions" | "xml_fallback"


# --- Research: web ---


class BrightdataSearchData(BaseModel):
    model_config = ConfigDict(extra="forbid")
    results: list[SearchHit] = []


class SummarizeData(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: str
    summary: str
    links: list[PageLink] = []  # DEPRECATED: use relevant_links instead (D-23)
    source_domain: str = ""
    source_tier: int = 4
    source_tier_label: str = ""
    failed_sources: list[str] = []
    # --- Structured evidence fields (Phase 16) ---
    evidence_used: list[EvidenceItem] = []
    relevant_links: list[RelevantLink] = []
    answers: dict[str, Any] = {}
    gaps: list[str] = []
    extraction_confidence: Literal["low", "medium", "high"] = "low"


# DEPRECATED: use SummarizeData instead
SummarizePageData = SummarizeData


class CategoryInfo(BaseModel):
    model_config = ConfigDict(extra="forbid")
    category: str
    source_count: int


class SourceCatalogData(BaseModel):
    model_config = ConfigDict(extra="forbid")
    global_sources: list[SourceEntry] = []
    country_sources: list[SourceEntry] = []
    general_tips: str | None = None
    certifications: list[str] | None = None
    available_categories: list[CategoryInfo] | None = None


# --- Batch models ---


class BrightdataBatchSearchInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    queries: list[str]  # up to 10
    engine: str = "google"
    geo_location: str = ""


class BatchSearchResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str
    results: list[SearchHit] = []


class BrightdataBatchSearchData(BaseModel):
    model_config = ConfigDict(extra="forbid")
    batch_results: list[BatchSearchResult] = []


class SummarizeBatchItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: str
    extraction_goal: str
    embedding_instruction: str = ""
    embedding_query: str = ""


class SummarizeBatchInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[SummarizeBatchItem] = Field(max_length=5)


class SummarizeBatchData(BaseModel):
    model_config = ConfigDict(extra="forbid")
    results: list[SummarizeData] = []
    failed_urls: list[str] = []


# --- Findings / store ---


class SaveFindingData(BaseModel):
    model_config = ConfigDict(extra="forbid")
    saved: bool
    finding_id: str


class GetFindingsData(BaseModel):
    model_config = ConfigDict(extra="forbid")
    findings: list[dict[str, Any]]  # TODO: type as list[FindingRecord]


class SaveEntityProfileData(BaseModel):
    model_config = ConfigDict(extra="forbid")
    saved: bool


class SaveIdentifiedPersonData(BaseModel):
    model_config = ConfigDict(extra="forbid")
    saved: bool
    key: str


# --- Scoring ---


class GetScoringRulesData(BaseModel):
    model_config = ConfigDict(extra="forbid")
    theme_id: str
    theme_name: str
    weight: float
    indicators: list[dict[str, Any]]  # TODO: type by scoring type


class CalculateThemeScoreData(BaseModel):
    model_config = ConfigDict(extra="forbid")
    score: float
    indicators_fired: list[IndicatorFired] = []
    needs_judgment: list[JudgementalIndicator] = []
    traffic_light: str = ""
    research_gaps: list[str] = []


class AssessConfidenceData(BaseModel):
    model_config = ConfigDict(extra="forbid")
    grade: str  # A | B | C
    total_sources: int
    tier1_2_sources: int
    failed_sources: list[str] = []
    reasoning: str = ""


class CheckRedFlagsData(BaseModel):
    model_config = ConfigDict(extra="forbid")
    red_flags: list[RedFlag] = []
    total_triggered: int = 0
    needs_judgment: list[dict[str, Any]] = []


class SaveScoringOutcomeData(BaseModel):
    model_config = ConfigDict(extra="forbid")
    saved: bool
    composite_score: float
    theme_scores: dict[str, float]


# --- Narrative ---


class GetScoresData(BaseModel):
    model_config = ConfigDict(extra="forbid")
    theme_scores: dict[str, float]
    composite_score: float
    confidence_grade: str
    confidence_reasoning: str = ""
    red_flags: list[RedFlag] = []
    judgement_reasoning: dict[str, dict[str, Any]] = {}
    indicators_fired: dict[str, list[dict[str, Any]]] = {}
    research_gaps: list[str] = []


class SaveReportData(BaseModel):
    model_config = ConfigDict(extra="forbid")
    markdown: str
    json_report: ReportJson


class SanctionsAlertInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # No fields required -- reads everything from store


class SanctionsAlertData(BaseModel):
    model_config = ConfigDict(extra="forbid")
    markdown: str
    json_data: dict
