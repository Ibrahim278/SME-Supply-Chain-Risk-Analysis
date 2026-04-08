# Codebase Structure

**Analysis Date:** 2026-03-14

## Directory Layout

```
srmf-gsd/
├── srmf/                          # Main package
│   ├── __init__.py               # Package marker
│   ├── config.py                 # Runtime config (paths, API URLs, env vars)
│   ├── conf/                     # Configuration files
│   │   ├── risk_framework.json   # Scoring rules, indicators, weights, traffic lights
│   │   ├── source_catalog.json   # Source registry, trust tiers, domain mappings
│   │   └── prompts.json          # LLM prompts for agents (PLANNED — not yet created)
│   ├── store/                    # Data access layer
│   │   ├── __init__.py
│   │   ├── base.py               # DataStore ABC + accessor classes
│   │   └── file_store.py         # FileDataStore implementation
│   ├── tools/                    # Tool implementations
│   │   ├── __init__.py
│   │   ├── base.py               # ToolBase ABC, ToolResult[O] generic, make_tool()
│   │   ├── models.py             # All Input/Output Pydantic models
│   │   ├── deps.py               # ToolDeps dataclass (store + http_client)
│   │   ├── registry.py           # build_toolsets() factory, Toolsets dataclass
│   │   ├── gleif.py              # Identity tools: GleifLookupTool
│   │   ├── yente.py              # Sanctions aggregator: YenteMatchTool
│   │   ├── opencorporates.py     # Company registry: OpenCorporatesLookupTool
│   │   ├── cpi.py                # Anti-corruption: CpiLookupTool
│   │   ├── country_indices.py    # Country context: CountryIndicesTool, WorldbankEsgTool
│   │   ├── sanctions_files.py    # Sanctions screening: ScreenSanctionsFilesTool
│   │   ├── forced_labor.py       # Labor risks: CheckForcedLaborTool, CheckUflpaTool
│   │   ├── modern_slavery.py     # Modern slavery: CheckModernSlaveryTool
│   │   ├── brightdata.py         # Web research: BrightdataSearchTool, SummarizePageTool
│   │   ├── brightdata_mcp.py    # (PLANNED) BrightData MCP client integration
│   │   ├── source_catalog.py     # Source metadata: SourceCatalogTool
│   │   ├── findings.py           # Store access: SaveFindingTool, GetFindingsTool, SaveEntityProfileTool, SaveIdentifiedPersonTool
│   │   ├── scoring.py            # Scoring logic: GetScoringRulesTool, CalculateThemeScoreTool, AssessConfidenceTool, CheckRedFlagsTool, SaveScoringOutcomeTool, GetScoresTool
│   │   └── report.py             # Report generation: RenderReportTool
│   ├── entity.py                 # (PLANNED) Entity resolution utilities
│   ├── llm.py                    # (PLANNED) LLM client wrapper
│   ├── http.py                   # (PLANNED) HTTP client helpers
│   └── agents/                   # (PLANNED — directory does not exist yet)
│       ├── __init__.py            # (PLANNED)
│       ├── research.py            # (PLANNED) Research agent: run_research()
│       ├── scoring.py             # (PLANNED) Scoring agent: run_scoring()
│       ├── narrative.py           # (PLANNED) Narrative agent: run_narrative()
│       ├── graph.py               # (PLANNED) Parent StateGraph: build_graph(), initial_state(), route_after_scoring()
│       └── state.py               # (PLANNED) PipelineState TypedDict definition
├── data/                         # Data directory
│   ├── curated/                  # Curated datasets (read-only at runtime)
│   │   ├── cpi_data.json         # Transparency International CPI scores
│   │   ├── epi_scores.json       # Yale Environmental Performance Index
│   │   ├── gsi_scores.json       # Global Slavery Index prevalence
│   │   ├── ilab_goods.json       # DOL ILAB child/forced labor goods by country
│   │   ├── ituc_ratings.json     # ITUC Global Rights Index
│   │   ├── tip_tiers.json        # US State Dept TIP Report tiers
│   │   ├── uflpa_entities.json   # UFLPA Entity List
│   │   ├── wb_cl_rates.json      # World Bank child labor rate data
│   │   └── wgi_scores.json       # World Bank Worldwide Governance Indicators
│   ├── sources/                  # Raw external data (for future refresh)
│   ├── cache/                    # Cached HTTP responses (transient)
│   └── uk_modern_slavery/        # UK modern slavery statements (cache)
├── docs/                         # Documentation
│   ├── plan/                     # Implementation plan (sharded by phase)
│   │   ├── index.md              # Plan entry point
│   │   ├── phase-1-foundation.md # Foundation tasks
│   │   ├── phase-2-config-files.md # Config setup
│   │   ├── phase-3-research-tools.md # Research tools
│   │   ├── phase-4-scoring-tools.md # Scoring tools
│   │   ├── phase-5-agents-graph.md # Agent orchestration
│   │   ├── phase-6-cli.md        # CLI & deployment
│   │   ├── reference-data-contracts-scoring-rules.md # Data contracts
│   │   ├── gap-report.md         # Known issues & resolutions
│   │   └── checklist.md          # Task tracking
│   ├── FRAMEWORK.md              # Scoring methodology, point tables, traffic light definitions
│   └── DATA_REFERENCE.md         # External data sources: endpoints, formats, fields, access details
├── scripts/                      # One-off utilities
│   └── curate_esg.py             # Data refresh script for ESG indices
├── tests/                        # Test fixtures & stubs
│   └── fixtures/                 # Sample data for tests
│       ├── companies_house_response.json
│       ├── cpi_response.json
│       ├── gleif_response.json
│       ├── yente_response.json
│       ├── worldbank_response.json
│       ├── ofac_snippet.xml
│       ├── un_snippet.xml
│       ├── eu_snippet.xml
│       ├── uk_snippet.xml
│       ├── uk_modern_slavery_sample.csv
│       └── ilab_sample.json
├── .planning/codebase/           # GSD analysis documents (this directory)
├── .env.example                  # Environment variable reference
├── pyproject.toml                # Python project metadata
├── requirements.txt              # Package dependencies
└── README.md                     # Project overview
```

## Directory Purposes

**`srmf/`:**
- Purpose: Main package containing all source code
- Contains: Configuration, store, tools, agents
- Key files: `config.py` (runtime paths and URLs), `store/` (data access), `tools/` (domain implementations), `agents/` (PLANNED -- orchestration)
- Planned files: `entity.py`, `llm.py`, `http.py` (foundation modules not yet created)

**`srmf/conf/`:**
- Purpose: Configuration files defining system rules and metadata
- Contains: JSON files defining scoring framework, source registry, LLM prompts
- Key files:
  - `risk_framework.json` — 7 themes, ~40 indicators, scoring rules, confidence grades, red flags, traffic light bands
  - `source_catalog.json` — 27 sources, 4 trust tiers, domain-to-tier mappings, operational playbooks

**`srmf/store/`:**
- Purpose: Data access abstraction layer
- Contains: `DataStore` ABC, `FileDataStore` implementation, accessor classes
- Key files:
  - `base.py` — Defines abstract interface and concrete accessor classes (RiskFramework, SourceTrustCatalog, CpiData, etc.)
  - `file_store.py` — Implements DataStore by loading JSON/CSV files from disk, caching, persisting findings

**`srmf/tools/`:**
- Purpose: Domain-specific tool implementations
- Contains: 24 tool classes organized by concern, all Pydantic input/output models, dependency container
- Key files:
  - `base.py` — `ToolBase[I, O]` ABC, `ToolResult[O]` envelope, `make_tool()` factory
  - `models.py` — 40+ Pydantic models for tool inputs/outputs + shared records
  - `registry.py` — `build_toolsets()` factory, `Toolsets` dataclass, tool imports
  - Domain files: `gleif.py`, `yente.py`, `cpi.py`, `country_indices.py`, `sanctions_files.py`, `forced_labor.py`, `modern_slavery.py`, `brightdata.py`, `findings.py`, `scoring.py`, `report.py`

**`srmf/agents/` (PLANNED -- directory does not exist yet):**
- Purpose: LangGraph-based agent orchestration
- Contains: Three agent wrappers, parent state graph, PipelineState model
- Key files:
  - `state.py` — `PipelineState` TypedDict definition
  - `research.py` — `run_research()` ReAct agent for data gathering
  - `scoring.py` — `run_scoring()` ReAct agent for risk evaluation
  - `narrative.py` — `run_narrative()` ReAct agent for report generation
  - `graph.py` — Parent `StateGraph`, routing logic

**`data/curated/`:**
- Purpose: Pre-curated datasets loaded at runtime, never downloaded dynamically
- Contains: Static JSON files from external sources (CPI, EPI, GSI, ILAB, TIP, ITUC, UFLPA, WB indicators)
- Key files: `cpi_data.json`, `epi_scores.json`, `gsi_scores.json`, `ilab_goods.json`, `ituc_ratings.json`, `tip_tiers.json`, `uflpa_entities.json`, `wb_cl_rates.json`, `wgi_scores.json`
- Usage: Loaded once via `FileDataStore`, cached in memory, queried by tools and scoring engine

**`data/sources/`:**
- Purpose: Raw external data artifacts (not used at runtime; for manual refresh)
- Contains: Downloaded XML/JSON files from official sources (OFAC, UN, EU, UK sanctions; modern slavery registries)
- Generated: Yes (by future refresh scripts)
- Committed: No (listed in `.gitignore`)

**`docs/`:**
- Purpose: User-facing and internal documentation
- Contains: Implementation plan, framework methodology, data source reference
- Key files:
  - `plan/index.md` — Entry point for implementation plan
  - `FRAMEWORK.md` — Scoring methodology, point tables, interpretation rules
  - `DATA_REFERENCE.md` — Single source of truth for external data sources

**`scripts/`:**
- Purpose: One-off utilities for data refresh and maintenance
- Contains: Curation scripts (not part of assessment pipeline)
- Key files: `curate_esg.py` (refreshes EPI/WGI/TIP/GSI snapshots)

**`tests/`:**
- Purpose: Test fixtures and stubs
- Contains: Sample data files (11 fixture files), test utilities
- Key files: `fixtures/companies_house_response.json`, `fixtures/cpi_response.json`, `fixtures/gleif_response.json`, `fixtures/yente_response.json`, `fixtures/worldbank_response.json`, `fixtures/ofac_snippet.xml`, `fixtures/un_snippet.xml`, `fixtures/eu_snippet.xml`, `fixtures/uk_snippet.xml`, `fixtures/uk_modern_slavery_sample.csv`, `fixtures/ilab_sample.json`

## Key File Locations

**Entry Points:**
- `srmf/cli.py` — (PLANNED) CLI entry point; will call `build_graph()` and invoke parent graph
- `srmf/agents/graph.py` — (PLANNED) Graph builder; will export `build_graph()` and `initial_state()`

**Configuration:**
- `srmf/config.py` — Runtime paths (`PKG_DIR`, `ROOT_DIR`, `CONFIG_DIR`, `DATA_DIR`), API URLs (GLEIF, Yente, World Bank, CPI, OpenRouter), env vars (keys, LLM model, BrightData URL)
- `srmf/conf/risk_framework.json` — Scoring metadata (themes, indicators, weights, traffic light bands)
- `srmf/conf/source_catalog.json` — Source registry (trust tiers, domain mappings, operational playbooks)

**Core Logic:**
- `srmf/store/base.py` — Data access abstraction, accessor classes, runtime interface
- `srmf/tools/base.py` — Tool base class, generic result envelope, LangGraph wrapper
- `srmf/tools/models.py` — All input/output Pydantic models
- `srmf/tools/registry.py` — Tool instantiation and dependency injection

**Scoring Engine:**
- `srmf/tools/scoring.py` — Tools for theme scoring, confidence assessment, red flag detection
- `srmf/store/base.py::RiskFramework` — Runtime access to indicators, weights, scoring rules

**Research Tools (24 total):**
- Identity: `gleif.py`, `yente.py`, `opencorporates.py`
- Sanctions: `sanctions_files.py`
- Labor: `forced_labor.py`, `modern_slavery.py`
- Country/Sector: `country_indices.py`, `cpi.py`
- Web: `brightdata.py`
- Store: `findings.py`
- Metadata: `source_catalog.py`

**Report Generation:**
- `srmf/tools/report.py` — Markdown and JSON report rendering

**Testing:**
- `tests/fixtures/` — Sample data files

## Naming Conventions

**Files:**
- Tools: `<domain>.py` (e.g., `gleif.py`, `sanctions_files.py`, `country_indices.py`)
- Agents: `<agent_name>.py` (e.g., `research.py`, `scoring.py`, `narrative.py`)
- Models: `models.py` for all Pydantic models in a module
- Config: JSON files with `_` separators (e.g., `risk_framework.json`, `source_catalog.json`)

**Directories:**
- Plural for collections: `tools/`, `agents/`, `data/`, `tests/`, `scripts/`, `docs/`
- Prefixed for stages: `data/curated/`, `data/sources/`, `data/cache/`

**Python Classes:**
- Tools: `<Domain><Action>Tool` (e.g., `GleifLookupTool`, `ScreenSanctionsFilesTool`, `CalculateThemeScoreTool`)
- Accessors: `<DataType>` or `<DataType>Index` (e.g., `RiskFramework`, `CpiData`, `EpiIndex`)
- Models: `<Concept><Direction>` (e.g., `GleifLookupInput`, `GleifLookupData`, `ThemeAssessment`)

**Python Functions:**
- Agents: `run_<agent_name>()` (e.g., `run_research()`, `run_scoring()`, `run_narrative()`)
- Factories: `build_<thing>()` (e.g., `build_toolsets()`, `build_graph()`)
- Accessors: `<action>()` (e.g., `theme_weight()`, `domain_tier()`, `indicator()`)

**JSON Keys:**
- Config: lowercase with underscores (e.g., `data_sources`, `scoring_type`, `points_range`, `domain_trust`)
- IDs: All-caps prefixed (e.g., `T1`, `T1_NO_REGISTRY`, `gleif`, `ofac_xml`)

## Where to Add New Code

**New Research Tool:**
1. Create `srmf/tools/<domain>.py` with class extending `ToolBase[InputModel, DataModel]`
2. Define input and output models in `srmf/tools/models.py` (Input/Data pair with `ConfigDict(extra="forbid")`)
3. Register in `srmf/tools/registry.py` via import and add to `build_toolsets()`
4. Add entry to `risk_framework.json` under `data_sources` for relevant themes

**New Scoring Tool:**
1. Create class in `srmf/tools/scoring.py` extending `ToolBase`
2. Define models in `srmf/tools/models.py`
3. Register in `srmf/tools/registry.py`
4. Add to `Toolsets.scoring` list in `build_toolsets()`

**New Agent:**
1. Create `srmf/agents/<agent_name>.py` with `run_<agent_name>(state, *, toolsets, store)` async function
2. Call `create_react_agent(get_llm(), toolsets.<phase>, prompt=...)` and invoke with initial message
3. Sync store back to state dict, return domain fields with overwrite semantics
4. Register in `srmf/agents/graph.py` as a node in parent `StateGraph`

**New Configuration:**
- Add entry to `srmf/conf/risk_framework.json` (themes, indicators, scoring rules, red flags)
- Add entry to `srmf/conf/source_catalog.json` (sources, trust tiers, domain mappings)
- Reference via `RiskFramework` and `SourceTrustCatalog` accessors; never hardcode

**New Curated Dataset:**
1. Create file `data/curated/<dataset_name>.json` with structure matching accessor class in `base.py`
2. Create accessor class in `srmf/store/base.py` with query methods
3. Add async loader method in `srmf/store/file_store.py`
4. Export via `DataStore` abstract interface

**New Test:**
- Unit tests: `tests/test_<module_name>.py` (co-located with source module conceptually)
- Fixtures: `tests/fixtures/<data_name>.json` (sample data files)

## Special Directories

**`.planning/codebase/`:**
- Purpose: GSD analysis documents (this directory)
- Generated: Yes (by GSD map-codebase command)
- Committed: Yes (authoritative codebase docs)
- Contents: ARCHITECTURE.md, STRUCTURE.md, CONVENTIONS.md, TESTING.md, STACK.md, INTEGRATIONS.md, CONCERNS.md

**`.claude/` and `ralph/`:**
- Purpose: Agent memory and prompts (internal to GSD infrastructure)
- Generated: Yes (by GSD or agent scripts)
- Committed: Yes
- Not part of core application

**`.venv/`:**
- Purpose: Python virtual environment
- Generated: Yes (by `python3 -m venv .venv`)
- Committed: No (listed in `.gitignore`)

**`data/cache/`:**
- Purpose: Transient cached HTTP responses
- Generated: Yes (at runtime by tools)
- Committed: No (listed in `.gitignore`)

**`data/sources/`:**
- Purpose: Raw external data artifacts for manual inspection
- Generated: Yes (by refresh scripts; not part of assessment pipeline)
- Committed: No (listed in `.gitignore`)

---

*Structure analysis: 2026-03-14*
