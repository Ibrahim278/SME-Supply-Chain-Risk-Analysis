---
phase: 16-structure-aware-summarize-pipeline
plan: 02
subsystem: tools
tags: [beautifulsoup4, html-parsing, markdown-parsing, section-extraction, link-extraction]

# Dependency graph
requires:
  - phase: 16-01
    provides: SectionRecord and LinkRecord Pydantic models in srmf/tools/models.py
provides:
  - parse_html() function for HTML-to-SectionRecord/LinkRecord conversion
  - parse_markdown() function for markdown-to-SectionRecord/LinkRecord conversion
  - Boilerplate removal (nav, header, footer, aside, class-pattern matching)
  - Main-content extraction (main, article, role=main selectors)
  - Table-to-text pipe-delimited conversion
  - Link context extraction (anchor_text, surrounding_text, heading_path, is_same_domain)
  - Junk link filtering (javascript:, mailto:, tel:, fragment-only)
  - Vague anchor detection (full-match only, 15 known phrases)
  - Link deduplication by normalized href with richest-context selection
  - Oversized section sub-splitting at paragraph boundaries (5k char threshold)
affects: [16-03-evidence-ranker, 16-04-summarize-pipeline, 16-05-agent-integration]

# Tech tracking
tech-stack:
  added: [beautifulsoup4]
  patterns: [heading-stack-tracking, paragraph-boundary-subsplit, normalized-href-dedup]

key-files:
  created:
    - srmf/tools/page_parser.py
    - tests/test_page_parser.py
    - tests/fixtures/sample_html_page.html
    - tests/fixtures/sample_html_minimal.html
  modified:
    - srmf/tools/models.py

key-decisions:
  - "SectionRecord/LinkRecord models added to local worktree models.py for parallel execution (Plan 01 adds canonical versions)"
  - "heading_stack uses dict[int, str] keyed by heading level for gap-free hierarchy tracking (D-07)"
  - "Subsplit uses .1, .2 suffixes on section_id to preserve traceability to parent section"
  - "Link dedup scores by (non-vague, anchor length, surrounding length) tuple for deterministic winner selection"

patterns-established:
  - "Heading stack pattern: dict keyed by level index, truncate keys >= current level on new heading"
  - "Content root selection: main-content selectors first, then boilerplate removal fallback, then full document if empty"

requirements-completed: [D-04, D-05, D-06, D-07, D-08, D-09, D-10, D-11, D-12, D-13, D-14, D-15, D-16, D-17, D-32, D-34, D-37]

# Metrics
duration: 6min
completed: 2026-03-26
---

# Phase 16 Plan 02: Page Parser Summary

**HTML and markdown page parser with BeautifulSoup4 boilerplate removal, heading-based section splitting, table-to-text, and link context extraction**

## Performance

- **Duration:** 6 min
- **Started:** 2026-03-26T04:24:59Z
- **Completed:** 2026-03-26T04:31:57Z
- **Tasks:** 2
- **Files modified:** 5

## Accomplishments
- Created page_parser.py module (460 lines) implementing all 13 parsing decisions (D-05 through D-17)
- 29 passing tests covering boilerplate removal, heading parsing, text extraction, tables, links, filtering, dedup, splits, and markdown fallback
- Two HTML test fixtures: full page with boilerplate/tables/links and minimal page without headings

## Task Commits

Each task was committed atomically:

1. **Task 1: Create page_parser.py** - `5a5a0b5` (feat)
2. **Task 2: Create test_page_parser.py and HTML fixtures** - `59fb354` (test)

## Files Created/Modified
- `srmf/tools/page_parser.py` - HTML and markdown parsing into SectionRecord/LinkRecord with boilerplate removal, heading-based section splitting, table-to-text, link context extraction, junk filtering, vague anchor detection, deduplication, oversized section sub-splitting
- `srmf/tools/models.py` - Added SectionRecord and LinkRecord Pydantic models (parallel with Plan 01)
- `tests/test_page_parser.py` - 29 test functions across 11 test classes covering all parsing behaviors
- `tests/fixtures/sample_html_page.html` - Synthetic HTML with main/nav/header/footer/aside/table/h1-h3/links including junk and duplicate
- `tests/fixtures/sample_html_minimal.html` - Minimal HTML page with no heading structure

## Decisions Made
- Added SectionRecord/LinkRecord to local models.py for parallel execution since Plan 01 adds the canonical versions in a separate worktree
- heading_stack implemented as dict[int, str] keyed by heading level, providing clean gap-free hierarchy tracking per D-07
- Link dedup uses richness score tuple (non-vague penalty, anchor length, surrounding length) for deterministic winner selection
- _find_containing_section uses text prefix matching against section text for link-to-section mapping

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Fixed test fixture HTML generating nested paragraph tags**
- **Found during:** Task 1 (TDD GREEN phase)
- **Issue:** Test HTML `"<p>text " * 10 + "</p>"` created nested `<p>` tags that HTML parser auto-closed, producing huge single paragraphs instead of separate ones
- **Fix:** Changed fixture generation to use proper `<p>text</p>` per paragraph
- **Files modified:** tests/test_page_parser.py
- **Verification:** test_subsplit_large_section passes with correct section sizes
- **Committed in:** 5a5a0b5 (Task 1 commit)

---

**Total deviations:** 1 auto-fixed (1 bug)
**Impact on plan:** Test fixture fix was necessary for correct behavior verification. No scope creep.

## Issues Encountered
None

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- page_parser.py ready for consumption by evidence_ranker.py (Plan 03)
- parse_html() and parse_markdown() provide the structural backbone for ranked evidence extraction
- SectionRecord and LinkRecord models established in models.py for downstream use

## Self-Check: PASSED

All created files verified to exist. All commit hashes verified in git log.

---
*Phase: 16-structure-aware-summarize-pipeline*
*Completed: 2026-03-26*
