---
phase: 05-web-intelligence
plan: 02
subsystem: tools
tags: [summarize, brightdata, llm, embeddings, cosine-similarity, pypdf, page-cache, batch-scrape]

# Dependency graph
requires:
  - phase: 05-web-intelligence
    provides: BrightdataSearchTool, BrightdataBatchSearchTool, SourceCatalogTool, extended models, ToolDeps, embeddings factory, brightdata_mcp batch functions
  - phase: 01-foundation
    provides: ToolBase, ToolResult, config.py, llm.py
  - phase: 02-entity-resolution
    provides: BrightData MCP client, SourceTrustCatalog, DataStore
provides:
  - SummarizeTool with hybrid short/long content pipeline and LLM extraction
  - SummarizeBatchTool with scrape_batch primary path and per-URL fallback
  - paragraph_pack() chunking with sentence splitting
  - PDF fallback via httpx + pypdf for thin BrightData content
  - Page cache via DataStore.persist()/fetch() with normalized URL keys
  - Registry wiring for all Phase 5 tools (search, batch search, summarize, batch summarize, source catalog)
  - Integration tests for Phase 5 web intelligence tools
affects: [06-scoring, 07-agent]

# Tech tracking
tech-stack:
  added: []
  patterns: [hybrid-short-long-pipeline, paragraph-pack-chunking, pdf-fallback, page-cache-normalized-url, llm-structured-json-extraction, batch-scrape-with-fallback]

key-files:
  created:
    - srmf/tools/summarize.py
    - tests/test_summarize.py
    - tests/test_batch_tools.py
    - tests/test_web_intelligence_integration.py
  modified:
    - srmf/tools/registry.py
    - pytest.ini

key-decisions:
  - "SummarizeTool _process_content() extracted as separate method for SummarizeBatchTool reuse -- avoids duplicate pipeline code"
  - "LLM response parsed via LlmSummarizeResponse Pydantic model with fallback to raw text on parse failure"
  - "SummarizeBatchTool creates temporary SummarizeTool instance to reuse _process_content() with pre-scraped content"
  - "Registry updated: SummarizePageTool import removed, SummarizeTool/SummarizeBatchTool/BrightdataBatchSearchTool added"
  - "cosine_similarity_top_k capped by min(PAGE_RETRIEVAL_TOP_K, len(chunks), len(chunk_embeddings)) to prevent index out of range"

patterns-established:
  - "Hybrid pipeline: short pages (<10k chars) direct to LLM, long pages use chunk+embed+cosine retrieve"
  - "PDF fallback: httpx download + pypdf extraction when BrightData returns thin content on PDF URLs"
  - "Page cache: DataStore.persist('page_cache', normalized_url_key, {chunks, embeddings}) for within-run reuse"
  - "Batch tool pattern: scrape_batch primary path, per-URL brightdata_scrape fallback on batch failure"

requirements-completed: [WEBX-03, WEBX-05]

# Metrics
duration: 9min
completed: 2026-03-17
---

# Phase 5 Plan 02: SummarizeTool and Registry Wiring Summary

**SummarizeTool with hybrid short/long content pipeline, LLM structured JSON extraction, PDF fallback via pypdf, page cache, and full Phase 5 registry wiring**

## Performance

- **Duration:** 9 min
- **Started:** 2026-03-17T03:27:44Z
- **Completed:** 2026-03-17T03:37:43Z
- **Tasks:** 3
- **Files modified:** 6

## Accomplishments
- SummarizeTool implements hybrid pipeline: short pages (<10k chars) go directly to LLM, long pages use paragraph_pack chunking + OpenRouter embeddings + cosine similarity retrieval
- PDF fallback via httpx + pypdf when BrightData returns thin content on PDF URLs
- Page cache stores chunks and embeddings in DataStore for within-run reuse
- SummarizeBatchTool uses brightdata_scrape_batch as primary path (one MCP call), per-URL fallback on batch failure
- Registry fully wired: all Phase 5 tools (BrightdataSearchTool, BrightdataBatchSearchTool, SummarizeTool, SummarizeBatchTool, SourceCatalogTool) in build_toolsets
- 302 unit tests passing, 8 integration tests (marked @pytest.mark.integration)

## Task Commits

Each task was committed atomically:

1. **Task 1: SummarizeTool with hybrid pipeline, PDF fallback, and page cache** - `986c6d0` (feat)
2. **Task 2: SummarizeBatchTool, batch search tests, and registry wiring** - `1db3524` (feat)
3. **Task 3: Integration tests for Phase 5 web intelligence tools** - `4b19f4c` (test)

## Files Created/Modified
- `srmf/tools/summarize.py` - SummarizeTool and SummarizeBatchTool implementations with hybrid pipeline, PDF fallback, page cache, LLM extraction
- `srmf/tools/registry.py` - Updated imports: removed SummarizePageTool, added SummarizeTool, SummarizeBatchTool, BrightdataBatchSearchTool
- `tests/test_summarize.py` - 20 unit tests covering short/long paths, PDF fallback, tier tagging, cache reuse, LLM parsing
- `tests/test_batch_tools.py` - 9 tests for SummarizeBatchTool (success, partial failure, empty, fallback) and registry structure
- `tests/test_web_intelligence_integration.py` - 8 integration tests for live BrightData + OpenRouter
- `pytest.ini` - Updated integration marker description

## Decisions Made
- SummarizeTool._process_content() extracted for SummarizeBatchTool reuse (avoids duplicate pipeline)
- LLM response parsed via LlmSummarizeResponse Pydantic model; plain text fallback on parse failure
- cosine_similarity_top_k capped by min(config, chunks, embeddings) to prevent IndexError
- Registry removed SummarizePageTool (deprecated stub), added all Phase 5 tools
- SummarizeBatchTool creates temporary SummarizeTool to reuse _process_content()

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Fixed cosine_similarity_top_k index bounds**
- **Found during:** Task 1 (SummarizeTool implementation)
- **Issue:** top_k was only capped by len(chunks) but chunk_embeddings could have different length, causing IndexError
- **Fix:** Added len(chunk_embeddings) to the min() cap: `min(config.PAGE_RETRIEVAL_TOP_K, len(chunks), len(chunk_embeddings))`
- **Files modified:** srmf/tools/summarize.py
- **Verification:** test_long_content_chunks_and_retrieves passes
- **Committed in:** 986c6d0 (Task 1 commit)

---

**Total deviations:** 1 auto-fixed (bug fix)
**Impact on plan:** Minor bounds fix necessary for correctness. No scope creep.

## Issues Encountered
None

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- Phase 5 web intelligence toolset is complete: search, batch search, summarize, batch summarize, source catalog
- All tools wired into registry.build_toolsets() ready for Phase 7 agent integration
- 302 unit tests passing, integration tests available for manual verification
- SummarizePageTool deprecated stub remains in brightdata.py (not imported by registry)

## Self-Check: PASSED

All 4 files verified present. All 3 task commits verified in git log.

---
*Phase: 05-web-intelligence*
*Completed: 2026-03-17*
