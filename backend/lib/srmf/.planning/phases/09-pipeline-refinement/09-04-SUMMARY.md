---
phase: 09-pipeline-refinement
plan: 04
subsystem: agents
tags: [prompts, templates, sanctions-alert, short-circuit, narrative, report]

# Dependency graph
requires:
  - phase: 09-03
    provides: parallel agent wrappers with inline preambles, build_findings_summary
provides:
  - 4 per-agent prompt templates in prompts.json (identity, adverse_media, disclosure, gap_filler)
  - RenderSanctionsAlertTool for short-circuit sanctions path
  - Narrative agent short-circuit routing (sanctions alert vs full report)
affects: [09-05, narrative, scoring]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Per-agent prompt templates with pre-compute awareness, scope constraints, stop conditions"
    - "Short-circuit path bypasses LLM entirely for sanctions alert (pure template render)"

key-files:
  created: []
  modified:
    - srmf/conf/prompts.json
    - srmf/agents/identity_agent.py
    - srmf/agents/adverse_media_agent.py
    - srmf/agents/disclosure_agent.py
    - srmf/agents/gap_filler_agent.py
    - srmf/agents/prompts.py
    - srmf/agents/narrative_agent.py
    - srmf/tools/report.py
    - srmf/tools/models.py
    - srmf/tools/registry.py
    - tests/test_prompts.py
    - tests/test_report.py
    - tests/test_batch_tools.py

key-decisions:
  - "Gap-filler template receives {research_gaps} as pre-formatted natural language (translated by _translate_gaps in wrapper)"
  - "Sanctions alert is a pure template render (no LLM) -- narrative_agent short-circuits before creating any agent"
  - "RenderSanctionsAlertTool added to narrative toolset for agent-accessible use, but short-circuit calls it directly"

patterns-established:
  - "load_prompt(agent_name, variables) replaces inline preamble + research prompt pattern"
  - "Short-circuit detection at wrapper level, not tool level"

requirements-completed: [REFN-06, REFN-07]

# Metrics
duration: 9min
completed: 2026-03-19
---

# Phase 09 Plan 04: Alerts & Prompts Summary

**Per-agent prompt templates with pre-compute awareness/scope/stop constraints in prompts.json; sanctions alert report for short-circuit path with entity match details, OpenSanctions link, country snapshot, and EDD recommendation**

## Performance

- **Duration:** 9 min
- **Started:** 2026-03-19T22:32:54Z
- **Completed:** 2026-03-19T22:42:36Z
- **Tasks:** 2
- **Files modified:** 13

## Accomplishments
- Added 4 new prompt templates (identity, adverse_media, disclosure, gap_filler) to prompts.json with pre-compute awareness, scope constraints, and stop conditions
- Migrated all 4 sub-agent wrappers from inline preamble + research prompt to dedicated load_prompt() templates
- Built RenderSanctionsAlertTool that renders entity match details, OpenSanctions link, country risk snapshot, and EDD recommendation
- Updated narrative_agent to route short_circuit -> direct template render (no LLM), normal -> full agent flow

## Task Commits

Each task was committed atomically:

1. **Task 1: Add per-agent prompt templates to prompts.json** - `421b32b` (feat)
2. **Task 2: Sanctions alert report for short-circuit path** - `8fb36ff` (feat)

## Files Created/Modified
- `srmf/conf/prompts.json` - Added identity, adverse_media, disclosure, gap_filler templates
- `srmf/agents/identity_agent.py` - Switched to load_prompt("identity", vars) with disambiguation config
- `srmf/agents/adverse_media_agent.py` - Switched to load_prompt("adverse_media", vars)
- `srmf/agents/disclosure_agent.py` - Switched to load_prompt("disclosure", vars)
- `srmf/agents/gap_filler_agent.py` - Switched to load_prompt("gap_filler", vars) with {research_gaps}
- `srmf/agents/prompts.py` - Updated docstring for new agent names
- `srmf/agents/narrative_agent.py` - Added short_circuit routing, _render_sanctions_alert helper
- `srmf/tools/report.py` - Added RenderSanctionsAlertTool class
- `srmf/tools/models.py` - Added SanctionsAlertInput and SanctionsAlertData models
- `srmf/tools/registry.py` - Added render_sanctions_alert to narrative toolset
- `tests/test_prompts.py` - 17 tests covering all templates and constraints
- `tests/test_report.py` - 6 new sanctions alert tests (39 total)
- `tests/test_batch_tools.py` - Updated narrative toolset count assertion

## Decisions Made
- Gap-filler template receives {research_gaps} as pre-formatted natural language -- the _translate_gaps function in the wrapper does the theme ID to description translation, and the result is injected as the {research_gaps} variable
- Sanctions alert is a pure template render (no LLM involved) -- the narrative_agent detects short_circuit=True and calls RenderSanctionsAlertTool.run() directly, bypassing agent creation entirely
- RenderSanctionsAlertTool reads entity match details from store findings' raw_data (entity_id, matched_name, score, datasets) and builds OpenSanctions link from entity_id

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Fixed registry test assertion after adding render_sanctions_alert**
- **Found during:** Task 2
- **Issue:** test_batch_tools.py had a hardcoded assertion `len(ts.narrative) == 3` that failed after adding render_sanctions_alert to the narrative toolset
- **Fix:** Updated assertion to `== 4` and added "render_sanctions_alert" to expected tools list
- **Files modified:** tests/test_batch_tools.py
- **Verification:** Full test suite passes (571 tests)
- **Committed in:** 8fb36ff (Task 2 commit)

**2. [Rule 1 - Bug] Added missing scope and pre-compute keywords to gap_filler template**
- **Found during:** Task 1
- **Issue:** Gap-filler template used "GAPS TO FILL" and "EXISTING FINDINGS" but lacked the exact keywords "YOUR SCOPE" and "already done" that the test assertions check for
- **Fix:** Added "YOUR SCOPE: Fill ONLY the gaps listed below" and changed "EXISTING FINDINGS (from previous agents)" to "EXISTING FINDINGS (already done by previous agents -- DO NOT repeat)"
- **Files modified:** srmf/conf/prompts.json
- **Verification:** All 17 prompt tests pass
- **Committed in:** 421b32b (Task 1 commit)

---

**Total deviations:** 2 auto-fixed (2 bugs)
**Impact on plan:** Both fixes necessary for test correctness and template consistency. No scope creep.

## Issues Encountered
None

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- All prompt templates in place for sub-agents
- Sanctions alert report ready for short-circuit path
- Ready for Phase 09 Plan 05 (observability/SSE if applicable)

## Self-Check: PASSED

All 13 modified files verified on disk. Both task commits (421b32b, 8fb36ff) verified in git log.

---
*Phase: 09-pipeline-refinement*
*Completed: 2026-03-19*
