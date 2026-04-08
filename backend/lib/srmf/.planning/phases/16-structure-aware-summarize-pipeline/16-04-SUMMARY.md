---
phase: 16-structure-aware-summarize-pipeline
plan: 04
subsystem: web-intelligence
tags: [summarize, evidence-extraction, html-parsing, evidence-ranking, llm]

# Dependency graph
requires:
  - phase: 16-01
    provides: "SectionRecord, LinkRecord, EvidenceItem, RelevantLink, RankedEvidence models, SummarizeData extensions, scrape_url_html, settings"
  - phase: 16-02
    provides: "parse_html, parse_markdown functions"
  - phase: 16-03
    provides: "rank_evidence, apply_confidence_floor, is_short_content functions"
provides:
  - "Rewritten SummarizeTool with HTML-first scrape -> parse -> rank -> extract pipeline"
  - "SummarizeTool.run_with_content() for batch tool delegation"
  - "SummarizeBatchTool updated to use markdown parser via run_with_content"
  - "paragraph_pack() deleted from codebase"
  - "Structured evidence extraction with LLM via _EXTRACTION_SYSTEM prompt"
affects: [16-05-agent-prompt-updates, adverse_media_agent, identity_agent]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "HTML-first content acquisition with markdown fallback"
    - "Structured evidence bundle formatting with section/link IDs for LLM"
    - "Lenient JSON parsing with field-level defaults for LLM response"
    - "Confidence floor heuristic based on evidence volume"

key-files:
  created: []
  modified:
    - srmf/tools/summarize.py

key-decisions:
  - "Tasks 1 and 2 implemented atomically in single commit since both modify the same file"
  - "SummarizeTool.run_with_content() added as public method for batch tool delegation"
  - "Backward-compat: deprecated links field populated from relevant_links via PageLink mapping"
  - "Supplier context read from assessment_store.pipeline_input() with fallback to deps.supplier_country"

patterns-established:
  - "Evidence bundle: structured markdown with section IDs (S-01) and link table for LLM citation"
  - "Lenient JSON parsing: parse available fields, fill missing with defaults, only summary absence triggers raw fallback"
  - "Short content optimization: content under threshold includes ALL sections without ranking"

requirements-completed: [D-04, D-21, D-24, D-25, D-26, D-27, D-28, D-30, D-31, D-35]

# Metrics
duration: 4min
completed: 2026-03-26
---

# Phase 16 Plan 04: SummarizeTool Integration Summary

**Rewrote SummarizeTool with HTML-first scrape -> parse -> rank -> extract pipeline, replacing naive paragraph_pack + cosine top-k with structured evidence extraction using page_parser and evidence_ranker modules**

## Performance

- **Duration:** 4 min
- **Started:** 2026-03-26T04:36:36Z
- **Completed:** 2026-03-26T04:40:22Z
- **Tasks:** 2
- **Files modified:** 1

## Accomplishments

- Rewrote SummarizeTool.run() with full structure-aware pipeline: HTML-first scrape, section/link parsing via page_parser, hybrid evidence ranking via evidence_ranker, structured LLM extraction with citation IDs
- Deleted paragraph_pack(), LlmSummarizeResponse, _SYSTEM_PROMPT, _chunk_and_embed, _retrieve_top_chunks, _select_text, _llm_summarize
- Added structured evidence extraction with new _EXTRACTION_SYSTEM prompt that outputs JSON with evidence_used, relevant_links, answers, gaps, confidence
- Updated SummarizeBatchTool to use markdown parser via SummarizeTool.run_with_content() instead of removed _process_content()
- Implemented structured cache (page_cache) for section records + embeddings to avoid re-parsing and re-embedding

## Task Commits

Tasks 1 and 2 were implemented atomically since both modify the same file:

1. **Task 1: Rewrite SummarizeTool with structure-aware pipeline** - `f96779a` (feat)
2. **Task 2: Update SummarizeBatchTool to use markdown parser** - included in `f96779a` (same file, same commit)

## Files Created/Modified

- `srmf/tools/summarize.py` - Complete rewrite: HTML-first pipeline with parse -> rank -> extract, batch tool updated to use run_with_content()

## Decisions Made

- Tasks 1 and 2 implemented atomically: both modify summarize.py and the batch tool's changes (using run_with_content instead of _process_content) were natural part of the same rewrite
- Supplier context fallback: pipeline_input() preferred, falls back to deps.supplier_country for country and empty string for name/sector
- Evidence bundle format uses structured markdown with ### [S-01] headings and pipe-delimited link table for LLM consumption
- Backward-compat: deprecated `links` field populated from `relevant_links` via PageLink(url=rl.href, anchor_text=rl.anchor_text)

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

- Pre-existing test failure in test_e2e_graph.py (mock argument mismatch for pre_compute) - unrelated to summarize changes, confirmed by running test against pre-change code
- Pre-existing test failure in test_package_install.py (wheel install) - unrelated infrastructure issue

## Known Stubs

None - all methods are fully implemented with real logic.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- SummarizeTool fully wired with structure-aware pipeline, ready for agent prompt updates (Plan 16-05)
- Agents consuming SummarizeData output (adverse_media, identity) need prompt updates to use relevant_links and evidence_used fields
- All 843 non-summarize tests pass

---
*Phase: 16-structure-aware-summarize-pipeline*
*Completed: 2026-03-26*
