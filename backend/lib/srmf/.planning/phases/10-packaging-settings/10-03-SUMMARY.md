---
phase: 10-packaging-settings
plan: 03
subsystem: packaging
tags: [settings, dependency-injection, ToolDeps, config-migration, BrightDataSettings]

# Dependency graph
requires:
  - phase: 10-packaging-settings
    plan: 02
    provides: "Gutted config.py with backward-compat shims, SrmfSettings threading from cli.py"
provides:
  - "ToolDeps with settings field for config access throughout tool layer"
  - "All 9 tool modules migrated from config.py env-derived imports to SrmfSettings"
  - "build_toolsets() configures brightdata_mcp and scrape modules from settings"
  - "Dict-based config caching replacing lru_cache in entity_config.py and forced_labor.py"
affects: [10-04, 10-05]

# Tech tracking
tech-stack:
  added: []
  patterns: [module-configure-pattern, dict-cache-for-path-params, settings-via-deps]

key-files:
  created: []
  modified:
    - srmf/tools/deps.py
    - srmf/tools/entity_config.py
    - srmf/tools/forced_labor.py
    - srmf/tools/opensanctions.py
    - srmf/tools/sanctions_files.py
    - srmf/tools/brightdata_mcp.py
    - srmf/tools/scrape.py
    - srmf/tools/summarize.py
    - srmf/tools/registry.py
    - srmf/cli.py
    - tests/test_brightdata_mcp.py
    - tests/test_sanctions_files.py
    - tests/test_screening.py

key-decisions:
  - "Module-level configure() pattern for brightdata_mcp.py and scrape.py -- keeps function signatures stable for many callers"
  - "Dict-based caching in entity_config.py keyed by str(config_dir) -- replaces lru_cache since Path is unhashable"
  - "Optional config_dir/data_dir/match_url params with defaults from PathSettings/ServiceUrls for backward compat"
  - "SummarizeTool uses getattr(deps, 'settings', None) for backward compat with test mock objects"

patterns-established:
  - "Module configure() pattern: brightdata_mcp.configure(BrightDataSettings) and scrape.configure(SrmfSettings) -- called once from build_toolsets()"
  - "Dict-based cache with str(path) keys for functions that previously used lru_cache with implicit module-level paths"
  - "Tool constructor params (match_url, data_dir) with empty/None defaults that fall back to module-level defaults from PathSettings/ServiceUrls"

requirements-completed: [PKG-02, PKG-03]

# Metrics
duration: 9min
completed: 2026-03-24
---

# Phase 10 Plan 03: Tool Layer Config Migration Summary

**Migrated all 9 tool modules from config.py env-derived imports to SrmfSettings via ToolDeps, configure(), and constructor params**

## Performance

- **Duration:** 9 min
- **Started:** 2026-03-24T08:06:30Z
- **Completed:** 2026-03-24T08:15:30Z
- **Tasks:** 2
- **Files modified:** 13

## Accomplishments
- ToolDeps extended with `settings: SrmfSettings | None` field, wired from cli.py
- All 9 tool files in srmf/tools/ decoupled from env-derived config.py imports
- Zero `from srmf import config` and zero env-derived `from srmf.config import` in tools (only static GLEIF_API_URL remains)
- entity_config.py and forced_labor.py lru_cache replaced with dict-based caching supporting path parameters
- brightdata_mcp.py and scrape.py use module-level configure() pattern called from build_toolsets()
- opensanctions.py and sanctions_files.py accept URL/path params in constructors
- summarize.py reads page_chunk_size and page_retrieval_top_k from deps.settings
- All 610 tests pass with zero regressions

## Task Commits

Each task was committed atomically:

1. **Task 1: Extend ToolDeps with settings and migrate path/URL tools** - `611f7f5` (feat)
2. **Task 2: Migrate brightdata_mcp, scrape, summarize, and registry** - `8bf5d36` (feat)

## Files Created/Modified
- `srmf/tools/deps.py` - Added settings: SrmfSettings | None field to ToolDeps
- `srmf/tools/entity_config.py` - Dict-based cache, config_dir param on all loaders
- `srmf/tools/forced_labor.py` - Dict-based cache, config_dir from PathSettings
- `srmf/tools/opensanctions.py` - match_url constructor param, removed OPENSANCTIONS_MATCH_URL import
- `srmf/tools/sanctions_files.py` - data_dir param, removed DATA_DIR import
- `srmf/tools/brightdata_mcp.py` - configure(BrightDataSettings) replacing 3 config imports
- `srmf/tools/scrape.py` - configure(SrmfSettings) replacing config.SCRAPE_FALLBACK_TIMEOUT
- `srmf/tools/summarize.py` - deps.settings for PAGE_CHUNK_SIZE and PAGE_RETRIEVAL_TOP_K
- `srmf/tools/registry.py` - build_toolsets configures modules and passes settings to tool constructors
- `srmf/cli.py` - Passes settings to ToolDeps construction
- `tests/test_brightdata_mcp.py` - Updated to use configure() instead of patching removed constants
- `tests/test_sanctions_files.py` - Updated to pass data_dir param instead of patching DATA_DIR
- `tests/test_screening.py` - Updated to use reset_framework_indicators() instead of cache_clear()

## Decisions Made
- **Module-level configure() for brightdata_mcp and scrape:** These modules have many callers (scrape_url, brightdata_scrape, etc.) called from tool classes, other tools, and test code. Adding settings params to every function would change too many signatures. A configure() function called once from build_toolsets() keeps all function signatures stable.
- **Dict-based caching replacing lru_cache:** entity_config.py and forced_labor.py used `@lru_cache(maxsize=1)` on zero-param functions that read from module-level `_CONFIG_DIR`. With `config_dir: Path` params, Path is not hashable for lru_cache. Dict keyed by `str(config_dir)` provides equivalent caching behavior.
- **Optional params with module-level defaults:** opensanctions.py uses `_DEFAULT_MATCH_URL = ServiceUrls().opensanctions_match_url` as fallback. sanctions_files.py uses `_DATA_DIR = PathSettings().data_dir`. This preserves backward compat for any code that constructs tools without settings.
- **getattr for settings access in SummarizeTool:** Some test mock objects don't have the settings attribute. Using `getattr(deps, 'settings', None)` avoids AttributeError while the test mocks are still SimpleNamespace-style.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Fixed test_sanctions_files patching removed DATA_DIR**
- **Found during:** Task 1 (test suite verification)
- **Issue:** test_missing_xml_file and test_malformed_xml_file patched `srmf.tools.sanctions_files.DATA_DIR` which no longer exists
- **Fix:** Changed tests to pass `data_dir` parameter to `_build_index()` directly
- **Files modified:** tests/test_sanctions_files.py
- **Committed in:** 611f7f5 (Task 1 commit)

**2. [Rule 1 - Bug] Fixed test_screening cache_clear on non-lru_cache function**
- **Found during:** Task 1 (test suite verification)
- **Issue:** test_screening_config_loads called `real_load.cache_clear()` but load_screening_config no longer uses lru_cache
- **Fix:** Changed to use `reset_framework_indicators()` which clears all config caches
- **Files modified:** tests/test_screening.py
- **Committed in:** 611f7f5 (Task 1 commit)

**3. [Rule 1 - Bug] Fixed SummarizeTool AttributeError on mock deps**
- **Found during:** Task 2 (test suite verification)
- **Issue:** test_batch_tools creates a mock Deps object without settings attribute, causing AttributeError
- **Fix:** Changed `deps.settings` to `getattr(deps, 'settings', None)` for backward compat
- **Files modified:** srmf/tools/summarize.py
- **Committed in:** 8bf5d36 (Task 2 commit)

**4. [Rule 1 - Bug] Updated test_brightdata_mcp for configure() pattern**
- **Found during:** Task 2 (test suite verification)
- **Issue:** Tests patched `BRIGHTDATA_ENABLED` and `BRIGHTDATA_MAX_CONNECT_FAILURES` module attributes that no longer exist
- **Fix:** Rewrote tests to use `configure(BrightDataSettings(...))` for enabling/disabling
- **Files modified:** tests/test_brightdata_mcp.py
- **Committed in:** 8bf5d36 (Task 2 commit)

---

**Total deviations:** 4 auto-fixed (4 bug fixes)
**Impact on plan:** All fixes necessary for tests to pass with new interfaces. No scope creep.

## Issues Encountered
None beyond the auto-fixed test deviations.

## User Setup Required
None - no external service configuration required.

## Known Stubs
None - no placeholder data or unresolved stubs.

## Next Phase Readiness
- All tool modules decoupled from env-derived config.py imports
- Backward-compat shims in config.py still active for agent wrapper consumers (Plan 04)
- Plan 04 can now migrate agent wrappers (identity_agent.py, adverse_media_agent.py, etc.)
- All 610 tests pass

## Self-Check: PASSED

All 13 modified files verified on disk. Both task commits (611f7f5, 8bf5d36) verified in git log.

---
*Phase: 10-packaging-settings*
*Completed: 2026-03-24*
