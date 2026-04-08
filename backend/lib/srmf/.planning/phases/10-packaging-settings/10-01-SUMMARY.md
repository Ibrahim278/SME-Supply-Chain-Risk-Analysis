---
phase: 10-packaging-settings
plan: 01
subsystem: packaging
tags: [pyproject.toml, setuptools, dataclass, frozen-settings, importlib-resources, importlib-metadata]

# Dependency graph
requires:
  - phase: 08-cli-integration
    provides: "CLI entry point (srmf.cli:cli), requirements.txt, config.py with all env vars"
provides:
  - "pyproject.toml for pip-installable packaging with entry points and package data"
  - "SrmfSettings frozen dataclass tree with from_env() classmethod"
  - "SrmfError + ConfigurationError error hierarchy"
  - "srmf/conf/__init__.py sub-package marker for importlib.resources"
  - "__version__ from importlib.metadata in srmf/__init__.py"
affects: [10-02, 10-03, 10-04, 10-05]

# Tech tracking
tech-stack:
  added: [tenacity]
  patterns: [frozen-dataclass-settings, importlib-resources-config, importlib-metadata-version]

key-files:
  created:
    - pyproject.toml
    - srmf/errors.py
    - srmf/settings.py
    - srmf/conf/__init__.py
    - tests/test_packaging.py
    - tests/test_settings.py
  modified:
    - srmf/__init__.py
    - srmf/__main__.py

key-decisions:
  - "setuptools.packages.find with include=[srmf*] to exclude data/ directory from auto-discovery"
  - "pytest.ini kept alongside pyproject.toml [tool.pytest.ini_options] for backward compat during migration"
  - "Entry point is srmf.cli:cli (Click group function), not srmf.cli:main"
  - "Agent LLM model defaults derive from main LLM_MODEL via 'or model' pattern in from_env()"

patterns-established:
  - "Frozen dataclass tree: SrmfSettings -> 6 nested @dataclass(frozen=True) groups"
  - "from_env() classmethod as sole env-reading code path (calls load_dotenv then os.environ)"
  - "Direct construction for tests: SrmfSettings(llm=LlmSettings(openrouter_api_key='test'))"
  - "importlib.resources.files('srmf.conf') for locating config JSON files"

requirements-completed: [PKG-01, PKG-02, PKG-03]

# Metrics
duration: 5min
completed: 2026-03-24
---

# Phase 10 Plan 01: Packaging & Settings Foundation Summary

**pyproject.toml pip-installable packaging with frozen SrmfSettings dataclass tree, error hierarchy, and zero import side effects**

## Performance

- **Duration:** 5 min
- **Started:** 2026-03-24T07:38:39Z
- **Completed:** 2026-03-24T07:44:28Z
- **Tasks:** 2
- **Files modified:** 8

## Accomplishments
- pyproject.toml with all 19 runtime deps (including explicit tenacity), test optional deps, entry point, package data, and pytest config
- SrmfSettings frozen dataclass tree with 6 nested groups covering all ~28 env vars from config.py with derived defaults
- SrmfError + ConfigurationError error hierarchy for typed exception handling
- Zero import side effects verified: importing srmf does not read os.environ or call load_dotenv
- 17 new tests (5 packaging + 12 settings) all passing, full suite at 610 tests

## Task Commits

Each task was committed atomically:

1. **Task 1: Create pyproject.toml, errors.py, conf/__init__.py, update __init__.py + __main__.py** - `0f8068b` (feat)
2. **Task 2: Create SrmfSettings frozen dataclass tree with from_env() and tests** - `c6c1f06` (feat)

## Files Created/Modified
- `pyproject.toml` - Package metadata, dependencies, entry points, package-data, pytest config
- `srmf/errors.py` - SrmfError base + ConfigurationError for typed error handling
- `srmf/settings.py` - SrmfSettings with 6 nested frozen dataclasses and from_env() classmethod
- `srmf/conf/__init__.py` - Empty sub-package marker for importlib.resources
- `srmf/__init__.py` - __version__ from importlib.metadata with dev fallback
- `srmf/__main__.py` - main() wrapper for python -m srmf invocation
- `tests/test_packaging.py` - 5 tests for error hierarchy, version, zero side effects, conf init, main function
- `tests/test_settings.py` - 12 tests for construction, from_env, validation, derived defaults, frozen enforcement

## Decisions Made
- Used `[tool.setuptools.packages.find] include = ["srmf*"]` to prevent setuptools from discovering data/ as a package
- Kept pytest.ini alongside pyproject.toml pytest config during migration (pytest.ini takes precedence)
- Entry point is `srmf.cli:cli` matching the actual Click group function name
- Agent LLM model fields derive from main LLM_MODEL via `or model` pattern (matching config.py derivation logic)

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Added setuptools package discovery configuration**
- **Found during:** Task 1 (pyproject.toml creation)
- **Issue:** setuptools auto-discovery detected data/ as a top-level package alongside srmf/, refusing to build
- **Fix:** Added `[tool.setuptools.packages.find] include = ["srmf*"]` to explicitly scope package discovery
- **Files modified:** pyproject.toml
- **Verification:** `pip install -e '.[test]'` succeeds
- **Committed in:** 0f8068b (Task 1 commit)

---

**Total deviations:** 1 auto-fixed (1 blocking)
**Impact on plan:** Necessary for pip install to succeed. No scope creep.

## Issues Encountered
None beyond the auto-fixed deviation.

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- SrmfSettings and error hierarchy ready for Plan 02 (gut config.py and wire settings through CLI)
- config.py still intact with all env var reads (unchanged for backward compat)
- All 610 existing + new tests pass

## Self-Check: PASSED

All 8 created/modified files verified on disk. Both task commits (0f8068b, c6c1f06) verified in git log.

---
*Phase: 10-packaging-settings*
*Completed: 2026-03-24*
