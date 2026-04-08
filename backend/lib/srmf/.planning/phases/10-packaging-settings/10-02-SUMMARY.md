---
phase: 10-packaging-settings
plan: 02
subsystem: packaging
tags: [config, settings, dependency-injection, backward-compat-shim, SrmfSettings]

# Dependency graph
requires:
  - phase: 10-packaging-settings
    plan: 01
    provides: "SrmfSettings frozen dataclass tree, SrmfError hierarchy, pyproject.toml"
provides:
  - "Gutted config.py with only 5 static constants and backward-compat shims"
  - "cli.py as sole SrmfSettings.from_env() entry point threading settings to llm/http/store"
  - "llm.py functions accepting LlmSettings parameter"
  - "http.py get_http_client accepting HttpSettings parameter"
  - "store/__init__.py get_store accepting path parameters via PathSettings"
  - "store/base.py decoupled from config module"
  - "graph.py and registry.py forward-compat settings parameter"
affects: [10-03, 10-04, 10-05]

# Tech tracking
tech-stack:
  added: []
  patterns: [module-level-getattr-shim, lazy-settings-proxy, settings-threading-from-cli]

key-files:
  created: []
  modified:
    - srmf/config.py
    - srmf/cli.py
    - srmf/llm.py
    - srmf/http.py
    - srmf/store/__init__.py
    - srmf/store/base.py
    - srmf/agents/graph.py
    - srmf/tools/registry.py
    - srmf/tools/entity_config.py
    - .env.example
    - tests/conftest.py
    - tests/test_cli.py
    - tests/test_llm.py
    - tests/test_settings.py

key-decisions:
  - "Added __getattr__ backward-compat shims to config.py so unmigrated consumers keep working"
  - "Shims lazy-load from SrmfSettings with fallback to defaults for test/import safety"
  - "entity_config.py migrated early (Rule 3) since it blocks cli.py import chain"
  - "graph.py and registry.py accept settings=None now for forward-compat with Plans 03/04"
  - "RiskFramework.feedback_loop_max() uses hardcoded default 2 instead of config import"

patterns-established:
  - "Module-level __getattr__ on config.py for lazy backward-compat shims"
  - "Settings threading: cli.py -> SrmfSettings.from_env() -> llm/http/store via params"
  - "conftest.py resets _SettingsShim between tests to prevent cross-test leakage"
  - "Tests patch load_dotenv when testing derived defaults to prevent .env interference"

requirements-completed: [PKG-02, PKG-03]

# Metrics
duration: 11min
completed: 2026-03-24
---

# Phase 10 Plan 02: Config Gutting & Core Module Rewiring Summary

**Gutted config.py to 5 static constants with backward-compat shims, rewired cli.py/llm.py/http.py/store to receive SrmfSettings via parameters**

## Performance

- **Duration:** 11 min
- **Started:** 2026-03-24T07:51:42Z
- **Completed:** 2026-03-24T08:02:47Z
- **Tasks:** 2 (Task 1 was pre-completed by Plan 01; Task 2 executed)
- **Files modified:** 14

## Accomplishments
- config.py gutted to 5 static URL/UA constants with zero direct env reads
- cli.py is now the sole entry point for SrmfSettings.from_env(), threading settings to llm, http, and store
- llm.py functions (create_llm, get_llm, get_summarize_llm, create_embeddings, get_embeddings) accept LlmSettings param
- http.py get_http_client accepts HttpSettings param with graceful defaults
- store/__init__.py get_store accepts path params via PathSettings; store/base.py decoupled from config
- Backward-compat shims via module __getattr__ keep all 610 tests passing
- graph.py and registry.py accept forward-compat settings parameter for Plans 03/04

## Task Commits

Each task was committed atomically:

1. **Task 1: Gut config.py and update .env.example** - already completed by Plan 01 (commits 0f8068b, c6c1f06)
2. **Task 2: Rewire cli.py, llm.py, http.py, and store to use SrmfSettings** - `9aba894` (feat)

## Files Created/Modified
- `srmf/config.py` - Gutted to 5 static constants + backward-compat __getattr__ shims
- `srmf/cli.py` - SrmfSettings.from_env() entry point, threads settings to all consumers
- `srmf/llm.py` - Functions accept LlmSettings param instead of config import
- `srmf/http.py` - get_http_client accepts HttpSettings param
- `srmf/store/__init__.py` - get_store accepts path params via PathSettings
- `srmf/store/base.py` - Removed GRAPH_MAX_ITERATIONS import from config
- `srmf/agents/graph.py` - Added settings=None forward-compat parameter
- `srmf/tools/registry.py` - Added settings=None forward-compat parameter
- `srmf/tools/entity_config.py` - Migrated from config.CONFIG_DIR to PathSettings
- `.env.example` - Updated with SrmfSettings reference header
- `tests/conftest.py` - Added _reset_config_shim autouse fixture
- `tests/test_cli.py` - Updated to use SrmfSettings instead of mocking config
- `tests/test_llm.py` - Updated to pass LlmSettings to factory functions
- `tests/test_settings.py` - Patched load_dotenv in derived-defaults tests

## Decisions Made
- **Backward-compat shims:** config.py was already gutted in Plan 01, but all tool/agent consumers still import from it. Added a `__getattr__` lazy-loading proxy that defers to SrmfSettings so the full codebase keeps working. Plans 03/04 will remove these shims as each consumer is migrated.
- **entity_config.py early migration:** This file blocked the cli.py import chain (pre_compute -> entity_resolver -> opensanctions -> config.CONFIG_DIR). Fixed as Rule 3 blocking issue.
- **RiskFramework.feedback_loop_max():** Replaced GRAPH_MAX_ITERATIONS import with hardcoded default of 2. Method is defined but never called externally. Callers needing the configured value should read AgentSettings.graph_max_iterations.
- **Forward-compat settings param:** Added `settings: Any = None` to build_graph() and build_toolsets() so cli.py can pass settings now. Actual usage inside those functions happens in Plans 03/04.
- **Test settings isolation:** Added conftest fixture to reset _SettingsShim between tests, and patched load_dotenv in derived-defaults tests to prevent .env file from interfering.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Added backward-compat __getattr__ shims to config.py**
- **Found during:** Task 2 (cli.py import verification)
- **Issue:** config.py was already gutted in Plan 01, but 15+ tool/agent modules still import from it at module level, causing ImportError on any import chain reaching those modules
- **Fix:** Added module-level `__getattr__` that lazy-loads attributes from SrmfSettings, plus `_SettingsShim` with fallback to defaults for test safety
- **Files modified:** srmf/config.py
- **Verification:** All 610 tests pass; `python -c "import srmf.cli"` succeeds
- **Committed in:** 9aba894 (Task 2 commit)

**2. [Rule 3 - Blocking] Migrated entity_config.py from config.CONFIG_DIR to PathSettings**
- **Found during:** Task 2 (cli.py import verification)
- **Issue:** srmf/tools/entity_config.py imported CONFIG_DIR from config at module level, blocking the cli.py -> graph.py -> pre_compute -> entity_resolver -> opensanctions import chain
- **Fix:** Changed import to use PathSettings().config_dir resolved via importlib.resources
- **Files modified:** srmf/tools/entity_config.py
- **Verification:** `python -c "import srmf.tools.entity_config"` succeeds
- **Committed in:** 9aba894 (Task 2 commit)

**3. [Rule 1 - Bug] Fixed test_settings.py derived-defaults tests for .env interference**
- **Found during:** Task 2 (test suite verification)
- **Issue:** test_derived_defaults and test_embedding_derived_defaults used monkeypatch.delenv to remove env vars, but load_dotenv() re-read .env file and restored them since the vars were now absent
- **Fix:** Patched dotenv.load_dotenv in those two tests to prevent .env file from interfering
- **Files modified:** tests/test_settings.py
- **Verification:** Both tests pass with 610 total
- **Committed in:** 9aba894 (Task 2 commit)

**4. [Rule 1 - Bug] Updated test_cli.py tests for new settings-based preflight**
- **Found during:** Task 2 (test suite verification)
- **Issue:** test_cli.py tests mocked `srmf.cli.config` which no longer exists as an import; _preflight_checks now requires settings parameter
- **Fix:** Rewrote preflight tests to construct SrmfSettings directly; pipeline test patches SrmfSettings.from_env()
- **Files modified:** tests/test_cli.py
- **Verification:** All 3 cli tests pass
- **Committed in:** 9aba894 (Task 2 commit)

**5. [Rule 1 - Bug] Updated test_llm.py tests for new function signatures**
- **Found during:** Task 2 (test suite verification)
- **Issue:** test_llm.py called create_llm() and get_llm() without LlmSettings parameter
- **Fix:** Added LlmSettings fixture and passed to all factory function calls
- **Files modified:** tests/test_llm.py
- **Verification:** All 6 llm tests pass
- **Committed in:** 9aba894 (Task 2 commit)

---

**Total deviations:** 5 auto-fixed (2 blocking, 3 bug fixes)
**Impact on plan:** All auto-fixes necessary for the codebase to remain importable and tests to pass. The backward-compat shims are transitional and will be removed in Plans 03/04. No scope creep.

## Issues Encountered
- Task 1 was already completed by Plan 01 (config.py gutted and .env.example updated). No separate commit needed.
- The import chain from cli.py through graph.py reached many tool/agent modules that still reference old config attributes, requiring the backward-compat shim approach rather than the plan's assumption that "tool/agent consumers will break but that's OK."

## User Setup Required
None - no external service configuration required.

## Known Stubs
None - no placeholder data or unresolved stubs.

## Next Phase Readiness
- Core DI wiring complete: SrmfSettings flows from cli.py -> llm.py, http.py, store
- Backward-compat shims keep all existing tool/agent consumers working
- Plans 03/04 can now migrate tool/agent consumers one by one, removing shim references
- All 610 tests pass

## Self-Check: PASSED

All 14 modified files verified on disk. Task commit (9aba894) verified in git log.

---
*Phase: 10-packaging-settings*
*Completed: 2026-03-24*
