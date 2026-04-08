from __future__ import annotations

import logging

from srmf.interfaces import AssessmentStore
from srmf.snapshots import AssessmentConfigSnapshot
from srmf.models import SourceTrustCatalog
from srmf.tools.base import ToolBase, ToolResult
from srmf.tools.models import (
    FindingRecord,
    GetEntityProfileData,
    GetEntityProfileInput,
    GetFindingsData,
    GetFindingsInput,
    ListThemesData,
    ListThemesInput,
    SaveEntityProfileData,
    SaveEntityProfileInput,
    SaveFindingData,
    SaveFindingInput,
    SaveIdentifiedPersonData,
    SaveIdentifiedPersonInput,
    ThemeInfo,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Deterministic source_id -> indicator_ids mapping
# ---------------------------------------------------------------------------
# Keys with callable values receive (finding) and return list[str].
# Keys with list values are used directly.

_RAW_KEY_INDICATORS: dict[str, list[tuple[str, str]]] = {
    # (raw_data_key, indicator_id) -- presence of key triggers mapping
    "worldbank_esg": [
        ("wgi_avg", "T5_WGI_LOW"),
        ("child_labor_rate", "T6_CHILD_LABOR"),
    ],
}

_SIMPLE_MAPPINGS: dict[str, list[str]] = {
    "cpi": ["T5_CPI_INVERT", "T6_CPI"],
    "epi": ["T4_LOW_EPI"],
    "ilab": ["T3_ILAB_HIT", "T6_ILAB_PAIR"],
    "uflpa": ["T3_UFLPA"],
    "tip": ["T3_TIP"],
    "ituc": ["T6_ITUC"],
    "gsi": ["T6_GSI"],
}


def _map_gleif(finding: FindingRecord) -> list[str]:
    status = finding.status
    raw = finding.raw_data
    if raw.get("lei") or status == "confirmed":
        return ["T1_CLEAR"]
    if status == "negative":
        return ["T1_NO_LEI"]
    return []


def _map_opencorporates(finding: FindingRecord) -> list[str]:
    if finding.status == "negative":
        return ["T1_NO_REGISTRY"]
    return ["T1_CLEAR"]


_DATASET_INDICATOR_MAP: dict[str, str] = {
    "us_ofac_sdn": "T2_SANCTIONS",
    "un_sc_sanctions": "T2_SANCTIONS",
    "eu_fsf": "T2_SANCTIONS",
    "gb_fcdo_sanctions": "T2_SANCTIONS",
    "us_bis_denied": "T2_BIS",
    "us_trade_csl": "T2_BIS",
    "worldbank_debarred": "T2_MDB",
    "us_sam_exclusions": "T2_MDB",
    "interpol_red_notices": "T1_INTERPOL",
    "us_dhs_uflpa": "T3_UFLPA",
    "us_cbp_forced_labor": "T3_UFLPA",
}


def _map_opensanctions(finding: FindingRecord) -> list[str]:
    ids: list[str] = []

    # Category-based baseline indicators
    cat = finding.category
    if cat in ("sanctions", "watchlist"):
        if finding.status == "confirmed":
            ids.append("T2_FUZZY_HIGH")
        else:
            ids.append("T2_FUZZY_PARTIAL")
    elif cat == "pep":
        ids.append("T1_PEP_HIT")
    elif cat == "interpol":
        ids.append("T1_INTERPOL")

    # Dataset-specific indicators from raw_data
    datasets = finding.raw_data.get("datasets", [])
    for ds in datasets:
        indicator = _DATASET_INDICATOR_MAP.get(ds)
        if indicator and indicator not in ids:
            ids.append(indicator)
        # Wildcard PEP match
        if ds.endswith("_peps") and "T1_PEP_HIT" not in ids:
            ids.append("T1_PEP_HIT")

    return ids


def _map_sanctions_files(finding: FindingRecord) -> list[str]:
    source = finding.source_id
    if "ofac" in source or "un" in source or "eu" in source or "uk" in source:
        if finding.status == "confirmed":
            return ["T2_EXACT_MATCH"]
        return ["T2_FUZZY_HIGH"]
    return []


def _map_modern_slavery(finding: FindingRecord) -> list[str]:
    if finding.status == "negative":
        return ["T7_NO_STATEMENT"]
    return ["T7_FULL_DISCLOSURE"]


def _map_raw_key_source(finding: FindingRecord, mappings: list[tuple[str, str]]) -> list[str]:
    ids: list[str] = []
    for raw_key, indicator_id in mappings:
        if raw_key in finding.raw_data and finding.raw_data[raw_key] is not None:
            ids.append(indicator_id)
    return ids


def auto_map_indicators(finding: FindingRecord) -> FindingRecord:
    """Auto-populate indicator_ids for structured sources when empty.

    Never overwrites LLM-provided indicator_ids — except for OpenSanctions,
    where pre_compute sets a topic-based indicator (e.g. T2_FUZZY_PARTIAL)
    but dataset-specific indicators (T3_UFLPA, T1_INTERPOL, etc.) still
    need to be appended.
    """
    # OpenSanctions: always check datasets to extend pre-set topic indicators
    if finding.source_id == "opensanctions":
        extra = _map_opensanctions(finding)
        for ind in extra:
            if ind not in finding.indicator_ids:
                finding.indicator_ids.append(ind)
        if extra:
            logger.debug(
                "Extended opensanctions -> %s for finding %s",
                finding.indicator_ids, finding.finding_id,
            )
        return finding

    if finding.indicator_ids:
        return finding

    source = finding.source_id
    ids: list[str] = []

    # Simple 1:1 mappings
    if source in _SIMPLE_MAPPINGS:
        ids = list(_SIMPLE_MAPPINGS[source])

    # Raw-data-key-dependent mappings
    elif source in _RAW_KEY_INDICATORS:
        ids = _map_raw_key_source(finding, _RAW_KEY_INDICATORS[source])

    # Source-specific logic
    elif source == "gleif":
        ids = _map_gleif(finding)
    elif source == "opencorporates":
        ids = _map_opencorporates(finding)
    elif source in ("ofac_xml", "un_xml", "eu_xml", "uk_xml"):
        ids = _map_sanctions_files(finding)
    elif source.startswith("modern_slavery"):
        ids = _map_modern_slavery(finding)

    if ids:
        finding.indicator_ids = ids
        logger.debug("Auto-mapped %s -> %s for finding %s", source, ids, finding.finding_id)

    return finding


# ---------------------------------------------------------------------------
# Finding factory -- shared builder for deterministic pre-persist
# ---------------------------------------------------------------------------
_SOURCE_TYPE_BY_KIND: dict[str, str] = {
    "local_snapshot": "curated",
    "domain_source": "api",
    "aggregate": "api",
}


def derive_theme_tags(indicator_ids: list[str]) -> list[str]:
    """Derive theme tags from indicator IDs (e.g., T5_CPI_INVERT -> T5)."""
    return sorted({iid.split("_", 1)[0] for iid in indicator_ids})


def _resolve_source_metadata_from_catalog(
    catalog: SourceTrustCatalog, source_id: str,
) -> tuple[int, str]:
    """Resolve (source_tier, source_type) from SourceTrustCatalog."""
    source = catalog.source(source_id)
    if source is None:
        raise ValueError(f"Unknown source_id in source catalog: {source_id}")

    tier = catalog.source_tier(source_id)
    if tier is None:
        raise ValueError(f"Could not resolve source tier for: {source_id}")

    kind = source.get("kind")
    source_type = _SOURCE_TYPE_BY_KIND.get(kind)
    if source_type is None:
        raise ValueError(
            f"Unsupported source kind for FindingRecord.source_type: "
            f"{source_id} kind={kind}"
        )

    return tier, source_type


async def build_finding_record(
    *,
    catalog: SourceTrustCatalog,
    finding_id: str,
    source_id: str,
    category: str,
    summary: str,
    raw_data: dict,
    timestamp: str,
    status: str = "confirmed",
    confidence: float = 1.0,
    source_url: str | None = None,
    source_domain: str | None = None,
    indicator_ids: list[str] | None = None,
    theme_tags: list[str] | None = None,
) -> FindingRecord:
    """Build a validated FindingRecord with catalog-resolved metadata and auto-mapped indicators."""
    source_tier, source_type = _resolve_source_metadata_from_catalog(catalog, source_id)

    finding = FindingRecord(
        finding_id=finding_id,
        source_id=source_id,
        source_url=source_url,
        source_domain=source_domain,
        source_tier=source_tier,
        source_type=source_type,
        theme_tags=theme_tags or [],
        indicator_ids=indicator_ids or [],
        category=category,
        summary=summary,
        raw_data=raw_data,
        confidence=confidence,
        timestamp=timestamp,
        status=status,
    )

    finding = auto_map_indicators(finding)

    if not finding.theme_tags:
        finding.theme_tags = derive_theme_tags(finding.indicator_ids)

    return finding


class SaveFindingTool(ToolBase[SaveFindingInput, SaveFindingData]):
    input_model = SaveFindingInput
    source_id = "store"
    name = "save_finding"
    description = "Save a research finding to the store. Deduplicates by deterministic ID."

    def __init__(self, config: AssessmentConfigSnapshot, store: AssessmentStore) -> None:
        self._config = config
        self._store = store

    async def run(self, inp: SaveFindingInput) -> ToolResult[SaveFindingData]:
        finding = FindingRecord.model_validate(inp.finding)

        # Validate theme_tags against the risk framework
        if finding.theme_tags:
            rf = self._config.risk_framework
            valid_ids = set(rf.theme_ids())
            invalid = [t for t in finding.theme_tags if t not in valid_ids]
            if invalid:
                return self.failure(
                    f"Invalid theme_tags: {invalid}. "
                    f"Valid theme IDs: {sorted(valid_ids)}"
                )

        finding = auto_map_indicators(finding)
        await self._store.persist(
            "findings", finding.finding_id, finding.model_dump(mode="json")
        )
        return self.success(SaveFindingData(saved=True, finding_id=finding.finding_id))


_SUMMARY_KEYS = frozenset({
    "finding_id", "source_id", "source_tier", "source_type",
    "theme_tags", "indicator_ids", "category", "summary",
    "confidence", "timestamp", "status",
})


def _strip_raw_data(finding: dict) -> dict:
    """Return a finding dict with only summary-level keys (no raw_data)."""
    return {k: v for k, v in finding.items() if k in _SUMMARY_KEYS}


class GetFindingsTool(ToolBase[GetFindingsInput, GetFindingsData]):
    input_model = GetFindingsInput
    source_id = "store"
    name = "get_findings"
    description = (
        "Get findings from the store, optionally filtered by theme or category. "
        "Set summary_only=true to omit raw_data (smaller payload for report generation)."
    )

    def __init__(self, store: AssessmentStore) -> None:
        self._store = store

    async def run(self, inp: GetFindingsInput) -> ToolResult[GetFindingsData]:
        all_findings = list((await self._store.fetch_all("findings")).values())
        result = all_findings
        if inp.theme:
            result = [
                f for f in result if inp.theme in f.get("theme_tags", [])
            ]
        if inp.category:
            result = [
                f for f in result if f.get("category") == inp.category
            ]
        if inp.summary_only:
            result = [_strip_raw_data(f) for f in result]
        return self.success(GetFindingsData(findings=result))


class ListThemesTool(ToolBase[ListThemesInput, ListThemesData]):
    input_model = ListThemesInput
    source_id = "store"
    name = "list_themes"
    description = (
        "List all risk themes with their IDs (T1-T7), names, weights, and data sources. "
        "Use theme IDs when saving findings or filtering by theme."
    )

    def __init__(self, config: AssessmentConfigSnapshot) -> None:
        self._config = config

    async def run(self, inp: ListThemesInput) -> ToolResult[ListThemesData]:
        rf = self._config.risk_framework
        themes = [
            ThemeInfo(
                theme_id=tid,
                name=rf.theme_name(tid),
                weight=rf.theme_weight(tid),
                data_sources=rf.theme_data_sources(tid),
            )
            for tid in rf.theme_ids()
        ]
        return self.success(ListThemesData(themes=themes))


class SaveEntityProfileTool(ToolBase[SaveEntityProfileInput, SaveEntityProfileData]):
    input_model = SaveEntityProfileInput
    source_id = "store"
    name = "save_entity_profile"
    description = "Save or update the entity profile (legal name, LEI, directors, BOs)."

    def __init__(self, store: AssessmentStore) -> None:
        self._store = store

    async def run(self, inp: SaveEntityProfileInput) -> ToolResult[SaveEntityProfileData]:
        await self._store.save_entity_profile(inp.profile)
        return self.success(SaveEntityProfileData(saved=True))


class GetEntityProfileTool(ToolBase[GetEntityProfileInput, GetEntityProfileData]):
    input_model = GetEntityProfileInput
    source_id = "store"
    name = "get_entity_profile"
    description = (
        "Get the entity profile from the store (legal name, LEI, directors, "
        "beneficial owners, corporate structure). Returns found=false if no "
        "profile has been saved yet."
    )

    def __init__(self, store: AssessmentStore) -> None:
        self._store = store

    async def run(self, inp: GetEntityProfileInput) -> ToolResult[GetEntityProfileData]:
        profile = await self._store.entity_profile()
        if profile is None:
            return self.success(GetEntityProfileData(profile={}, found=False))
        return self.success(GetEntityProfileData(profile=profile, found=True))


class SaveIdentifiedPersonTool(ToolBase[SaveIdentifiedPersonInput, SaveIdentifiedPersonData]):
    input_model = SaveIdentifiedPersonInput
    source_id = "store"
    name = "save_identified_person"
    description = "Save an identified person (director, beneficial owner) for screening."

    def __init__(self, store: AssessmentStore) -> None:
        self._store = store

    async def run(self, inp: SaveIdentifiedPersonInput) -> ToolResult[SaveIdentifiedPersonData]:
        name = inp.person.get("name", "unknown")
        role = inp.person.get("role", "unknown")
        key = f"{name}_{role}".lower().replace(" ", "_")
        await self._store.persist("identified_persons", key, inp.person)
        return self.success(SaveIdentifiedPersonData(saved=True, key=key))
