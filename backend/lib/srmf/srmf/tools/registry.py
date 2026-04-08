"""DI wiring layer -- imports all tool classes and builds toolsets for LangGraph."""
from __future__ import annotations

from dataclasses import dataclass

from srmf.settings import SrmfSettings
from srmf.tools.base import make_tool
from srmf.tools.deps import ToolDeps
from srmf.tools.gleif import GleifLookupTool
from srmf.tools.opensanctions import OpenSanctionsBatchMatchTool, OpenSanctionsMatchTool
from srmf.tools.opencorporates import OpenCorporatesLookupTool
from srmf.tools.cpi import CpiLookupTool
from srmf.tools.country_indices import CountryIndicesTool, WorldbankEsgTool
from srmf.tools.forced_labor import CheckForcedLaborTool, CheckUflpaTool
from srmf.tools.modern_slavery import CheckModernSlaveryTool
from srmf.tools.sanctions_files import ScreenSanctionsFilesTool
from srmf.tools.brightdata import BrightdataSearchTool, BrightdataBatchSearchTool
from srmf.tools.summarize import SummarizeTool, SummarizeBatchTool
from srmf.tools.source_catalog import SourceCatalogTool
from srmf.tools.findings import (
    SaveFindingTool,
    GetFindingsTool,
    GetEntityProfileTool,
    ListThemesTool,
    SaveEntityProfileTool,
    SaveIdentifiedPersonTool,
)
from srmf.tools.screening_disposition import ResolveScreeningMatchTool
from srmf.tools.scoring import (
    GetScoringRulesTool,
    CalculateThemeScoreTool,
    AssessConfidenceTool,
    CheckRedFlagsTool,
    SaveScoringOutcomeTool,
    GetScoresTool,
    ScoreAllThemesTool,
    ApplyJudgmentOverridesTool,
)
from srmf.tools.report import SaveReportTool, RenderSanctionsAlertTool

__all__ = [
    "GleifLookupTool",
    "OpenSanctionsMatchTool",
    "OpenCorporatesLookupTool",
    "CpiLookupTool",
    "CountryIndicesTool",
    "WorldbankEsgTool",
    "CheckForcedLaborTool",
    "CheckUflpaTool",
    "CheckModernSlaveryTool",
    "ScreenSanctionsFilesTool",
    "BrightdataSearchTool",
    "BrightdataBatchSearchTool",
    "SummarizeTool",
    "SummarizeBatchTool",
    "SourceCatalogTool",
    "SaveFindingTool",
    "GetFindingsTool",
    "GetEntityProfileTool",
    "ListThemesTool",
    "SaveEntityProfileTool",
    "SaveIdentifiedPersonTool",
    "GetScoringRulesTool",
    "CalculateThemeScoreTool",
    "AssessConfidenceTool",
    "CheckRedFlagsTool",
    "SaveScoringOutcomeTool",
    "GetScoresTool",
    "SaveReportTool",
    "RenderSanctionsAlertTool",
    "Toolsets",
    "build_toolsets",
]


@dataclass(frozen=True)
class Toolsets:
    identity: list
    adverse_media: list
    disclosure: list
    gap_filler: list
    scoring: list
    narrative: list
    research: list  # backward-compat alias (points to identity tools)


def build_toolsets(deps: ToolDeps, *, settings: SrmfSettings | None = None) -> Toolsets:
    """Build all tool instances and wrap them for LangGraph. Call once per run/request."""
    # Extract typed deps for migrated tools
    config = deps.run_context.config_snapshot
    assessment_store = deps.assessment_store
    client = deps.http_client

    # Resolve settings from deps or parameter (deps.settings takes priority)
    effective_settings = deps.settings or settings

    # Configure module-level settings for scrape
    # (brightdata_mcp now uses set_client() from CLI wiring)
    if effective_settings is not None:
        from srmf.tools import scrape
        scrape.configure(effective_settings)

    # Extract settings-derived values for tool construction
    match_url = effective_settings.services.opensanctions_match_url if effective_settings else ""
    data_dir = effective_settings.paths.data_dir if effective_settings else None

    # Resolve entity resolution config from frozen snapshot when available
    _er_config = None
    _er_cfg_dict = getattr(
        getattr(deps.run_context, "config_snapshot", None),
        "entity_resolution_config", None,
    )
    if _er_cfg_dict:
        try:
            from srmf.tools.entity_config import EntityResolutionConfig
            _er_config = EntityResolutionConfig(**_er_cfg_dict)
        except Exception:
            pass  # fall back to disk load inside each tool

    # Research tools
    gleif_lookup = make_tool(GleifLookupTool(client=client, er_config=_er_config))
    opensanctions_match = make_tool(OpenSanctionsMatchTool(client=client, match_url=match_url, er_config=_er_config))
    opensanctions_batch_match = make_tool(OpenSanctionsBatchMatchTool(client=client, match_url=match_url, er_config=_er_config))
    opencorporates_lookup = make_tool(OpenCorporatesLookupTool(client=client, country_code=deps.supplier_country, er_config=_er_config))
    # Reference data tools (migrated in Plan 2 to ReferenceDataProvider)
    ref_data_provider = deps.reference_data_provider
    cpi_lookup = make_tool(CpiLookupTool(ref_data=ref_data_provider))
    country_indices = make_tool(CountryIndicesTool(ref_data=ref_data_provider))
    worldbank_esg = make_tool(WorldbankEsgTool(ref_data=ref_data_provider))
    check_forced_labor = make_tool(CheckForcedLaborTool(ref_data=ref_data_provider))
    check_uflpa = make_tool(CheckUflpaTool(ref_data=ref_data_provider))
    _modern_slavery_countries = {"GB", "AU", "CA"}
    check_modern_slavery = (
        make_tool(CheckModernSlaveryTool(ref_data=ref_data_provider, country_code=deps.supplier_country))
        if deps.supplier_country.upper() in _modern_slavery_countries
        else None
    )
    screen_sanctions_files = make_tool(ScreenSanctionsFilesTool(data_dir=data_dir))
    # Web intelligence tools -- search uses config for tier tagging (migrated)
    brightdata_search = make_tool(BrightdataSearchTool(config=config))
    brightdata_batch_search = make_tool(BrightdataBatchSearchTool(config=config))
    # Summarize tools use ToolDeps directly (fully migrated)
    summarize = make_tool(SummarizeTool(deps))
    summarize_batch = make_tool(SummarizeBatchTool(deps))
    source_catalog = make_tool(SourceCatalogTool(config=config))

    # Findings / store tools (migrated)
    save_finding = make_tool(SaveFindingTool(config=config, store=assessment_store))
    get_findings = make_tool(GetFindingsTool(store=assessment_store))
    get_entity_profile = make_tool(GetEntityProfileTool(store=assessment_store))
    list_themes = make_tool(ListThemesTool(config=config))
    save_entity_profile = make_tool(SaveEntityProfileTool(store=assessment_store))
    save_identified_person = make_tool(SaveIdentifiedPersonTool(store=assessment_store))
    resolve_screening_match = make_tool(ResolveScreeningMatchTool(
        store=assessment_store, supplier_country=deps.supplier_country,
    ))

    # Scoring tools (migrated)
    get_scoring_rules = make_tool(GetScoringRulesTool(config=config))
    calculate_theme_score = make_tool(CalculateThemeScoreTool(config=config, store=assessment_store))
    assess_confidence = make_tool(AssessConfidenceTool(config=config, store=assessment_store))
    check_red_flags = make_tool(CheckRedFlagsTool(config=config, store=assessment_store))
    save_scoring_outcome = make_tool(SaveScoringOutcomeTool(config=config, store=assessment_store))
    score_all_themes = make_tool(ScoreAllThemesTool(config=config, store=assessment_store))
    apply_judgment_overrides = make_tool(ApplyJudgmentOverridesTool(config=config, store=assessment_store))

    # Narrative tools (fully migrated)
    get_scores = make_tool(GetScoresTool(store=assessment_store))
    save_report = make_tool(SaveReportTool(config=config, store=assessment_store))
    render_sanctions_alert = make_tool(RenderSanctionsAlertTool(store=assessment_store))

    # Per-agent tool lists (each sub-agent gets <10 tools)
    identity_tools = [
        opencorporates_lookup,
        brightdata_search, brightdata_batch_search,
        summarize,
        opensanctions_match, opensanctions_batch_match,
        save_finding, get_findings, list_themes,
        save_entity_profile, save_identified_person,
        resolve_screening_match,
    ]
    adverse_media_tools = [
        brightdata_search, brightdata_batch_search,
        summarize, summarize_batch,
        source_catalog,
        save_finding, get_findings, list_themes, get_entity_profile,
    ]
    disclosure_tools = [
        brightdata_search, brightdata_batch_search,
        summarize,
        *([check_modern_slavery] if check_modern_slavery else []),
        save_finding, get_findings, list_themes, get_entity_profile,
    ]
    gap_filler_tools = [
        brightdata_search, brightdata_batch_search,
        summarize,
        *([check_modern_slavery] if check_modern_slavery else []),
        save_finding, get_findings, list_themes, get_entity_profile,
    ]

    return Toolsets(
        identity=identity_tools,
        adverse_media=adverse_media_tools,
        disclosure=disclosure_tools,
        gap_filler=gap_filler_tools,
        scoring=[
            get_findings, score_all_themes, apply_judgment_overrides,
            assess_confidence, check_red_flags, save_scoring_outcome,
        ],
        narrative=[
            get_findings, get_scores, save_report, render_sanctions_alert,
        ],
        research=identity_tools,  # backward-compat alias
    )
