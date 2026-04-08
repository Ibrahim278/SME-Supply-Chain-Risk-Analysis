---
phase: 10-packaging-settings
plan: 05
subsystem: packaging
tags: [test-migration, acceptance-tests, requirements-cleanup, SrmfSettings, PKG-01, PKG-02, PKG-03]

# Dependency graph
requires:
  - phase: 10-packaging-settings
    plan: 03
    provides: "All tool modules migrated from config.py to SrmfSettings"
  - phase: 10-packaging-settings
    plan: 04
    provides: "All agent files migrated from config.py to SrmfSettings"
provides:
  - "All test files migrated from config.py imports to SrmfSettings direct construction"
  - "PKG-01 acceptance tests (package data, pip show)"
  - "PKG-02 acceptance tests (subprocess-isolated zero side-effect verification)"
  - "PKG-03 acceptance tests (SrmfSettings construction, from_env, validation)"
  - "requirements.txt removed -- pyproject.toml is sole dependency source"
affects: []

# Tech tracking
tech-stack:
  added: []
  patterns: [subprocess-isolated-import-tests, importlib-resources-package-data-verification]

key-files:
  created: []
  modified:
    - tests/test_http.py
    - tests/test_prompts.py
    - tests/test_opensanctions.py
    - tests/test_summarize.py
    - tests/test_pipeline_live.py
    - tests/test_web_intelligence_integration.py
    - tests/spike_langgraph.py
    - tests/test_packaging.py
  deleted:
    - requirements.txt

key-decisions:
  - "PKG-01 acceptance uses importlib.resources.files() instead of pip show -f (works in editable and non-editable installs)"
  - "PKG-02 subprocess isolation uses sys.executable -c for clean import environment"
  - "GLEIF_API_URL import from config.py retained in test_gleif.py (static constant, not env-derived)"
  - "conftest.py _reset_settings_shim retained (test infrastructure, not a consumer)"

patterns-established:
  - "Test settings pattern: construct SrmfSettings() or sub-settings directly with explicit values, no env mocking"
  - "Live test settings: use SrmfSettings.from_env() for integration tests requiring real API keys"

requirements-completed: [PKG-01, PKG-02, PKG-03]

# Metrics
duration: 6min
completed: 2026-03-24
---

# Phase 10 Plan 05: Test Fixes, Acceptance Tests, and CLI Parity Summary

**Migrated all test files from config.py to SrmfSettings, added PKG acceptance tests, removed requirements.txt, 614 tests green**

## Performance

- **Duration:** 6 min
- **Started:** 2026-03-24T08:24:36Z
- **Completed:** 2026-03-24T08:31:20Z (Tasks 1-2; Task 3 awaiting human checkpoint)
- **Tasks:** 2 of 3 completed (Task 3 is human-verify checkpoint)
- **Files modified:** 9 (7 test files + 1 test packaging file + 1 deleted)

## Accomplishments
- Migrated 7 test files from config.py env-derived imports to SrmfSettings/PathSettings/ServiceUrls
- Added 4 PKG acceptance tests: package data via importlib.resources, pip show version, subprocess zero side-effects for srmf and srmf.cli
- Removed requirements.txt -- pyproject.toml is now the single source of truth for dependencies
- Zero remaining `from srmf import config` or `from srmf.config import` in tests (except GLEIF_API_URL static constant and conftest shim reset)
- 614 tests pass (610 original + 4 new PKG acceptance tests)

## Task Commits

Each task was committed atomically:

1. **Task 1: Fix test files and run full suite** - `e905c9a` (feat)
2. **Task 2: Run PKG-01/PKG-02/PKG-03 acceptance tests and remove requirements.txt** - `dea82fb` (feat)
3. **Task 3: CLI parity verification** - CHECKPOINT (awaiting human verification)

## Files Created/Modified
- `tests/test_http.py` - Replaced config.HTTPX_* with HttpSettings() direct construction
- `tests/test_prompts.py` - Replaced config.PROMPTS_PATH with PathSettings().config_dir
- `tests/test_opensanctions.py` - Replaced config.OPENSANCTIONS_MATCH_URL with ServiceUrls()
- `tests/test_summarize.py` - Replaced config.SOURCE_CATALOG_PATH and config.PAGE_CHUNK_SIZE with settings
- `tests/test_pipeline_live.py` - Replaced all config.* with SrmfSettings.from_env()
- `tests/test_web_intelligence_integration.py` - Replaced config.CONFIG_DIR/DATA_DIR with SrmfSettings.from_env()
- `tests/spike_langgraph.py` - Replaced config.* with SrmfSettings.from_env()
- `tests/test_packaging.py` - Added 4 PKG acceptance tests (importlib.resources, pip show, subprocess zero side effects)
- `requirements.txt` - DELETED (pyproject.toml is sole dependency source)

## Decisions Made
- **importlib.resources for PKG-01 verification:** pip show -f doesn't list individual files in editable mode. Using importlib.resources.files("srmf.conf") verifies package data accessibility in both editable and non-editable installs.
- **Subprocess-based PKG-02 tests:** In-process import side-effect tests can be contaminated by pytest's own srmf imports. Subprocess isolation provides a clean environment.
- **GLEIF_API_URL kept as config import:** This is a static constant (never changes per deployment), not an env-derived setting. Acceptable per plan's acceptance criteria.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered
None.

## User Setup Required
None - no external service configuration required.

## Known Stubs
None - no placeholder data or unresolved stubs.

## Checkpoint Status

Task 3 (CLI parity verification) is a human-verify checkpoint. Automated preparation completed:
- `pip show srmf` confirms version 2.0.0
- `python -m srmf --help` prints CLI help with `assess` command
- Awaiting human verification: `srmf assess -n "Test Corp" -c US -s "manufacturing"` produces a report

## Self-Check: PASSED

All modified files verified on disk. Both task commits (e905c9a, dea82fb) verified in git log.

---
*Phase: 10-packaging-settings*
*Completed: 2026-03-24 (Tasks 1-2; Task 3 awaiting checkpoint)*
