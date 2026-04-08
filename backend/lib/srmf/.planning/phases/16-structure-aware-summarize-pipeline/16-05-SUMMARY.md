---
phase: 16-structure-aware-summarize-pipeline
plan: 05
subsystem: testing, agents
tags: [summarize, evidence-pipeline, test-rewrite, prompts, relevant_links]

# Dependency graph
requires:
  - phase: 16-04
    provides: Rewritten SummarizeTool with structure-aware evidence pipeline
provides:
  - Updated test_summarize.py with 20 tests for new pipeline
  - Agent prompts referencing relevant_links instead of deprecated links
affects: [adverse_media, identity, research, scoring]

# Tech tracking
tech-stack:
  added: []
  patterns: [mock deps with run_context/assessment_store for new ToolDeps interface]

key-files:
  created: []
  modified:
    - tests/test_summarize.py
    - srmf/conf/prompts.json

key-decisions:
  - "Mock deps pattern uses MagicMock with run_context.config_snapshot.source_catalog and assessment_store to match new ToolDeps interface"
  - "Tests validate both new fields (relevant_links, evidence_used, extraction_confidence) and backward-compat deprecated links field"
  - "Prompt updates are minimal and focused -- only add SUMMARIZE OUTPUT guidance sections, not full prompt rewrites"

patterns-established:
  - "_mock_deps() helper creates complete deps mock for SummarizeTool tests with run_context, assessment_store, settings"
  - "_make_sections() and _make_links() helpers generate SectionRecord/LinkRecord test data"

requirements-completed: [D-23, D-38]

# Metrics
duration: 7min
completed: 2026-03-26
---

# Phase 16 Plan 05: Test Updates and Agent Prompt Migration Summary

**Rewrote test_summarize.py with 20 tests for structure-aware pipeline; updated research, identity, and adverse_media prompts to reference relevant_links, evidence_used, and extraction_confidence**

## Performance

- **Duration:** 7 min
- **Started:** 2026-03-26T04:44:15Z
- **Completed:** 2026-03-26T04:51:37Z
- **Tasks:** 2
- **Files modified:** 2 (plus 5 prerequisite files from waves 1-4)

## Accomplishments
- Deleted all tests for removed functions (paragraph_pack, LlmSummarizeResponse, _chunk_and_embed) and wrote 20 new tests covering the complete structure-aware pipeline
- Tests cover: HTML-first acquisition, markdown fallback, structured output fields, lenient JSON parsing, confidence floor heuristic, cache reuse, supplier context, short content optimization, batch tool, backward-compat links, evidence bundle format, tier tagging
- Updated agent prompts in prompts.json: research, identity, and adverse_media now reference relevant_links, evidence_used, and extraction_confidence

## Task Commits

Each task was committed atomically:

1. **Task 1: Update test_summarize.py for new pipeline** - `3a9b8de` (test)
2. **Task 2: Update agent prompts for relevant_links** - `9c47ad4` (feat)

## Files Created/Modified
- `tests/test_summarize.py` - Complete rewrite: 20 tests for structure-aware evidence pipeline (was 18 tests for old chunk-and-embed pipeline)
- `srmf/conf/prompts.json` - Updated research, identity, adverse_media prompts with relevant_links guidance
- `srmf/tools/summarize.py` - Prerequisite: rewritten SummarizeTool from 16-04
- `srmf/tools/models.py` - Prerequisite: new models (SectionRecord, LinkRecord, EvidenceItem, RelevantLink, RankedEvidence, PageMetadata)
- `srmf/tools/scrape.py` - Prerequisite: added scrape_url_html function
- `srmf/tools/page_parser.py` - Prerequisite: new module for parse_html/parse_markdown
- `srmf/tools/evidence_ranker.py` - Prerequisite: new module for rank_evidence/apply_confidence_floor

## Decisions Made
- Mock deps pattern uses MagicMock with run_context.config_snapshot.source_catalog and assessment_store to match new ToolDeps interface (deps module was refactored in wave 1)
- Tests validate both new fields (relevant_links, evidence_used, extraction_confidence) and backward-compat deprecated links field per D-23
- Prompt updates are minimal: added SUMMARIZE OUTPUT guidance sections to identity and adverse_media, updated summarize returns description in research prompt

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Brought prerequisite modules into worktree**
- **Found during:** Task 1 (test writing)
- **Issue:** Worktree was on older codebase without 16-01 through 16-04 changes. SummarizeTool, models, scrape, page_parser, evidence_ranker, brightdata_mcp all needed the new versions.
- **Fix:** Extracted files from 16-04 commit (f96779a) into the worktree to unblock test writing.
- **Files modified:** srmf/tools/summarize.py, srmf/tools/models.py, srmf/tools/scrape.py, srmf/tools/brightdata_mcp.py, srmf/tools/page_parser.py, srmf/tools/evidence_ranker.py
- **Verification:** All imports succeed, all 20 test_summarize.py tests pass
- **Committed in:** 3a9b8de (Task 1 commit)

**2. [Rule 2 - Missing Critical] Also updated research prompt**
- **Found during:** Task 2 (prompt updates)
- **Issue:** The research prompt had "summarize returns links found on the page" which directly referenced the old output format. Plan only specified identity and adverse_media prompts.
- **Fix:** Updated research prompt to reference relevant_links with href, anchor_text, why_relevant, and extraction_confidence.
- **Files modified:** srmf/conf/prompts.json
- **Verification:** Python assertion confirms relevant_links in all three prompts
- **Committed in:** 9c47ad4 (Task 2 commit)

---

**Total deviations:** 2 auto-fixed (1 blocking, 1 missing critical)
**Impact on plan:** Prerequisite files necessary for test execution. Research prompt update necessary for correctness.

## Issues Encountered
- 15 test failures in unrelated test files (test_batch_tools.py, test_brightdata_mcp.py, test_budget.py) caused by the 16-01 through 16-04 infrastructure changes (new ToolDeps interface with run_context/assessment_store) being incompatible with old test mocking patterns. These are out-of-scope pre-existing issues from the parallel merge -- not caused by this plan's changes.

## Known Stubs
None -- all tests produce real assertions and all prompt changes are complete.

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- Phase 16 is complete: all 5 plans executed
- The structure-aware summarize pipeline is fully in place with models, parsing, ranking, extraction, and tests
- Agent prompts reference the new output format
- Remaining work: merge all wave branches, fix compatibility issues in test_batch_tools/test_brightdata_mcp/test_budget

## Self-Check: PASSED

- All files exist (tests/test_summarize.py, srmf/conf/prompts.json, 16-05-SUMMARY.md)
- Both commits found (3a9b8de, 9c47ad4)
- No references to deleted functions (paragraph_pack, LlmSummarizeResponse, _chunk_and_embed)
- No references to old settings (page_chunk_size, page_retrieval_top_k)
- All required test functions present
- 20/20 tests pass

---
*Phase: 16-structure-aware-summarize-pipeline*
*Completed: 2026-03-26*
