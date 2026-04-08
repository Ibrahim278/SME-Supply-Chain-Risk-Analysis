---
phase: 06-scoring-narrative
plan: 03
subsystem: reporting
tags: [report-generation, markdown-template, json-output, source-citations, edd-checklist, deterministic-formatter]

# Dependency graph
requires:
  - phase: 06-scoring-narrative
    provides: "Plan 06-02: ScoringOutcome, confidence grade, red flags, composite score"
provides:
  - "RenderReportTool: pure markdown+JSON report formatter following FRAMEWORK.md section 10"
  - "ReportJson persisted to store via save_report"
  - "Requires Verification section for needs_review findings"
  - "Tier 4 unverified labeling in sources section"
  - "Research gaps annotation in theme scores"
affects: [07-agent-orchestration, 08-cli-integration]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Pure formatter pattern: no LLM, deterministic output from structured inputs"
    - "Sentinel-based mock factory for distinguishing 'not provided' from 'explicitly None'"
    - "Source dedup by (source_id, source_domain) tuple with tier-based sort"

key-files:
  created:
    - tests/test_report.py
  modified:
    - srmf/tools/report.py

key-decisions:
  - "Entity profile preferred over pipeline_input for supplier name/country resolution"
  - "Research gaps set from ScoringOutcome annotated as 'No data available' in theme scores table"
  - "Tier 4 sources get [unverified] label; tier 3 and below do not"
  - "Needs_review entity name extracted from raw_data.entity_name or raw_data.matched_name with fallback to summary"

patterns-established:
  - "Report template structure: header, overall, theme scores, red flags/EDD, requires verification, risk narrative, executive summary, key gaps, change alerts, sources"
  - "Source citation dedup: (source_id, source_domain) key for uniqueness"

requirements-completed: [REPT-01, REPT-02, REPT-03, REPT-04, REPT-05]

# Metrics
duration: 13min
completed: 2026-03-17
---

# Phase 6 Plan 03: Report Generation Summary

**Deterministic markdown+JSON report tool following FRAMEWORK.md section 10 template with source citations, EDD checklist, requires verification section, and research gap annotations -- 33 tests passing**

## Performance

- **Duration:** 13 min
- **Started:** 2026-03-17T11:08:11Z
- **Completed:** 2026-03-17T11:21:00Z
- **Tasks:** 1
- **Files modified:** 2

## Accomplishments
- RenderReportTool implemented as pure formatter -- same inputs always produce same output
- Markdown report contains all FRAMEWORK.md section 10 sections: header, overall score, theme scores, red flags/EDD, requires verification, risk narrative, key gaps, change alerts, sources
- JSON report (ReportJson) mirrors all markdown content fields
- Tier 4 sources labeled [unverified], research gaps annotated as "No data" in theme scores
- Report persisted to store via save_report for downstream consumption
- 33 new tests all passing, 439 total test suite

## Task Commits

Each task was committed atomically:

1. **Task 1: RenderReportTool implementation** - `e077d5a` (test RED) + `2ef1b1a` (feat GREEN)
   - TDD RED: 33 failing tests for all report sections, JSON output, determinism, persistence
   - TDD GREEN: Full implementation with all sections, store integration, metadata resolution

## Files Created/Modified
- `srmf/tools/report.py` - Implemented RenderReportTool with _build_markdown helper, replacing NotImplementedError stub
- `tests/test_report.py` - 33 tests: markdown header, overall score, theme scores (with research gap annotation), red flags/EDD (YES/NO, checklist, triggered flags), requires verification (needs_review findings), risk narrative (per-theme + executive summary), sources (tier 4 unverified, sorted by tier), key gaps, change alerts, JSON report (all fields, edd_required, sources list), determinism, store persistence, supplier metadata (entity_profile vs pipeline_input fallback), missing outcome error

## Decisions Made
- **Entity profile preferred**: Supplier name and country come from entity_profile (enriched by Research agent) with pipeline_input as fallback. Sector always from pipeline_input since entity_profile doesn't carry sector.
- **Research gaps annotation**: Themes listed in ScoringOutcome.research_gaps get " -- No data available" suffix in theme scores table. Themes scoring 0 with actual evidence do NOT get this annotation.
- **Tier 4 unverified**: Sources with source_tier >= 4 get [unverified] label in the SOURCES section. Applied at source level, not finding level.
- **Needs_review entity name**: Extracted from raw_data.entity_name or raw_data.matched_name with fallback to finding summary. Category used for "what to verify" context.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Fixed mock factory sentinel for None parameters**
- **Found during:** Task 1 (TDD GREEN)
- **Issue:** _make_mock_store used `if entity_profile is not None` which couldn't distinguish "not provided" from "explicitly None"
- **Fix:** Added _SENTINEL object for default parameter detection
- **Files modified:** tests/test_report.py
- **Verification:** All 33 tests pass including fallback-to-pipeline test

---

**Total deviations:** 1 auto-fixed (1 bug in test mock factory)
**Impact on plan:** Fix corrected test infrastructure. No scope creep.

## Issues Encountered
None.

## User Setup Required
None -- no external service configuration required.

## Next Phase Readiness
- All Phase 6 scoring and report tools fully implemented (no NotImplementedError stubs remain)
- Complete scoring pipeline: theme scoring -> confidence -> red flags -> save outcome -> report generation
- Ready for Phase 7 (agent orchestration) which wires these tools into LangGraph agents
- Narrative agent toolset [get_findings, get_scores, render_report] all operational

## Self-Check: PASSED

All files verified present. All commits verified in git log.

---
*Phase: 06-scoring-narrative*
*Completed: 2026-03-17*
