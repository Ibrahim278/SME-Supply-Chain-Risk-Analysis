---
phase: 16-structure-aware-summarize-pipeline
plan: 01
subsystem: tools
tags: [pydantic, beautifulsoup4, brightdata, scrape, evidence, settings]

# Dependency graph
requires:
  - phase: 10-packaging-settings
    provides: SrmfSettings frozen dataclass with from_env()
  - phase: 11-protocols-providers
    provides: BrightDataClient Protocol, DefaultBrightDataClient, NullBrightDataClient
  - phase: 05-web-intelligence
    provides: SummarizeTool, scrape.py, brightdata_mcp.py, SummarizeData model
provides:
  - SectionRecord, LinkRecord, EvidenceItem, RelevantLink, PageMetadata, RankedEvidence Pydantic models
  - SummarizeData extended with evidence_used, relevant_links, answers, gaps, extraction_confidence
  - BrightData HTML scrape path (Protocol -> Provider -> MCP wrapper -> scrape.py)
  - SrmfSettings evidence pipeline params (evidence_max_sections, evidence_max_links, evidence_max_section_chars, summarize_short_threshold)
  - beautifulsoup4 dependency installed
affects: [16-02-page-parser, 16-03-evidence-ranker, 16-04-summarize-orchestrator, 16-05-tests-prompts]

# Tech tracking
tech-stack:
  added: [beautifulsoup4>=4.12]
  patterns: [HTML-first scrape with markdown fallback, structured evidence pipeline models]

key-files:
  created: [tests/test_evidence_models.py]
  modified: [srmf/tools/models.py, srmf/interfaces.py, srmf/providers/brightdata.py, srmf/tools/brightdata_mcp.py, srmf/tools/scrape.py, srmf/settings.py, srmf/config.py, srmf/tools/summarize.py, pyproject.toml, tests/test_settings.py, tests/test_summarize.py, tests/test_interfaces.py]

key-decisions:
  - "SummarizeData new fields all optional with defaults -- zero backward compatibility breakage"
  - "scrape_url_html does NOT add to _failed_domains on failure -- HTML failure is not domain-level"
  - "evidence_max_section_chars replaces page_chunk_size as paragraph_pack target_size"

patterns-established:
  - "HTML scrape parallel path: scrape_url_html() alongside scrape_url(), no shared state mutation"
  - "Evidence models placed between PageLink and SourceEntry in models.py, maintaining file organization"

requirements-completed: [D-01, D-02, D-03, D-22, D-23, D-33, D-36]

# Metrics
duration: 8min
completed: 2026-03-26
---

# Phase 16 Plan 01: Foundation Models, Settings, and HTML Scrape Layer Summary

**6 Pydantic evidence models, BrightData HTML scrape path, and SrmfSettings evidence pipeline params replacing page_chunk_size/page_retrieval_top_k**

## Performance

- **Duration:** 8 min
- **Started:** 2026-03-26T04:12:37Z
- **Completed:** 2026-03-26T04:20:55Z
- **Tasks:** 3
- **Files modified:** 12

## Accomplishments
- 6 new Pydantic models (SectionRecord, LinkRecord, EvidenceItem, RelevantLink, PageMetadata, RankedEvidence) importable from srmf.tools.models
- SummarizeData extended with 5 optional fields (evidence_used, relevant_links, answers, gaps, extraction_confidence) -- full backward compatibility
- BrightData HTML scrape path: BrightDataClient.scrape_html() -> DefaultBrightDataClient -> brightdata_scrape_html() -> scrape_url_html()
- SrmfSettings: 4 new evidence params, 2 old params removed, all references updated

## Task Commits

Each task was committed atomically:

1. **Task 1 (RED): Add failing tests for evidence models** - `f7baed3` (test)
2. **Task 1 (GREEN): Add 6 evidence pipeline models and extend SummarizeData** - `4971035` (feat)
3. **Task 2: BrightData HTML scrape layer** - `bf6a577` (feat)
4. **Task 3: Update SrmfSettings for evidence pipeline** - `fb24d59` (feat)

## Files Created/Modified
- `srmf/tools/models.py` -- Added SectionRecord, LinkRecord, EvidenceItem, RelevantLink, PageMetadata, RankedEvidence; extended SummarizeData
- `srmf/interfaces.py` -- Added scrape_html() to BrightDataClient Protocol
- `srmf/providers/brightdata.py` -- Added scrape_html() to DefaultBrightDataClient and NullBrightDataClient
- `srmf/tools/brightdata_mcp.py` -- Added brightdata_scrape_html() module-level wrapper
- `srmf/tools/scrape.py` -- Added scrape_url_html() function with domain tracking and HTML validation
- `srmf/settings.py` -- Replaced page_chunk_size/page_retrieval_top_k with evidence_max_sections/links/section_chars/summarize_short_threshold
- `srmf/config.py` -- Updated compatibility layer env var mappings
- `srmf/tools/summarize.py` -- SummarizeTool reads new settings, removed _SHORT_THRESHOLD class attr
- `pyproject.toml` -- Added beautifulsoup4>=4.12 dependency
- `tests/test_evidence_models.py` -- 11 tests for new models and SummarizeData extensions
- `tests/test_settings.py` -- Updated for new settings field names
- `tests/test_summarize.py` -- Updated paragraph_pack target_size reference
- `tests/test_interfaces.py` -- Updated expected BrightDataClient methods to include scrape_html

## Decisions Made
- SummarizeData new fields all optional with defaults -- zero backward compatibility breakage
- scrape_url_html does NOT add to _failed_domains on failure -- HTML failure is not domain-level (markdown path still works)
- evidence_max_section_chars (5000) replaces page_chunk_size (1000) as paragraph_pack target_size -- larger chunks for evidence-oriented extraction

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Updated test_interfaces.py for scrape_html method**
- **Found during:** Task 2 (BrightData HTML scrape layer)
- **Issue:** test_brightdata_client_methods expected exactly 4 methods; adding scrape_html broke the assertion
- **Fix:** Updated expected set and _Good class to include scrape_html
- **Files modified:** tests/test_interfaces.py
- **Verification:** pytest tests/test_interfaces.py passes
- **Committed in:** bf6a577 (Task 2 commit)

---

**Total deviations:** 1 auto-fixed (1 bug)
**Impact on plan:** Necessary test update to match Protocol change. No scope creep.

## Issues Encountered
- Worktree was at an older commit point (pre-phase 10) -- merged build-final branch to get the target codebase. Fast-forward merge, no conflicts.

## Next Phase Readiness
- All 6 data models ready for page_parser.py (Plan 16-02) to produce SectionRecord/LinkRecord
- All 6 data models ready for evidence_ranker.py (Plan 16-03) to consume/produce RankedEvidence
- HTML scrape path ready for SummarizeTool orchestrator rewrite (Plan 16-04) to call scrape_url_html()
- Settings ready for all downstream plans to read evidence_max_* params
- beautifulsoup4 installed and available for page_parser.py (Plan 16-02)

## Self-Check: PASSED

- All 13 created/modified files verified present on disk
- All 4 commit hashes (f7baed3, 4971035, bf6a577, fb24d59) verified in git log
- No new stubs introduced (4 pre-existing TODOs in models.py are out of scope)

---
*Phase: 16-structure-aware-summarize-pipeline*
*Completed: 2026-03-26*
