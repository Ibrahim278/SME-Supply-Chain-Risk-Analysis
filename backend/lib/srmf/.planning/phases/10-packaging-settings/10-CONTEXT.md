# Phase 10: Packaging & Settings - Context

**Gathered:** 2026-03-24
**Status:** Ready for planning

<domain>
## Phase Boundary

Make SRMF safely importable as a Python package without mutating the host environment, with all configuration centralized in an explicit settings object. Includes pyproject.toml creation, SrmfSettings dataclass, gutting config.py of all side effects, updating all callers to receive settings via injection, and verifying CLI parity. Protocols, providers, and the service API are separate phases.

</domain>

<decisions>
## Implementation Decisions

### SrmfSettings Structure
- **D-01:** Nested frozen dataclasses — top-level SrmfSettings with nested LlmSettings, HttpSettings, AgentSettings, BrightDataSettings, PathSettings, ServiceUrls groups
- **D-02:** All settings dataclasses are `@dataclass(frozen=True)` — constructed once, never mutated. Consistent with per-run snapshot philosophy
- **D-03:** `SrmfSettings.from_env()` is the only path that reads environment variables. Calls `load_dotenv()` as its first step (CLI convenience). Raises `ConfigurationError` immediately for missing required keys (OPENROUTER_API_KEY)
- **D-04:** SrmfSettings lives in `srmf/settings.py` — dedicated module, clean separation from config.py
- **D-05:** No env var prefix changes — keep current names (OPENROUTER_API_KEY, BRIGHTDATA_MCP_URL, etc.) to avoid breaking existing .env files
- **D-06:** Tests construct SrmfSettings directly with explicit field values — no env var mocking needed. Frozen dataclass constructors accept all fields.
- **D-07:** Deployment-specific service URLs (OPENSANCTIONS_BASE_URL, OPENROUTER_BASE_URL, BRIGHTDATA_MCP_URL) are fields in SrmfSettings. Static API URLs (GLEIF_API_URL, CPI_API_URL, WORLDBANK_*) stay as pure constants in config.py.

### config.py Migration
- **D-08:** Gut config.py — remove `load_dotenv()` and ALL `os.environ` reads. Keep only truly static URL template constants (GLEIF_API_URL, CPI_API_URL, WORLDBANK_WGI_URL, WORLDBANK_URL) and non-configurable constants (BRIGHTDATA_MAX_CONNECT_FAILURES, SCRAPE_FALLBACK_TIMEOUT, etc. — unless these belong in settings)
- **D-09:** ALL callers updated in Phase 10 — every file that imports env-derived values from config.py migrated to receive settings via constructor/function args. Clean sweep to avoid forgotten stragglers in later phases. ~20+ files including agents, tools, store, llm.py, http.py
- **D-10:** CONFIG_DIR and DATA_DIR move into PathSettings — not left as constants in config.py. After Phase 10, config.py has ONLY static URL templates that are genuinely hardcoded and don't need migration in any future phase
- **D-11:** `ConfigurationError` created in `srmf/errors.py` as early foundation. `SrmfError` base class included. Phase 14 adds `ExternalServiceError`, `AssessmentExecutionError` to the same file

### Package Data & Paths
- **D-12:** `importlib.resources.files('srmf.conf')` for locating conf/*.json at runtime — works in both editable and installed mode, stdlib-only
- **D-13:** Add empty `__init__.py` to `srmf/conf/` to make it a proper sub-package for importlib.resources
- **D-14:** PathSettings includes both `config_dir` (resolved via importlib.resources) and `data_dir` (from SRMF_DATA_DIR env var or project-relative fallback)
- **D-15:** `_default_data_dir()` falls back to `Path(__file__).resolve().parent.parent / "data"` when SRMF_DATA_DIR is not set — preserves current dev workflow
- **D-16:** FileDataStore receives `config_dir` and `data_dir` from SrmfSettings at construction — clean DI, no internal path resolution
- **D-17:** `srmf/__init__.py` exports `__version__` read from package metadata via `importlib.metadata.version("srmf")` with try/except fallback to `"dev"` for uninstalled source tree
- **D-18:** `srmf/__main__.py` is a thin wrapper calling `srmf.cli:main` for `python -m srmf` invocation
- **D-19:** `pyproject.toml` is authoritative for version — `__init__.py` reads from it via importlib.metadata

### pyproject.toml Shape
- **D-20:** Build backend: setuptools with `[build-system] requires = ["setuptools>=68.0", "wheel"]`
- **D-21:** Minimum Python version: `requires-python = ">= 3.11"`
- **D-22:** Dependencies: core runtime deps in `[project.dependencies]`, test deps in `[project.optional-dependencies] test`. Dev setup: `pip install -e '.[test]'`
- **D-23:** Dependency version ranges: keep `>=` (same as current requirements.txt). Internal package, controlled environment
- **D-24:** Console script entry point: `[project.scripts] srmf = "srmf.cli:main"`
- **D-25:** Package data: `[tool.setuptools.package-data] srmf = ["conf/*.json"]` — wildcard includes all JSON files, future config files auto-included
- **D-26:** Remove requirements.txt — pyproject.toml is single source of truth for dependencies
- **D-27:** Minimal project metadata — name, version, requires-python, dependencies, scripts, package-data. No description/license/authors (internal package)
- **D-28:** Include `[tool.pytest.ini_options]` with asyncio_mode, testpaths, addopts. No linter/formatter config

### Claude's Discretion
- Exact field names and defaults for each nested settings group (LlmSettings, HttpSettings, etc.)
- Which non-env constants stay in config.py vs move to settings (e.g., PAGE_CHUNK_SIZE, PAGE_RETRIEVAL_TOP_K)
- Plan sequencing and task breakdown (likely 4-5 plans given scope)
- How to handle the double-touch on agent wrappers (settings in Phase 10, providers in Phase 11) — mechanical, planner decides approach

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Integration architecture
- `docs/INTEGRATION_PLAN.md` — Target architecture: SrmfSettings shape, Protocol definitions, SrmfService API, event system, error taxonomy. Phase 10 implements the settings and packaging portions.

### Current config and imports
- `srmf/config.py` — Current module with load_dotenv() and ~40 os.environ reads. Must be gutted to pure constants only.
- `srmf/cli.py` — Current CLI entry point. Must construct SrmfSettings and pass down.
- `srmf/llm.py` — LLM factory with global singleton. Reads API keys, model names from config.
- `srmf/http.py` — HTTP client singleton. Reads timeouts from config.
- `srmf/tools/brightdata_mcp.py` — BrightData MCP client. Reads MCP URL, API keys from config.
- `srmf/store/__init__.py` — Store accessor. Reads CONFIG_DIR, DATA_DIR from config.

### Agent wrappers (all read per-agent settings from config)
- `srmf/agents/identity_agent.py`
- `srmf/agents/adverse_media_agent.py`
- `srmf/agents/disclosure_agent.py`
- `srmf/agents/gap_filler_agent.py`
- `srmf/agents/scoring_agent.py`
- `srmf/agents/narrative_agent.py`
- `srmf/agents/research_agent.py`
- `srmf/agents/prompts.py`
- `srmf/agents/state.py`

### Tool modules reading config
- `srmf/tools/entity_config.py` — CONFIG_DIR
- `srmf/tools/forced_labor.py` — CONFIG_DIR
- `srmf/tools/sanctions_files.py` — DATA_DIR
- `srmf/tools/opensanctions.py` — OPENSANCTIONS_MATCH_URL
- `srmf/tools/scrape.py` — scrape settings
- `srmf/tools/summarize.py` — summarize/embedding settings
- `srmf/tools/gleif.py` — GLEIF_API_URL (stays as pure constant)

### Scoring and framework
- `docs/FRAMEWORK.md` — Scoring methodology (reference, not modified in this phase)
- `.env.example` — Current env var reference (update after migration)

### Prior phase context
- `.planning/phases/09-pipeline-refinement/09-CONTEXT.md` — Agent architecture, pre-compute, per-agent settings
- `.planning/phases/08-cli-integration/08-CONTEXT.md` — CLI flag design, entry point, progress display

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `srmf/config.py` — Contains the complete list of ~40 settings that must be consolidated into SrmfSettings. Use as the definitive inventory.
- `requirements.txt` — Current dependency list with version ranges. Migrate directly to pyproject.toml `[project.dependencies]`.
- `srmf/cli.py` — Already has the `main()` Click entry point. Becomes the console_scripts target.

### Established Patterns
- **ToolDeps DI**: Tools receive store + http_client via ToolDeps frozen dataclass. Settings will need to be threaded through ToolDeps or tool constructors.
- **Agent wrapper signatures**: `run_<agent>(state, *, toolsets, store, llm_factory, emit, tracker)` — settings parameter needs to be added.
- **build_toolsets(deps)**: Factory function in registry.py. Will need settings to pass to tools that need config paths.
- **build_graph()**: Takes toolsets, store, llm_factory, http_client. Will need settings parameter.

### Integration Points
- `srmf/cli.py` — Becomes the single place that calls `SrmfSettings.from_env()` and threads settings into everything
- `srmf/tools/registry.py` — `build_toolsets()` needs settings to pass config_dir/data_dir to tools
- `srmf/agents/graph.py` — `build_graph()` needs settings to pass to agent wrappers
- `srmf/store/__init__.py` — Store factory needs config_dir + data_dir from settings
- `srmf/__init__.py` — Gets __version__ export
- `srmf/__main__.py` — New file for `python -m srmf`
- `srmf/settings.py` — New file for SrmfSettings and nested dataclasses
- `srmf/errors.py` — New file for SrmfError base and ConfigurationError
- `srmf/conf/__init__.py` — New empty file for sub-package status

</code_context>

<specifics>
## Specific Ideas

- After Phase 10, `python -c "import os; pre=dict(os.environ); import srmf; post=dict(os.environ); assert pre==post"` must pass — the PKG-02 acceptance test
- `pip install .` followed by `pip show -f srmf` must list conf/*.json as package data — the PKG-01 acceptance test
- Dev workflow unchanged: `.venv`, `.env`, `data/curated/` all in source tree. `pip install -e '.[test]'` replaces `pip install -r requirements.txt`
- Phase is large (~4-5 plans) due to clean sweep of all callers. Accept double-touch on agent wrappers — safety over efficiency.

</specifics>

<deferred>
## Deferred Ideas

- pydantic-settings was explicitly ruled out — auto-reads env vars, defeats zero-side-effect goal
- Linter/formatter configuration (ruff, black) — not in scope, can be added anytime
- `--format json` stdout output mode — ENHX-05 in v2 requirements
- Cooperative cancellation token — deferred per REQUIREMENTS.md
- HTTP client lifecycle ownership (platform vs CLI aclose()) — confirmed in Phase 14

None — discussion stayed within phase scope

</deferred>

---

*Phase: 10-packaging-settings*
*Context gathered: 2026-03-24*
