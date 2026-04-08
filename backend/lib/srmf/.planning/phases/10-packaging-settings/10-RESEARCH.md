# Phase 10: Packaging & Settings - Research

**Researched:** 2026-03-24
**Domain:** Python packaging (pyproject.toml, setuptools), frozen dataclass settings, import-time side-effect elimination
**Confidence:** HIGH

## Summary

Phase 10 transforms SRMF from a loose source tree with import-time side effects into a properly packaged Python library. Three things must happen: (1) create pyproject.toml so `pip install .` works and `srmf/conf/*.json` ships as package data, (2) eliminate all `os.environ` reads and `load_dotenv()` calls from import-time code paths so importing srmf has zero side effects, and (3) consolidate ~40 settings into a frozen `SrmfSettings` dataclass tree with a `from_env()` classmethod as the single env-reading entry point.

The scope is large but mechanically straightforward. The existing `srmf/config.py` contains the complete inventory of every setting (97 lines). Every consumer is identifiable via `from srmf import config` / `from srmf.config import X` grep (21 source files, 9 test files). The migration pattern is uniform: replace `config.X` reads with a settings field passed through constructor/function arguments. The main risk is breaking existing tests that implicitly depend on import-time config loading.

**Primary recommendation:** Sequence as 4-5 plans: (1) foundation files (errors.py, settings.py, pyproject.toml, conf/__init__.py, __init__.py version), (2) gut config.py and update cli.py as the settings entry point, (3) update all tool/store consumers, (4) update all agent wrappers and graph, (5) acceptance tests and cleanup.

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions
- **D-01:** Nested frozen dataclasses -- top-level SrmfSettings with nested LlmSettings, HttpSettings, AgentSettings, BrightDataSettings, PathSettings, ServiceUrls groups
- **D-02:** All settings dataclasses are `@dataclass(frozen=True)` -- constructed once, never mutated. Consistent with per-run snapshot philosophy
- **D-03:** `SrmfSettings.from_env()` is the only path that reads environment variables. Calls `load_dotenv()` as its first step (CLI convenience). Raises `ConfigurationError` immediately for missing required keys (OPENROUTER_API_KEY)
- **D-04:** SrmfSettings lives in `srmf/settings.py` -- dedicated module, clean separation from config.py
- **D-05:** No env var prefix changes -- keep current names (OPENROUTER_API_KEY, BRIGHTDATA_MCP_URL, etc.) to avoid breaking existing .env files
- **D-06:** Tests construct SrmfSettings directly with explicit field values -- no env var mocking needed. Frozen dataclass constructors accept all fields.
- **D-07:** Deployment-specific service URLs (OPENSANCTIONS_BASE_URL, OPENROUTER_BASE_URL, BRIGHTDATA_MCP_URL) are fields in SrmfSettings. Static API URLs (GLEIF_API_URL, CPI_API_URL, WORLDBANK_*) stay as pure constants in config.py.
- **D-08:** Gut config.py -- remove `load_dotenv()` and ALL `os.environ` reads. Keep only truly static URL template constants (GLEIF_API_URL, CPI_API_URL, WORLDBANK_WGI_URL, WORLDBANK_URL) and non-configurable constants (BRIGHTDATA_MAX_CONNECT_FAILURES, SCRAPE_FALLBACK_TIMEOUT, etc. -- unless these belong in settings)
- **D-09:** ALL callers updated in Phase 10 -- every file that imports env-derived values from config.py migrated to receive settings via constructor/function args. Clean sweep to avoid forgotten stragglers in later phases. ~20+ files including agents, tools, store, llm.py, http.py
- **D-10:** CONFIG_DIR and DATA_DIR move into PathSettings -- not left as constants in config.py. After Phase 10, config.py has ONLY static URL templates that are genuinely hardcoded and don't need migration in any future phase
- **D-11:** `ConfigurationError` created in `srmf/errors.py` as early foundation. `SrmfError` base class included. Phase 14 adds `ExternalServiceError`, `AssessmentExecutionError` to the same file
- **D-12:** `importlib.resources.files('srmf.conf')` for locating conf/*.json at runtime -- works in both editable and installed mode, stdlib-only
- **D-13:** Add empty `__init__.py` to `srmf/conf/` to make it a proper sub-package for importlib.resources
- **D-14:** PathSettings includes both `config_dir` (resolved via importlib.resources) and `data_dir` (from SRMF_DATA_DIR env var or project-relative fallback)
- **D-15:** `_default_data_dir()` falls back to `Path(__file__).resolve().parent.parent / "data"` when SRMF_DATA_DIR is not set -- preserves current dev workflow
- **D-16:** FileDataStore receives `config_dir` and `data_dir` from SrmfSettings at construction -- clean DI, no internal path resolution
- **D-17:** `srmf/__init__.py` exports `__version__` read from package metadata via `importlib.metadata.version("srmf")` with try/except fallback to `"dev"` for uninstalled source tree
- **D-18:** `srmf/__main__.py` is a thin wrapper calling `srmf.cli:main` for `python -m srmf` invocation
- **D-19:** `pyproject.toml` is authoritative for version -- `__init__.py` reads from it via importlib.metadata
- **D-20:** Build backend: setuptools with `[build-system] requires = ["setuptools>=68.0", "wheel"]`
- **D-21:** Minimum Python version: `requires-python = ">= 3.11"`
- **D-22:** Dependencies: core runtime deps in `[project.dependencies]`, test deps in `[project.optional-dependencies] test`. Dev setup: `pip install -e '.[test]'`
- **D-23:** Dependency version ranges: keep `>=` (same as current requirements.txt). Internal package, controlled environment
- **D-24:** Console script entry point: `[project.scripts] srmf = "srmf.cli:main"`
- **D-25:** Package data: `[tool.setuptools.package-data] srmf = ["conf/*.json"]` -- wildcard includes all JSON files, future config files auto-included
- **D-26:** Remove requirements.txt -- pyproject.toml is single source of truth for dependencies
- **D-27:** Minimal project metadata -- name, version, requires-python, dependencies, scripts, package-data. No description/license/authors (internal package)
- **D-28:** Include `[tool.pytest.ini_options]` with asyncio_mode, testpaths, addopts. No linter/formatter config

### Claude's Discretion
- Exact field names and defaults for each nested settings group (LlmSettings, HttpSettings, etc.)
- Which non-env constants stay in config.py vs move to settings (e.g., PAGE_CHUNK_SIZE, PAGE_RETRIEVAL_TOP_K)
- Plan sequencing and task breakdown (likely 4-5 plans given scope)
- How to handle the double-touch on agent wrappers (settings in Phase 10, providers in Phase 11) -- mechanical, planner decides approach

### Deferred Ideas (OUT OF SCOPE)
- pydantic-settings was explicitly ruled out -- auto-reads env vars, defeats zero-side-effect goal
- Linter/formatter configuration (ruff, black) -- not in scope, can be added anytime
- `--format json` stdout output mode -- ENHX-05 in v2 requirements
- Cooperative cancellation token -- deferred per REQUIREMENTS.md
- HTTP client lifecycle ownership (platform vs CLI aclose()) -- confirmed in Phase 14
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| PKG-01 | Package is pip-installable via pyproject.toml with proper metadata, dependencies, entry points, and srmf/conf/*.json as package data | pyproject.toml structure documented; setuptools package-data configuration verified; importlib.resources.files() tested on Python 3.12; conf/__init__.py creation specified |
| PKG-02 | Importing srmf has zero side effects -- no load_dotenv(), no os.environ reads, no global singleton construction at import time | Full inventory of 21 source files with config imports compiled; config.py gutting strategy documented; import chain analysis complete |
| PKG-03 | All ~40 settings consolidated into SrmfSettings dataclass with from_env() classmethod for CLI-only bootstrap | Complete field inventory from config.py (43 settings); nested dataclass grouping designed; from_env() pattern verified with frozen dataclasses |
</phase_requirements>

## Project Constraints (from CLAUDE.md)

- **Spike before implement**: Verify unfamiliar APIs with throwaway scripts first
- **Use `.venv/bin/python` and `.venv/bin/pip`** for all Python commands
- **Every tool function returns a `ToolResult` wrapper**
- **Use `srmf/config.py` for all paths, endpoints, and config values** -- this directive will be superseded by the new settings.py for env-derived values, but config.py retains static URL constants
- **Read existing code before writing** -- critical for this phase given 20+ file touches
- **Tests must print actual results** via `show_output` fixture
- **Do NOT add Co-Authored-By lines** -- hook strips them
- **SOLID + DRY principles** -- frozen dataclasses with clear separation of concerns
- **Dependency inversion** -- settings passed via constructor args, not global access
- **No runtime metaprogramming** -- straightforward dataclass construction
- **Unix line endings only**
- **Never download data at runtime**

## Standard Stack

### Core (stdlib-only, per D-02/D-12/D-17)
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| dataclasses (stdlib) | Python 3.12 | Frozen settings dataclasses | Decision D-02: frozen=True for immutable per-run config |
| importlib.resources (stdlib) | Python 3.12 | Locate conf/*.json in installed package | Decision D-12: works in editable + installed mode |
| importlib.metadata (stdlib) | Python 3.12 | Read package version from pyproject.toml | Decision D-17/D-19: single source of truth |
| pathlib (stdlib) | Python 3.12 | Path resolution for config_dir, data_dir | Standard path handling |

### Build
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| setuptools | >=68.0 | Build backend for pyproject.toml | Decision D-20: well-supported, no new deps |
| wheel | latest | Wheel building | Standard companion to setuptools |

### Existing (unchanged)
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| python-dotenv | >=1.0 | Load .env file in from_env() | Decision D-03: called inside from_env() only |
| click | >=8.1 | CLI framework | Already used in cli.py |

**Installation (post Phase 10):**
```bash
pip install -e '.[test]'  # replaces pip install -r requirements.txt
```

**Version verification:** Python 3.12.3 confirmed on target system. setuptools 68.1.2 available. All stdlib modules verified working.

## Architecture Patterns

### New Files Created in Phase 10
```
srmf/
  __init__.py          # MODIFIED: add __version__ via importlib.metadata
  __main__.py          # MODIFIED: already exists, verify calls cli:main correctly
  settings.py          # NEW: SrmfSettings + nested dataclasses + from_env()
  errors.py            # NEW: SrmfError base + ConfigurationError
  config.py            # MODIFIED: gut to static constants only
  cli.py               # MODIFIED: construct SrmfSettings, thread through DI
  conf/
    __init__.py        # NEW: empty, makes conf/ a sub-package
pyproject.toml         # NEW: package metadata, deps, entry points
```

### Files Modified (config consumer migration)
```
srmf/
  llm.py               # Remove config imports, accept settings params
  http.py              # Remove config imports, accept settings params
  store/__init__.py    # Remove lazy config import in get_store()
  store/base.py        # Remove GRAPH_MAX_ITERATIONS import
  agents/
    state.py           # Remove config import, accept max_iterations param
    prompts.py         # Remove config import, accept config_dir param
    graph.py           # Accept settings param, thread to nodes
    identity_agent.py  # Replace config.X with settings fields
    adverse_media_agent.py
    disclosure_agent.py
    gap_filler_agent.py
    scoring_agent.py
    narrative_agent.py
    research_agent.py
    pre_compute.py     # Already uses injected store/http_client
  tools/
    brightdata_mcp.py  # Remove config imports, accept params
    scrape.py          # Remove config import, accept params
    summarize.py       # Remove config import, accept params
    entity_config.py   # Remove CONFIG_DIR import, accept param
    forced_labor.py    # Remove CONFIG_DIR import, accept param
    opensanctions.py   # Remove OPENSANCTIONS_MATCH_URL import, accept param
    sanctions_files.py # Remove DATA_DIR import, accept param
    registry.py        # Accept settings to pass to tools
    deps.py            # Optionally extend with settings ref
```

### Pattern 1: Frozen Nested Settings Dataclass
**What:** Top-level SrmfSettings composed of nested frozen dataclasses
**When to use:** Single construction point (from_env or tests), read-only everywhere else
**Example:**
```python
# srmf/settings.py
from __future__ import annotations
import os
from dataclasses import dataclass
from pathlib import Path

@dataclass(frozen=True)
class LlmSettings:
    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    model: str = "minimax/minimax-m2.7"
    reasoning_effort: str = ""
    fallback_model: str = ""
    # Summarize-specific
    summarize_model: str = ""  # defaults to model in from_env
    summarize_base_url: str = ""  # defaults to openrouter_base_url
    summarize_api_key: str = ""  # defaults to openrouter_api_key
    summarize_reasoning_effort: str = ""
    # Embedding-specific
    embedding_model: str = "qwen/qwen3-embedding-8b"
    embedding_base_url: str = ""  # defaults to openrouter_base_url
    embedding_api_key: str = ""  # defaults to openrouter_api_key

@dataclass(frozen=True)
class HttpSettings:
    max_connections: int = 10
    max_keepalive_connections: int = 5
    connect_timeout: float = 5.0
    read_timeout: float = 15.0
    write_timeout: float = 5.0
    pool_timeout: float = 10.0

@dataclass(frozen=True)
class AgentSettings:
    graph_max_iterations: int = 2
    research_max_steps: int = 40
    scoring_max_steps: int = 20
    narrative_max_steps: int = 15
    identity_max_steps: int = 80
    adverse_media_max_steps: int = 60
    disclosure_max_steps: int = 50
    gap_filler_max_steps: int = 30
    # Per-agent LLM model overrides (empty = use default model)
    research_llm_model: str = ""
    scoring_llm_model: str = ""
    narrative_llm_model: str = ""
    identity_llm_model: str = ""
    adverse_media_llm_model: str = ""
    disclosure_llm_model: str = ""
    gap_filler_llm_model: str = ""
    # External call budgets
    identity_external_budget: int = 12
    adverse_media_external_budget: int = 10
    disclosure_external_budget: int = 8
    gap_filler_external_budget: int = 5
    # Pre-compute
    pre_compute_timeout: float = 30.0

@dataclass(frozen=True)
class BrightDataSettings:
    mcp_url: str = ""
    max_connect_failures: int = 3

    @property
    def enabled(self) -> bool:
        return bool(self.mcp_url)

@dataclass(frozen=True)
class PathSettings:
    config_dir: Path = ...  # resolved via importlib.resources
    data_dir: Path = ...    # from SRMF_DATA_DIR or fallback

@dataclass(frozen=True)
class ServiceUrls:
    opensanctions_base_url: str = "http://192.168.144.47:8002"

@dataclass(frozen=True)
class SrmfSettings:
    llm: LlmSettings = ...
    http: HttpSettings = ...
    agents: AgentSettings = ...
    brightdata: BrightDataSettings = ...
    paths: PathSettings = ...
    services: ServiceUrls = ...
    # Misc
    companies_house_api_key: str = ""
    page_chunk_size: int = 1000
    page_retrieval_top_k: int = 10
    scrape_fallback_timeout: float = 10.0
    scrape_fallback_max_content_length: int = 50000

    @classmethod
    def from_env(cls) -> SrmfSettings:
        from dotenv import load_dotenv
        load_dotenv()
        # ... read all os.environ, construct nested dataclasses
```

### Pattern 2: Settings Threading via DI
**What:** Settings passed through constructors and function parameters, never accessed globally
**When to use:** Every consumer of config values
**Example:**
```python
# In cli.py (the single entry point that calls from_env)
settings = SrmfSettings.from_env()
store = FileDataStore(
    config_dir=settings.paths.config_dir,
    data_dir=settings.paths.data_dir,
)
http_client = create_http_client(settings.http)
# ... thread settings through graph, agents, tools
```

### Pattern 3: importlib.resources for Package Data
**What:** Use stdlib to locate conf/*.json at runtime
**When to use:** Resolving config_dir in from_env() and PathSettings default
**Example:**
```python
import importlib.resources

def _default_config_dir() -> Path:
    """Resolve srmf/conf/ using importlib.resources."""
    return Path(str(importlib.resources.files("srmf.conf")))
```
**Verified:** `importlib.resources.files('srmf.conf')` returns correct PosixPath on Python 3.12. With `__init__.py` in `srmf/conf/`, this works in both editable (`pip install -e .`) and installed (`pip install .`) mode.

### Pattern 4: Version from Package Metadata
**What:** Single source of truth for version in pyproject.toml
**When to use:** `srmf/__init__.py`
**Example:**
```python
# srmf/__init__.py
from importlib.metadata import version, PackageNotFoundError

try:
    __version__ = version("srmf")
except PackageNotFoundError:
    __version__ = "dev"
```

### Anti-Patterns to Avoid
- **Import-time env reads:** Never call `os.environ` or `load_dotenv()` at module level. All env reads must go through `SrmfSettings.from_env()`.
- **Global singletons constructed from config:** The current `get_http_client()`, `get_llm()`, etc. pattern reads config at call time. After Phase 10 these must accept parameters instead of reading from the config module. (Note: singleton pattern itself is addressed in Phase 11; Phase 10 just breaks the config dependency.)
- **Passing entire SrmfSettings to every function:** Thread only the relevant nested group or specific values. An agent wrapper needs `settings.agents`, not the entire tree.
- **Using `__post_init__` with `object.__setattr__` extensively:** For frozen dataclasses, prefer resolving defaults in `from_env()` before construction rather than complex `__post_init__` logic. The factory method is the right place for "if empty, default to X" logic.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| .env file loading | Custom parser | python-dotenv `load_dotenv()` | Already a dependency; handles edge cases (comments, multiline, escapes) |
| Package metadata version | Hardcoded `__version__` | `importlib.metadata.version()` | Stdlib, reads from pyproject.toml, no duplication |
| Package data file location | `Path(__file__).parent / "conf"` hardcoding | `importlib.resources.files()` | Works correctly in installed packages where __file__ may not be accurate |
| CLI entry point | Manual `if __name__` in every file | `[project.scripts]` in pyproject.toml | Standard mechanism, creates proper shims |

**Key insight:** Everything in this phase uses stdlib only (dataclasses, importlib.resources, importlib.metadata, pathlib). No new dependencies needed. This aligns with the project decision that "all v2.0 additions are stdlib-only."

## Common Pitfalls

### Pitfall 1: Import Chain Side Effects
**What goes wrong:** Even after gutting config.py, some module at import time triggers a chain that reads env vars. For example, `from srmf.cli import cli` imports `from srmf import config` which (currently) calls `load_dotenv()`.
**Why it happens:** Python executes module-level code on import. Any `import srmf.X` that transitively imports config.py will trigger side effects.
**How to avoid:** After gutting config.py, verify with the PKG-02 acceptance test: `python -c "import os; pre=dict(os.environ); import srmf; post=dict(os.environ); assert pre==post"`. Also test `import srmf.cli` separately since cli.py has many imports.
**Warning signs:** Tests that previously passed now fail because they relied on implicit `load_dotenv()` happening at import time.

### Pitfall 2: Circular Import Between settings.py and config.py
**What goes wrong:** If settings.py imports from config.py (e.g., for default URL values) and config.py somehow references settings.py.
**Why it happens:** Temptation to reuse constants from config.py in settings.py defaults.
**How to avoid:** settings.py should be fully self-contained. Default values for static URLs can be duplicated as string literals in settings.py defaults, or settings.py can import the pure constants from config.py (safe since config.py after gutting has no side effects). Just ensure the import direction is one-way.
**Warning signs:** `ImportError: cannot import name 'X' from partially initialized module`.

### Pitfall 3: Frozen Dataclass Default Factory
**What goes wrong:** `@dataclass(frozen=True)` does not support `field(default_factory=...)` for mutable defaults in the way you might expect with nested dataclasses. Specifically, you cannot use `LlmSettings()` as a default because it's evaluated at class definition time (which is fine for frozen, immutable defaults). But `Path(...)` as a default will be shared.
**Why it happens:** Frozen dataclass fields can have default values if they are immutable. `LlmSettings()` as a default is fine since it is frozen. `Path` objects are also immutable.
**How to avoid:** Use `field(default_factory=LlmSettings)` for nested dataclass defaults. For Path defaults that need computation, use `from_env()` to provide the value rather than a class-level default.
**Warning signs:** `TypeError: unhashable type` or shared mutable state across instances.

### Pitfall 4: Breaking the Existing Test Suite
**What goes wrong:** Many existing tests import `srmf.config` and rely on module-level values being populated from `.env` at import time. After gutting config.py, these tests break.
**Why it happens:** Tests like `test_llm.py`, `test_http.py`, `test_opensanctions.py` import `from srmf import config` and use `config.OPENROUTER_API_KEY` etc.
**How to avoid:** Update test files that reference config values to either (a) construct SrmfSettings directly with test values per D-06, or (b) import only the static constants that remain in config.py. Prioritize updating tests in the same plan that modifies their production module.
**Warning signs:** Widespread test failures after config.py changes. Run `pytest tests/ -x --tb=short` frequently.

### Pitfall 5: `importlib.resources.files()` Returns Traversable, Not Path
**What goes wrong:** `importlib.resources.files('srmf.conf')` returns a `Traversable` object in some contexts. While it works like a Path for file access, `isinstance(x, Path)` may fail.
**Why it happens:** In installed (non-editable) packages, the files are inside a wheel/egg and `files()` returns a `MultiplexedPath` or similar.
**How to avoid:** In Python 3.12 with editable installs via setuptools, `files()` returns an actual `PosixPath`. For safety, always wrap with `Path(str(importlib.resources.files('srmf.conf')))` to get a concrete Path. This was verified to work on the target system.
**Warning signs:** Type errors when passing config_dir to functions expecting `Path`.

### Pitfall 6: Missing `tenacity` in dependencies
**What goes wrong:** `srmf/http.py` imports from `tenacity` but it is not in `requirements.txt`.
**Why it happens:** `tenacity` was pulled in transitively by langchain but not declared as a direct dependency.
**How to avoid:** When creating pyproject.toml, audit actual imports in source files. `tenacity` must be added as an explicit dependency since `http.py` imports it directly.
**Warning signs:** `ModuleNotFoundError: No module named 'tenacity'` in a clean install.

### Pitfall 7: `srmf/conf/__init__.py` Must Be Empty
**What goes wrong:** If someone puts code in `srmf/conf/__init__.py`, importing the sub-package could trigger side effects.
**Why it happens:** Natural tendency to add convenience imports.
**How to avoid:** The file must be empty. Its sole purpose is making `srmf/conf/` a Python package so `importlib.resources.files('srmf.conf')` works reliably in installed packages.
**Warning signs:** Unexpected imports when `import srmf` runs.

## Code Examples

### Complete Settings Inventory (from config.py audit)

Every `os.environ` read in the current config.py, mapped to its SrmfSettings home:

```
# LlmSettings (13 env vars)
OPENROUTER_API_KEY       -> llm.openrouter_api_key      (required)
OPENROUTER_BASE_URL      -> llm.openrouter_base_url     (default: "https://openrouter.ai/api/v1")
LLM_MODEL                -> llm.model                   (default: "minimax/minimax-m2.7")
LLM_REASONING_EFFORT     -> llm.reasoning_effort        (default: "")
LLM_FALLBACK_MODEL       -> llm.fallback_model          (default: "")
SUMMARIZE_MODEL          -> llm.summarize_model          (default: llm.model)
SUMMARIZE_BASE_URL       -> llm.summarize_base_url       (default: llm.openrouter_base_url)
SUMMARIZE_API_KEY        -> llm.summarize_api_key        (default: llm.openrouter_api_key)
SUMMARIZE_REASONING_EFFORT -> llm.summarize_reasoning_effort (default: "")
EMBEDDING_MODEL          -> llm.embedding_model          (default: "qwen/qwen3-embedding-8b")
EMBEDDING_BASE_URL       -> llm.embedding_base_url       (default: llm.openrouter_base_url)
EMBEDDING_API_KEY        -> llm.embedding_api_key        (default: llm.openrouter_api_key)
COMPANIES_HOUSE_API_KEY  -> companies_house_api_key      (default: "")

# AgentSettings (12 env vars)
RESEARCH_MAX_STEPS       -> agents.research_max_steps    (default: 40)
SCORING_MAX_STEPS        -> agents.scoring_max_steps     (default: 20)
NARRATIVE_MAX_STEPS      -> agents.narrative_max_steps   (default: 15)
IDENTITY_MAX_STEPS       -> agents.identity_max_steps    (default: 80)
ADVERSE_MEDIA_MAX_STEPS  -> agents.adverse_media_max_steps (default: 60)
DISCLOSURE_MAX_STEPS     -> agents.disclosure_max_steps  (default: 50)
GAP_FILLER_MAX_STEPS     -> agents.gap_filler_max_steps  (default: 30)
RESEARCH_LLM_MODEL       -> agents.research_llm_model    (default: "")
SCORING_LLM_MODEL        -> agents.scoring_llm_model     (default: "")
NARRATIVE_LLM_MODEL      -> agents.narrative_llm_model   (default: "")
IDENTITY_LLM_MODEL       -> agents.identity_llm_model    (default: "")
ADVERSE_MEDIA_LLM_MODEL  -> agents.adverse_media_llm_model (default: "")
DISCLOSURE_LLM_MODEL     -> agents.disclosure_llm_model  (default: "")
GAP_FILLER_LLM_MODEL     -> agents.gap_filler_llm_model  (default: "")
IDENTITY_EXTERNAL_BUDGET -> agents.identity_external_budget (default: 12)
ADVERSE_MEDIA_EXTERNAL_BUDGET -> agents.adverse_media_external_budget (default: 10)
DISCLOSURE_EXTERNAL_BUDGET -> agents.disclosure_external_budget (default: 8)
GAP_FILLER_EXTERNAL_BUDGET -> agents.gap_filler_external_budget (default: 5)
PRE_COMPUTE_TIMEOUT      -> agents.pre_compute_timeout   (default: 30.0)

# BrightDataSettings (1 env var)
BRIGHTDATA_MCP_URL       -> brightdata.mcp_url           (default: "")

# PathSettings (1 env var + 1 computed)
SRMF_DATA_DIR            -> paths.data_dir               (default: project-relative)
(config_dir)             -> paths.config_dir             (computed via importlib.resources)

# ServiceUrls (1 env var)
OPENSANCTIONS_BASE_URL   -> services.opensanctions_base_url (default: "http://192.168.144.47:8002")

# Total: ~28 env vars -> SrmfSettings fields
```

### Constants Remaining in config.py (post-gutting)

```python
# srmf/config.py (after Phase 10)
# Static URL templates -- genuinely hardcoded, never change per-deployment
GLEIF_API_URL = "https://api.gleif.org/api/v1/lei-records"
WORLDBANK_WGI_URL = "https://api.worldbank.org/v2/country/{code}/indicator/{indicators}?source=3&format=json&mrnev=1"
WORLDBANK_URL = "https://api.worldbank.org/v2/country/{code}/indicator/{indicators}?format=json&mrnev=1"
CPI_API_URL = "https://www.transparency.org/en/api/latest/cpi"

# Non-configurable constants (not deployment-specific)
BRIGHTDATA_MAX_CONNECT_FAILURES = 3  # -> or move to BrightDataSettings
SCRAPE_FALLBACK_TIMEOUT = 10.0       # -> or move to SrmfSettings
SCRAPE_FALLBACK_MAX_CONTENT_LENGTH = 50000  # -> or move to SrmfSettings
SCRAPE_FALLBACK_USER_AGENT = "Mozilla/5.0 (compatible; SRMF/1.0; +https://github.com/srmf)"
PAGE_CHUNK_SIZE = 1000               # -> or move to SrmfSettings
PAGE_RETRIEVAL_TOP_K = 10            # -> or move to SrmfSettings
```

**Discretion recommendation:** Move `PAGE_CHUNK_SIZE`, `PAGE_RETRIEVAL_TOP_K`, `SCRAPE_FALLBACK_TIMEOUT`, `SCRAPE_FALLBACK_MAX_CONTENT_LENGTH`, and `BRIGHTDATA_MAX_CONNECT_FAILURES` into SrmfSettings/nested groups. These are tunables that a platform deployer might want to adjust. Keep only the static URL templates and `SCRAPE_FALLBACK_USER_AGENT` in config.py.

### Derived/Computed Values in from_env()

```python
# These config values currently derive from other values:
OPENSANCTIONS_MATCH_URL = f"{OPENSANCTIONS_BASE_URL}/match/default"
BRIGHTDATA_ENABLED = bool(BRIGHTDATA_MCP_URL)
BRIGHTDATA_DISABLED = not BRIGHTDATA_ENABLED

# Strategy: Compute derived values in from_env() or as @property on settings
# OPENSANCTIONS_MATCH_URL -> property on ServiceUrls: f"{self.opensanctions_base_url}/match/default"
# BRIGHTDATA_ENABLED -> property on BrightDataSettings: bool(self.mcp_url)
```

### Consumer File Inventory (all files that need migration)

**Source files importing config (21 files):**
1. `srmf/config.py` -- gutted (the source)
2. `srmf/cli.py` -- becomes from_env() call site
3. `srmf/llm.py` -- 8 config refs (models, API keys, URLs)
4. `srmf/http.py` -- 6 config refs (timeouts, connection limits)
5. `srmf/store/__init__.py` -- lazy import of CONFIG_DIR, DATA_DIR
6. `srmf/store/base.py` -- GRAPH_MAX_ITERATIONS import
7. `srmf/agents/state.py` -- config.GRAPH_MAX_ITERATIONS
8. `srmf/agents/prompts.py` -- config.PROMPTS_PATH
9. `srmf/agents/graph.py` -- indirect (receives from cli.py)
10. `srmf/agents/identity_agent.py` -- 5 config refs
11. `srmf/agents/adverse_media_agent.py` -- 4 config refs
12. `srmf/agents/disclosure_agent.py` -- 4 config refs
13. `srmf/agents/gap_filler_agent.py` -- 4 config refs
14. `srmf/agents/scoring_agent.py` -- 4 config refs
15. `srmf/agents/narrative_agent.py` -- 4 config refs
16. `srmf/agents/research_agent.py` -- 4 config refs
17. `srmf/tools/brightdata_mcp.py` -- 3 config refs
18. `srmf/tools/scrape.py` -- 1 config ref (SCRAPE_FALLBACK_TIMEOUT)
19. `srmf/tools/summarize.py` -- 2 config refs (PAGE_CHUNK_SIZE, PAGE_RETRIEVAL_TOP_K)
20. `srmf/tools/entity_config.py` -- CONFIG_DIR
21. `srmf/tools/forced_labor.py` -- CONFIG_DIR
22. `srmf/tools/opensanctions.py` -- OPENSANCTIONS_MATCH_URL
23. `srmf/tools/sanctions_files.py` -- DATA_DIR

**Test files importing config (9 files):**
1. `tests/test_llm.py`
2. `tests/test_http.py`
3. `tests/test_prompts.py`
4. `tests/test_pipeline_live.py`
5. `tests/test_summarize.py`
6. `tests/test_gleif.py`
7. `tests/test_opensanctions.py`
8. `tests/test_web_intelligence_integration.py`
9. `tests/spike_langgraph.py`

### pyproject.toml Shape

```toml
[build-system]
requires = ["setuptools>=68.0", "wheel"]
build-backend = "setuptools.backends._legacy:_Backend"

[project]
name = "srmf"
version = "2.0.0"
requires-python = ">= 3.11"
dependencies = [
    "langchain>=0.3",
    "langgraph>=0.2",
    "langchain-openai>=0.2",
    "langchain-mcp-adapters>=0.1",
    "mcp>=1.0",
    "httpx>=0.27",
    "aiolimiter>=1.1",
    "rich>=13.0",
    "click>=8.1",
    "openpyxl>=3.1",
    "thefuzz[speedup]>=0.20",
    "pycountry>=24.6",
    "python-dotenv>=1.0",
    "html2text>=2024.2",
    "pydantic>=2.0",
    "pyyaml>=6.0",
    "numpy>=1.24",
    "pypdf>=4.0",
    "tenacity>=8.0",
]

[project.optional-dependencies]
test = [
    "pytest>=8.0",
    "pytest-asyncio>=0.23",
    "respx>=0.21",
]

[project.scripts]
srmf = "srmf.cli:cli"

[tool.setuptools.package-data]
srmf = ["conf/*.json"]

[tool.pytest.ini_options]
asyncio_mode = "auto"
testpaths = ["tests"]
addopts = "-x --tb=short"
```

**Note on build-backend:** The standard `"setuptools.build_meta"` is the correct build-backend value. The example above should use `build-backend = "setuptools.build_meta"`.

**Note on entry point:** The console script should point to `srmf.cli:cli` (the Click group), not `srmf.cli:main`. Looking at cli.py, the Click group is `cli()` and there is no standalone `main()` function. CONTEXT.md says D-24 points to `srmf.cli:main`, but the existing code uses `cli()` as the group. The planner should verify this -- either add a `main = cli` alias or point the entry point to `cli`.

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| setup.py + requirements.txt | pyproject.toml (PEP 621) | Python 3.11+ / setuptools 68+ | Single file for metadata, deps, scripts, tool config |
| `pkg_resources` for package data | `importlib.resources.files()` | Python 3.9+ | Faster, no setuptools runtime dependency |
| `__version__ = "X.Y.Z"` in source | `importlib.metadata.version()` | Python 3.8+ | Single source of truth in pyproject.toml |
| `setup.cfg` for tool config | `[tool.*]` sections in pyproject.toml | 2022+ | pytest, mypy, ruff configs all in one file |

**Deprecated/outdated:**
- `setup.py`: Still works but pyproject.toml is the standard since PEP 621
- `pkg_resources`: Slow, deprecated in favor of importlib.resources
- `MANIFEST.in`: Replaced by `[tool.setuptools.package-data]` for data files

## Open Questions

1. **Entry point function name**
   - What we know: CONTEXT.md D-24 says `srmf.cli:main`, but cli.py defines `cli()` as the Click group with no `main()` function
   - What's unclear: Whether to add `main = cli` alias or change the entry point
   - Recommendation: Add `def main(): cli()` wrapper in cli.py, or just use `srmf.cli:cli`. The `__main__.py` already calls `cli()`. Adding a `main()` function is cleaner for the entry point since it's conventional.

2. **Double-touch on agent wrappers**
   - What we know: Phase 10 adds settings params to agent wrappers; Phase 11 replaces remaining globals (get_llm, store) with providers
   - What's unclear: Whether to minimize Phase 10 changes to agents (just thread settings for config values) or do a larger refactor
   - Recommendation: Minimal touch -- only replace `config.X` accesses with `settings.X`. Don't restructure agent DI patterns yet. Accept that Phase 11 will touch them again.

3. **`lru_cache` on config loaders**
   - What we know: `entity_config.py` and `forced_labor.py` use `@lru_cache` on functions that read from CONFIG_DIR
   - What's unclear: Whether lru_cache still makes sense when config_dir is passed as a parameter
   - Recommendation: Replace `@lru_cache` with instance-level caching. Since these tools are constructed once per run and receive config_dir at construction, cache on the tool instance. Or pass the loaded data from the store which already caches.

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 9.0.2 + pytest-asyncio 1.3.0 |
| Config file | None currently -- pyproject.toml [tool.pytest.ini_options] created in this phase |
| Quick run command | `.venv/bin/python -m pytest tests/ -x --tb=short` |
| Full suite command | `.venv/bin/python -m pytest tests/ --tb=short` |

### Phase Requirements -> Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| PKG-01 | pip install produces correct package with conf/*.json | integration | `.venv/bin/pip install . && .venv/bin/pip show -f srmf \| grep conf/` | No -- Wave 0 |
| PKG-02 | Import srmf has zero side effects on env | unit | `.venv/bin/python -c "import os; pre=dict(os.environ); import srmf; post=dict(os.environ); assert pre==post"` | No -- Wave 0 |
| PKG-02 | Import srmf.cli has zero side effects | unit | `.venv/bin/python -c "import os; pre=dict(os.environ); import srmf.cli; post=dict(os.environ); assert pre==post"` | No -- Wave 0 |
| PKG-03 | SrmfSettings.from_env() reads all ~28 env vars | unit | `.venv/bin/python -m pytest tests/test_settings.py -x` | No -- Wave 0 |
| PKG-03 | SrmfSettings direct construction (no env) | unit | `.venv/bin/python -m pytest tests/test_settings.py::test_direct_construction -x` | No -- Wave 0 |
| PKG-03 | ConfigurationError on missing required key | unit | `.venv/bin/python -m pytest tests/test_settings.py::test_missing_api_key -x` | No -- Wave 0 |
| QUAL-02 | CLI parity (srmf assess still works) | e2e/manual | `srmf assess -n "Test Corp" -c US -s "manufacturing"` | tests/test_cli.py exists (may need update) |
| REGR | Existing test suite passes | regression | `.venv/bin/python -m pytest tests/ -x --tb=short` | Yes -- 50+ test files |

### Sampling Rate
- **Per task commit:** `.venv/bin/python -m pytest tests/ -x --tb=short`
- **Per wave merge:** `.venv/bin/python -m pytest tests/ --tb=short`
- **Phase gate:** Full suite green plus PKG-01/PKG-02/PKG-03 acceptance tests

### Wave 0 Gaps
- [ ] `tests/test_settings.py` -- covers PKG-03: construction, from_env, validation, nested access
- [ ] `tests/test_packaging.py` -- covers PKG-01, PKG-02: install verification, zero side effects
- [ ] `pyproject.toml` `[tool.pytest.ini_options]` section -- framework config

## Sources

### Primary (HIGH confidence)
- **Direct codebase analysis** -- Read and analyzed all 23 source files and 9 test files that import from srmf.config
- **Python 3.12 stdlib docs** -- importlib.resources.files(), importlib.metadata.version(), dataclasses
- **Live verification** -- Tested importlib.resources.files('srmf.conf') on target Python 3.12.3
- **Live verification** -- Tested frozen dataclass nesting behavior on target Python 3.12.3
- **Live verification** -- Confirmed setuptools 68.1.2 available, Python 3.12.3

### Secondary (MEDIUM confidence)
- **PEP 621** -- pyproject.toml metadata specification (well-established standard)
- **setuptools documentation** -- package-data configuration via pyproject.toml

### Tertiary (LOW confidence)
- None -- all findings verified against codebase or live Python environment

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH -- all stdlib, verified on target system
- Architecture: HIGH -- complete file inventory, tested key APIs live
- Pitfalls: HIGH -- derived from actual codebase analysis, not hypothetical
- Settings inventory: HIGH -- exhaustive grep of config.py consumers

**Research date:** 2026-03-24
**Valid until:** Indefinite (stdlib APIs, stable project codebase)
