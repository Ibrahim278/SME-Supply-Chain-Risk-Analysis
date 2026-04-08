---
phase: 05-web-intelligence
plan: 01
subsystem: tools
tags: [brightdata, search, source-catalog, embeddings, numpy, trust-tiers, mcp]

# Dependency graph
requires:
  - phase: 02-entity-resolution
    provides: BrightData MCP client (brightdata_mcp.py), SourceTrustCatalog, DataStore
  - phase: 01-foundation
    provides: ToolBase, ToolResult, config.py, llm.py
provides:
  - BrightdataSearchTool with domain trust tier tagging
  - BrightdataBatchSearchTool for multi-query MCP calls
  - SourceCatalogTool with discovery + lookup modes
  - Extended models (SummarizeInput/Data, SearchHit with tier fields, batch models)
  - ToolDeps with optional LLM and embeddings fields
  - Embeddings factory (get_embeddings, cosine_similarity_top_k)
  - SourceTrustCatalog catalog browsing methods (global_sources, country_sources, available_categories)
  - brightdata_search returns dict (not str), batch search/scrape functions
affects: [05-web-intelligence, 06-scoring, 07-agent]

# Tech tracking
tech-stack:
  added: [numpy, pypdf]
  patterns: [domain-trust-tier-tagging, fuzzy-category-matching, deprecated-alias-pattern]

key-files:
  created:
    - tests/test_brightdata_search.py
    - tests/test_source_catalog.py
  modified:
    - srmf/tools/models.py
    - srmf/tools/deps.py
    - srmf/llm.py
    - srmf/tools/brightdata_mcp.py
    - srmf/store/base.py
    - srmf/tools/brightdata.py
    - srmf/tools/source_catalog.py
    - srmf/tools/registry.py
    - requirements.txt
    - tests/test_brightdata_mcp.py

key-decisions:
  - "SummarizePageTool kept as deprecated stub in brightdata.py for registry.py backward compatibility (will move to summarize.py in Plan 05-02)"
  - "BrightdataSearchTool does NOT track failed_sources -- failure tracking is SummarizeTool's responsibility per CONTEXT.md"
  - "SourceCatalogTool uses thefuzz.process.extractOne with score_cutoff=60 for fuzzy category matching"
  - "brightdata_search() refactored to return dict (parsed JSON) instead of str -- json.loads with BrightDataError on parse failure"
  - "Registry updated to pass store to BrightdataSearchTool (now requires DataStore for tier resolution)"

patterns-established:
  - "Domain trust tier tagging: urlparse -> domain_tier -> trust_tier_config for label resolution"
  - "Deprecated alias pattern: SummarizePageInput = SummarizeInput for backward compat"
  - "Discovery/lookup dual mode: empty query = list categories, query = fuzzy match + resolve sources"

requirements-completed: [WEBX-01, WEBX-02, WEBX-04, WEBX-05]

# Metrics
duration: 7min
completed: 2026-03-17
---

# Phase 5 Plan 01: Web Intelligence Infrastructure Summary

**BrightdataSearchTool with domain trust tier tagging, SourceCatalogTool with fuzzy category discovery/lookup, embeddings factory, and extended models for Phase 5 web intelligence**

## Performance

- **Duration:** 7 min
- **Started:** 2026-03-17T03:16:45Z
- **Completed:** 2026-03-17T03:24:05Z
- **Tasks:** 3
- **Files modified:** 11

## Accomplishments
- Extended shared infrastructure: models renamed/added, ToolDeps has LLM+embeddings, llm.py has embeddings factory + cosine similarity
- BrightdataSearchTool returns structured SearchHit list with domain trust tier tags from source_catalog.json
- SourceCatalogTool has discovery mode (lists categories with source counts) and lookup mode (returns sources with resolved tiers, tips, certifications, fuzzy matching)
- brightdata_mcp.py refactored: search returns dict, batch search/scrape functions added
- 278 tests passing (255 existing + 23 new)

## Task Commits

Each task was committed atomically:

1. **Task 1: Infrastructure -- models, deps, llm, brightdata_mcp refactor, SourceTrustCatalog extension** - `43f1cd2` (feat)
2. **Task 2: BrightdataSearchTool implementation + tests** - `17f6bbf` (feat)
3. **Task 3: SourceCatalogTool implementation + tests** - `20dd1a6` (feat)

## Files Created/Modified
- `srmf/tools/models.py` - Renamed SummarizePageInput/Data, extended SearchHit/BrightdataSearchInput/SourceEntry, added CategoryInfo/SourceCatalogData/batch models
- `srmf/tools/deps.py` - Added optional llm/embeddings fields to ToolDeps
- `srmf/llm.py` - Added create_embeddings/get_embeddings/reset_embeddings/cosine_similarity_top_k
- `srmf/tools/brightdata_mcp.py` - Refactored search to return dict, added batch search/scrape functions
- `srmf/store/base.py` - Extended SourceTrustCatalog with catalog browsing methods
- `srmf/tools/brightdata.py` - Implemented BrightdataSearchTool and BrightdataBatchSearchTool with tier tagging
- `srmf/tools/source_catalog.py` - Implemented SourceCatalogTool with discovery/lookup/fuzzy matching
- `srmf/tools/registry.py` - Updated BrightdataSearchTool to pass store
- `requirements.txt` - Added numpy and pypdf
- `tests/test_brightdata_search.py` - 10 tests for search tool + batch tool
- `tests/test_source_catalog.py` - 13 tests for discovery/lookup/edge cases
- `tests/test_brightdata_mcp.py` - Updated existing test for dict return type

## Decisions Made
- SummarizePageTool kept as deprecated stub in brightdata.py for registry.py backward compat (moves in Plan 05-02)
- BrightdataSearchTool does NOT track failed_sources (SummarizeTool's responsibility per CONTEXT.md)
- SourceCatalogTool uses thefuzz with score_cutoff=60 for fuzzy category matching
- brightdata_search() returns parsed dict instead of raw string
- Registry.py updated: BrightdataSearchTool now needs store for tier resolution

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Retained SummarizePageTool as deprecated stub**
- **Found during:** Task 2 (BrightdataSearchTool implementation)
- **Issue:** Plan says to remove SummarizePageTool from brightdata.py, but registry.py imports it and Plan 02 hasn't created summarize.py yet
- **Fix:** Kept SummarizePageTool as a deprecated stub with NotImplementedError, added comment about Plan 05-02 migration
- **Files modified:** srmf/tools/brightdata.py
- **Verification:** Full test suite passes, import chain intact
- **Committed in:** 17f6bbf (Task 2 commit)

**2. [Rule 3 - Blocking] Updated existing brightdata_mcp test for dict return type**
- **Found during:** Task 1 (brightdata_mcp refactor)
- **Issue:** Existing test_brightdata_mcp.py test asserted string return from brightdata_search, but refactor changes it to dict
- **Fix:** Updated test to assert dict type and check parsed content
- **Files modified:** tests/test_brightdata_mcp.py
- **Verification:** All 255 existing tests pass
- **Committed in:** 43f1cd2 (Task 1 commit)

**3. [Rule 3 - Blocking] Updated registry.py to pass store to BrightdataSearchTool**
- **Found during:** Task 2 (BrightdataSearchTool implementation)
- **Issue:** BrightdataSearchTool now requires DataStore for tier resolution, but registry.py was calling BrightdataSearchTool() with no args
- **Fix:** Changed to BrightdataSearchTool(store=store) in registry.py
- **Files modified:** srmf/tools/registry.py
- **Verification:** Import chain works, tests pass
- **Committed in:** 17f6bbf (Task 2 commit)

---

**Total deviations:** 3 auto-fixed (all blocking issues)
**Impact on plan:** All auto-fixes necessary for correctness. No scope creep.

## Issues Encountered
None

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- Infrastructure complete for Plan 05-02: SummarizeTool and SummarizeBatchTool can now use SummarizeInput/SummarizeData models, embeddings factory, and brightdata_mcp batch functions
- All models, deps, catalog methods, and MCP refactor ready for downstream consumption
- 278 tests passing

## Self-Check: PASSED

All 11 files verified present. All 3 task commits verified in git log.

---
*Phase: 05-web-intelligence*
*Completed: 2026-03-17*
