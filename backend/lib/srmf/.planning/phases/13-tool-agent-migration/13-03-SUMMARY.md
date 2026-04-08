---
phase: 13-tool-agent-migration
plan: 03
subsystem: agents
tags: [assessment-store, dependency-injection, prompt-snapshot, agent-wrappers]

requires:
  - phase: 13-01
    provides: "Evolved ToolDeps with run_context + assessment_store, config tool migration"
  - phase: 13-02
    provides: "Reference data tool migration"
provides:
  - All 6 agent wrappers using assessment_store instead of DataStore
  - pre_compute using assessment_store + reference_data_provider
  - prompts.py supporting PromptSnapshot path
  - SummarizeTool with config_snapshot + assessment_store split
  - RenderReportTool and RenderSanctionsAlertTool using AssessmentStore
  - AgentContext with assessment_store field
  - build_findings_summary with assessment_store parameter
affects: [13-04, 13-05]

tech-stack:
  added: []
  patterns:
    - "Agent wrappers take assessment_store: Any (narrow param) instead of store: DataStore"
    - "pre_compute takes assessment_store + reference_data as separate explicit params"
    - "Prompt loading supports PromptSnapshot for frozen config path"
    - "SummarizeTool splits config_snapshot (catalog) from assessment_store (page_cache)"

key-files:
  created: []
  modified:
    - srmf/agents/runner.py
    - srmf/agents/context.py
    - srmf/agents/prompts.py
    - srmf/agents/pre_compute.py
    - srmf/agents/identity_agent.py
    - srmf/agents/adverse_media_agent.py
    - srmf/agents/disclosure_agent.py
    - srmf/agents/gap_filler_agent.py
    - srmf/agents/scoring_agent.py
    - srmf/agents/narrative_agent.py
    - srmf/tools/summarize.py
    - srmf/tools/report.py

key-decisions:
  - "AgentContext uses assessment_store field (typed as Any to avoid import cycle)"
  - "Agent wrappers receive run_context: Any | None = None for prompt_snapshot access"
  - "pre_compute takes reference_data and catalog as separate params from run_context"
  - "gap_filler accesses risk_framework via run_context.config_snapshot, None fallback graceful"
  - "build_finding_record called with catalog= kwarg instead of store= in pre_compute"
  - "RenderReportTool takes (config: AssessmentConfigSnapshot, store: AssessmentStore)"

patterns-established:
  - "Agent wrapper signature: assessment_store + run_context optional params"
  - "Prompt loading: prompt_snapshot kwarg for frozen config path, None fallback to disk"

requirements-completed: [DATA-05]

duration: 9min
completed: 2026-03-25
---

# Plan 13-03: Mutable State Tools + Agent Wrapper Migration Summary

**All 6 agent wrappers, pre_compute, prompts, summarize, and report tools migrated from DataStore to AssessmentStore with PromptSnapshot support**

## Performance

- **Duration:** 9 min
- **Started:** 2026-03-25T08:48:46Z
- **Completed:** 2026-03-25T08:57:22Z
- **Tasks:** 2
- **Files modified:** 12

## Accomplishments
- Migrated SummarizeTool and SummarizeBatchTool to use config_snapshot for source catalog and assessment_store for page_cache
- Migrated RenderReportTool to take AssessmentConfigSnapshot + AssessmentStore (sync config reads, async store reads)
- Migrated RenderSanctionsAlertTool to take AssessmentStore (fetch_all replaces all())
- Migrated all 6 agent wrappers (identity, adverse_media, disclosure, gap_filler, scoring, narrative) from store: DataStore to assessment_store: Any
- Migrated pre_compute to take assessment_store + reference_data as explicit params, using catalog= for build_finding_record
- Extended prompts.py to support PromptSnapshot path alongside legacy disk-based loading
- Updated AgentContext.store to AgentContext.assessment_store in runner.py
- Updated build_findings_summary to take assessment_store parameter with fetch_all

## Task Commits

1. **Task 1: Migrate mutable state tools (summarize, report)** - `efbbec9` (feat)
2. **Task 2: Migrate agent infrastructure + all wrappers + pre_compute + prompts** - `285a32a` (feat)

## Files Created/Modified
- `srmf/tools/summarize.py` - SummarizeTool/SummarizeBatchTool: config_snapshot + assessment_store split
- `srmf/tools/report.py` - RenderReportTool: AssessmentConfigSnapshot + AssessmentStore; RenderSanctionsAlertTool: AssessmentStore
- `srmf/agents/runner.py` - AgentContext: store -> assessment_store
- `srmf/agents/context.py` - build_findings_summary: assessment_store param, fetch_all
- `srmf/agents/prompts.py` - PromptSnapshot support, backward-compat disk loading
- `srmf/agents/pre_compute.py` - assessment_store + reference_data + catalog params
- `srmf/agents/identity_agent.py` - assessment_store + run_context params
- `srmf/agents/adverse_media_agent.py` - assessment_store + run_context params
- `srmf/agents/disclosure_agent.py` - assessment_store + run_context params
- `srmf/agents/gap_filler_agent.py` - assessment_store + run_context, risk_framework from config_snapshot
- `srmf/agents/scoring_agent.py` - assessment_store + run_context params
- `srmf/agents/narrative_agent.py` - assessment_store + run_context, sanctions alert with AssessmentStore

## Decisions Made
- AgentContext.assessment_store typed as `Any` to avoid import cycle (matches existing pattern)
- Agent wrappers receive `run_context: Any | None = None` -- optional during transition, graph.py passes it in Plan 04
- pre_compute extracts `catalog` from `run_context.config_snapshot.source_catalog` for `build_finding_record(catalog=)`
- gap_filler gracefully falls back when run_context is None (gaps rendered as-is without translation)
- RenderReportTool constructor changed to take `config: AssessmentConfigSnapshot` as first arg + `store: AssessmentStore`
- pre_compute still imports PipelineInput from store.base (Pydantic model, not DataStore class -- Plan 04 moves it)

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered
None.

## Next Phase Readiness
- All production agent/tool code uses assessment_store instead of DataStore
- Plan 04 can rewire graph.py, CLI, and fix tests
- research_agent.py (unused legacy) and graph.py still reference DataStore -- Plan 04 scope

## Self-Check: PASSED

All 12 modified files verified on disk. Both task commits (efbbec9, 285a32a) confirmed in git log.

---
*Phase: 13-tool-agent-migration*
*Completed: 2026-03-25*
