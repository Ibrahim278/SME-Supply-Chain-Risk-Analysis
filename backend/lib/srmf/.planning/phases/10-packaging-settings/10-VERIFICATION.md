---
phase: 10-packaging-settings
verified: 2026-03-24T09:15:00Z
status: human_needed
score: 3/4 must-haves verified
human_verification:
  - test: "Run srmf assess -n 'Test Corp' -c US -s 'manufacturing' and verify report generation"
    expected: "Pipeline completes and produces markdown + JSON report in data/assessments/"
    why_human: "Requires live OpenRouter, OpenSanctions, and BrightData services; cannot verify programmatically without external dependencies"
---

# Phase 10: Packaging & Settings Verification Report

**Phase Goal:** SRMF is safely importable as a Python package without mutating the host environment, with all configuration centralized in an explicit settings object
**Verified:** 2026-03-24T09:15:00Z
**Status:** human_needed
**Re-verification:** No -- initial verification

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | `pip install .` succeeds and `pip show -f srmf` lists conf/risk_framework.json, conf/source_catalog.json, conf/prompts.json as package data | VERIFIED | `pip show srmf` reports Version: 2.0.0; `importlib.resources.files("srmf.conf")` locates all 3 JSON files; pyproject.toml contains `srmf = ["conf/*.json"]` in [tool.setuptools.package-data] |
| 2 | `python -c "import os; pre=dict(os.environ); import srmf; post=dict(os.environ); assert pre==post"` passes -- zero side effects | VERIFIED | Command passes; subprocess-isolated test in test_packaging.py also passes; zero `os.environ` reads and zero `load_dotenv` calls anywhere in srmf/ outside of `settings.py:from_env()` and the lazy `config.py:__getattr__` shim |
| 3 | SrmfSettings dataclass holds all ~40 settings with typed fields, and `SrmfSettings.from_env()` is the only path that reads environment variables | VERIFIED | 48 leaf-level settings fields across 7 frozen dataclasses (LlmSettings: 12, HttpSettings: 6, AgentSettings: 20, BrightDataSettings: 2, PathSettings: 2, ServiceUrls: 1, SrmfSettings top-level: 5); `from_env()` is the sole env-reading path; zero `os.environ` reads outside `settings.py:from_env()` confirmed via grep |
| 4 | `srmf assess` CLI command still works end-to-end after packaging changes (no regression) | NEEDS HUMAN | CLI help works (`python -m srmf --help` prints assess command); 614 tests pass; but actual end-to-end assessment requires live external services (OpenRouter, OpenSanctions, BrightData) |

**Score:** 3/4 truths verified (1 needs human)

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `pyproject.toml` | Package metadata, dependencies, entry points, package-data, pytest config | VERIFIED | Contains name="srmf", version="2.0.0", 19 runtime deps including tenacity, `srmf = "srmf.cli:cli"` entry point, `srmf = ["conf/*.json"]` package-data, pytest config with asyncio_mode="auto" |
| `srmf/errors.py` | SrmfError base + ConfigurationError | VERIFIED | 14 lines; exports SrmfError(Exception) and ConfigurationError(SrmfError) |
| `srmf/settings.py` | SrmfSettings + 6 nested frozen dataclasses + from_env() | VERIFIED | 234 lines; 7 frozen dataclasses, from_env() classmethod reads ~28 env vars with defaults and derived defaults |
| `srmf/conf/__init__.py` | Empty sub-package marker for importlib.resources | VERIFIED | Exists as empty file (1 line) |
| `srmf/__init__.py` | __version__ from importlib.metadata | VERIFIED | 7 lines; reads version via `importlib.metadata.version("srmf")` with PackageNotFoundError fallback to "dev"; does NOT import from config or settings |
| `srmf/__main__.py` | main() wrapper for python -m srmf | VERIFIED | 10 lines; has main() calling cli() |
| `srmf/config.py` | Static URL constants only -- no env reads | VERIFIED | 5 static constants (GLEIF_API_URL, WORLDBANK_WGI_URL, WORLDBANK_URL, CPI_API_URL, SCRAPE_FALLBACK_USER_AGENT) + backward-compat __getattr__ shims (lazy, no import-time side effects); zero `import os`, zero `load_dotenv` at module level |
| `srmf/cli.py` | Settings construction and DI wiring entry point | VERIFIED | Contains `SrmfSettings.from_env()` on line 239; threads `settings.llm` to get_llm/get_summarize_llm/get_embeddings, `settings.http` to get_http_client, `settings.paths` to FileDataStore, `settings=settings` to ToolDeps, build_toolsets, build_graph |
| `srmf/llm.py` | LLM factory accepting LlmSettings | VERIFIED | All functions (create_llm, get_llm, get_summarize_llm, create_embeddings, get_embeddings) accept `LlmSettings` as first parameter; zero config imports |
| `srmf/http.py` | HTTP client factory accepting HttpSettings | VERIFIED | get_http_client accepts `HttpSettings | None` parameter; zero config imports |
| `srmf/tools/deps.py` | ToolDeps with settings field | VERIFIED | Contains `settings: SrmfSettings | None = None` field |
| `srmf/tools/registry.py` | build_toolsets accepting settings parameter | VERIFIED | `build_toolsets(deps, *, settings: SrmfSettings | None = None)` with brightdata_mcp.configure() and scrape.configure() calls |
| `srmf/agents/graph.py` | build_graph accepting settings and threading to agents | VERIFIED | `build_graph(*, ..., settings: Any = None)` passes `settings=settings` to all 7 partial() bindings |
| `srmf/agents/state.py` | max_iterations in PipelineState, not config import | VERIFIED | `max_iterations: int` in PipelineState TypedDict; `initial_state()` accepts `max_iterations: int = 2` parameter; `route_after_scoring` reads from `state.get("max_iterations", 2)` |
| `srmf/agents/prompts.py` | load_prompt accepting config_dir parameter | VERIFIED | `load_prompt(agent_name, variables, *, config_dir: Path | None = None)` with importlib.resources default |
| `tests/test_packaging.py` | PKG-01 and PKG-02 acceptance tests | VERIFIED | 9 tests including subprocess-isolated zero side-effect tests, importlib.resources package data checks, error hierarchy, version, pip show |
| `tests/test_settings.py` | PKG-03 acceptance tests | VERIFIED | 12 tests covering direct construction, from_env, missing API key, derived defaults, frozen enforcement, config_dir resolution, BrightData enabled property, ServiceUrls match_url property, agent settings fields, agent overrides |

### Key Link Verification

| From | To | Via | Status | Details |
|------|----|-----|--------|---------|
| `srmf/settings.py` | `srmf/errors.py` | `from srmf.errors import ConfigurationError` | VERIFIED | Line 16: `from srmf.errors import ConfigurationError`; used in from_env() line 150-152 |
| `srmf/__init__.py` | `pyproject.toml` | `importlib.metadata.version("srmf")` reads version from installed package | VERIFIED | Line 2: `from importlib.metadata import PackageNotFoundError, version`; line 5: `__version__ = version("srmf")` |
| `srmf/settings.py` | `srmf/conf/__init__.py` | `importlib.resources.files('srmf.conf')` | VERIFIED | Line 21: `Path(str(importlib.resources.files("srmf.conf")))` |
| `srmf/cli.py` | `srmf/settings.py` | `SrmfSettings.from_env()` call | VERIFIED | Line 34: `from srmf.settings import SrmfSettings`; line 239: `settings = SrmfSettings.from_env()` |
| `srmf/cli.py` | `srmf/llm.py` | passes settings.llm to get_llm/get_summarize_llm/get_embeddings | VERIFIED | Lines 258-260: `get_llm(settings.llm)`, `get_summarize_llm(settings.llm)`, `get_embeddings(settings.llm)` |
| `srmf/cli.py` | `srmf/http.py` | passes settings.http to get_http_client | VERIFIED | Line 254: `get_http_client(settings.http)` |
| `srmf/tools/registry.py` | `srmf/tools/deps.py` | ToolDeps carries settings into tools | VERIFIED | Line 93: `effective_settings = deps.settings or settings` |
| `srmf/agents/graph.py` | All 7 agent wrappers | `partial(run_X, ..., settings=settings)` | VERIFIED | Lines 72-114: all 7 node partials include `settings=settings` |
| `tests/test_llm.py` | `srmf/llm.py` | Tests pass LlmSettings to get_llm | VERIFIED | Summary confirms LlmSettings fixture used in all factory calls |
| `tests/test_http.py` | `srmf/http.py` | Tests pass HttpSettings to get_http_client | VERIFIED | Summary confirms HttpSettings() direct construction |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Zero import side effects | `python -c "import os; pre=dict(os.environ); import srmf; post=dict(os.environ); assert pre==post"` | Assertion passes | PASS |
| SrmfSettings direct construction | `python -c "from srmf.settings import SrmfSettings; s = SrmfSettings(); print(s.llm.model)"` | Prints `minimax/minimax-m2.7` | PASS |
| Package data accessible | `python -c "import importlib.resources; f = importlib.resources.files('srmf.conf'); print((f/'risk_framework.json').read_text()[:50])"` | Reads file content | PASS |
| CLI entry point | `python -m srmf --help` | Prints help with `assess` command | PASS |
| Package version | `python -c "from srmf import __version__; print(__version__)"` | Prints `2.0.0` | PASS |
| Error hierarchy | `python -c "from srmf.errors import ConfigurationError, SrmfError; assert issubclass(ConfigurationError, SrmfError)"` | Assertion passes | PASS |
| Frozen enforcement | `python -c "from srmf.settings import SrmfSettings; s = SrmfSettings(); s.page_chunk_size = 999"` | Raises FrozenInstanceError | PASS |
| Full test suite | `pytest tests/ --tb=short -q` | 614 passed in 10.74s | PASS |
| No env-derived config imports in srmf/ | `grep -rn "from srmf import config" srmf/ \| grep -v config.py` | Zero hits | PASS |
| No os.environ outside settings.py | `grep -rn "os.environ" srmf/ \| grep -v config.py \| grep -v settings.py` | Zero hits | PASS |
| requirements.txt removed | `ls requirements.txt 2>/dev/null` | File not found | PASS |

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|-------------|-----------|-------------|--------|----------|
| PKG-01 | 10-01, 10-05 | Package is pip-installable via pyproject.toml with proper metadata, dependencies, entry points, and srmf/conf/*.json as package data | SATISFIED | pyproject.toml exists with correct metadata; `pip show srmf` reports 2.0.0; importlib.resources locates all 3 conf/*.json files; test_packaging.py::test_package_data_conf_json_accessible passes |
| PKG-02 | 10-01, 10-02, 10-03, 10-04, 10-05 | Importing srmf has zero side effects -- no load_dotenv(), no os.environ reads, no global singleton construction at import time | SATISFIED | Subprocess-isolated import tests pass; zero `os.environ` reads outside settings.py:from_env(); zero `load_dotenv` calls outside settings.py:from_env(); config.py backward-compat shims are lazy via __getattr__ (not import-time) |
| PKG-03 | 10-01, 10-02, 10-03, 10-04, 10-05 | All ~40 settings consolidated into SrmfSettings dataclass with from_env() classmethod for CLI-only bootstrap | SATISFIED | 48 leaf-level settings fields across 7 frozen dataclasses; from_env() reads ~28 env vars; SrmfSettings() constructs with defaults (no env needed); tests verify direct construction, from_env, validation, derived defaults |

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| `srmf/config.py` | 36-192 | Backward-compat `__getattr__` shim remains (156 lines) | Info | Transitional -- lazy-loading, no import-time side effects; shim exists so unmigrated consumers still work; all primary consumers (tools, agents) are already migrated |
| `srmf/tools/deps.py` | 21 | `settings: SrmfSettings \| None = None` optional field | Info | Transitional backward-compat default; all production code paths pass settings; tests construct with settings=SrmfSettings() |

### Human Verification Required

### 1. CLI End-to-End Parity

**Test:** Run `srmf assess -n "Test Corp" -c US -s "manufacturing"` and verify it completes and produces a markdown + JSON report in `data/assessments/`.
**Expected:** Pipeline runs through all nodes (pre_compute -> identity -> adverse_media + disclosure -> scoring -> narrative), generates a report with theme scores, traffic light, and confidence grade.
**Why human:** Requires live OpenRouter (LLM inference), OpenSanctions (entity matching), and optionally BrightData (web search). Cannot verify programmatically without these external services running.

### Gaps Summary

No automated gaps found. All 3 requirements (PKG-01, PKG-02, PKG-03) are satisfied. All artifacts exist, are substantive, and are properly wired. The only outstanding item is Truth #4 (CLI end-to-end parity) which requires human verification with live external services.

The backward-compat `__getattr__` shim in `config.py` is a notable transitional artifact (156 lines). It correctly enables backward compatibility without import-time side effects, but should be documented as tech debt to clean up once all consumers are confirmed migrated. Currently, zero production code paths in srmf/ use the shim (all tools and agents read from settings directly); only `tests/conftest.py` imports `_reset_settings_shim` for test isolation and `srmf/tools/gleif.py` imports the static `GLEIF_API_URL` constant (which is NOT part of the shim).

---

_Verified: 2026-03-24T09:15:00Z_
_Verifier: Claude (gsd-verifier)_
