---
phase: 06-scoring-narrative
plan: 01
subsystem: scoring
tags: [scoring-engine, risk-framework, config-driven, findings, pydantic, two-pass]

# Dependency graph
requires:
  - phase: 01-foundation
    provides: "ToolBase, DataStore, RiskFramework accessors"
  - phase: 04-country-risk-human-rights
    provides: "Country risk tools (CPI, EPI, WGI, ITUC, GSI, TIP)"
provides:
  - "GetScoringRulesTool: returns theme rules from risk_framework.json"
  - "CalculateThemeScoreTool: config-driven scoring engine for all 4 types"
  - "SaveFindingTool/GetFindingsTool: findings CRUD"
  - "SaveEntityProfileTool/SaveIdentifiedPersonTool: entity persistence"
  - "ScoringOutcome and PipelineInput models in store layer"
  - "DataStore.all() method for collection enumeration"
  - "risk_framework.json migration: interpretation_key, raw_data_key, scoring_guidance, evaluation+indicator_ids"
affects: [06-02-confidence-redflags, 06-03-report, 07-agent-orchestration]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Config-driven scoring type dispatch (fixed/ordinal/range/continuous)"
    - "Two-pass judgemental flow: pass 1 returns needs_judgment, pass 2 accepts overrides"
    - "Clear indicator evidence-gating with source presence + no-risk check"
    - "Hard floor mitigating cap for T3"
    - "Tier 4 entity_multiplier for web evidence scoring"
    - "Deterministic dedup: best finding by lowest tier, highest confidence"

key-files:
  created:
    - tests/test_findings_store.py
    - tests/test_scoring_engine.py
  modified:
    - srmf/conf/risk_framework.json
    - srmf/tools/models.py
    - srmf/store/base.py
    - srmf/store/file_store.py
    - srmf/store/__init__.py
    - srmf/tools/findings.py
    - srmf/tools/scoring.py

key-decisions:
  - "Normalization direction inferred from interpretation_rules threshold ordering (descending=invert, ascending=direct)"
  - "Clear indicator fires at range_min points (lowest risk), not midpoint"
  - "Tier 4 multiplier NOT applied to judgemental overrides (agent already factored in source quality)"
  - "Mitigating cap applied AFTER all indicators scored, before score cap"

patterns-established:
  - "Two-pass scoring: deterministic indicators scored automatically, judgemental deferred with scoring_guidance"
  - "Config-driven type dispatch: scoring['type'] routes to fixed/ordinal/range/continuous handlers"
  - "Evidence-gated clear indicators: source presence + no non-clear indicators fired"

requirements-completed: [SCOR-01, SCOR-02, SCOR-03, SCOR-06, SCOR-07]

# Metrics
duration: 11min
completed: 2026-03-17
---

# Phase 6 Plan 01: Scoring Engine Summary

**Config-driven scoring engine with 4 scoring types (fixed/ordinal/range/continuous), mitigating cap, clear indicator gating, tier 4 multiplier, two-pass judgemental flow, and findings CRUD -- 61 tests passing**

## Performance

- **Duration:** 11 min
- **Started:** 2026-03-17T10:35:10Z
- **Completed:** 2026-03-17T10:46:00Z
- **Tasks:** 2
- **Files modified:** 9

## Accomplishments
- Config-driven scoring engine handles all 4 scoring types with zero hardcoded indicator IDs
- Two-pass judgemental flow: pass 1 returns needs_judgment with scoring_guidance, pass 2 accepts overrides
- risk_framework.json migrated with interpretation_key, raw_data_key, scoring_guidance, evaluation+indicator_ids
- Store layer extended with ScoringOutcome, PipelineInput models and typed methods
- Findings tools implemented: SaveFindingTool, GetFindingsTool, SaveEntityProfileTool, SaveIdentifiedPersonTool
- 61 new tests (33 findings/store + 28 scoring engine) all passing

## Task Commits

Each task was committed atomically:

1. **Task 1: Config migration, model updates, store layer, findings tools** - `9394e7e` (feat)
   - TDD RED+GREEN combined: tests written alongside implementation
2. **Task 2: GetScoringRulesTool and CalculateThemeScoreTool** - `8bc1c17` (test RED) + `55c6a03` (feat GREEN)
   - TDD RED: 28 failing tests committed first
   - TDD GREEN: Full scoring engine implementation

## Files Created/Modified
- `srmf/conf/risk_framework.json` - Added interpretation_key, raw_data_key, scoring_guidance on indicators; evaluation+indicator_ids on red_flag_triggers; scale on interpretation_rules
- `srmf/tools/models.py` - Added judgement_overrides, failed_sources, indicators_fired, needs_judgment, reasoning, scoring_guidance, traffic_light, research_gaps fields
- `srmf/store/base.py` - Added ScoringOutcome, PipelineInput models; DataStore.all() and typed store methods
- `srmf/store/file_store.py` - Implemented all(), save_scoring_outcome, scoring_outcome, save_report, report, save_pipeline_input, pipeline_input, entity_profile
- `srmf/store/__init__.py` - Exported ScoringOutcome, PipelineInput
- `srmf/tools/findings.py` - Implemented SaveFindingTool, GetFindingsTool, SaveEntityProfileTool, SaveIdentifiedPersonTool
- `srmf/tools/scoring.py` - Implemented GetScoringRulesTool and CalculateThemeScoreTool with full scoring engine
- `tests/test_findings_store.py` - 33 tests: config migration, model updates, store additions, findings CRUD
- `tests/test_scoring_engine.py` - 28 tests: all 4 scoring types, mitigating cap, clear gates, tier 4 multiplier, dedup, two-pass, statuses, traffic light, no-findings, config-driven

## Decisions Made
- **Normalization direction inference**: Descending thresholds (low=60 > high=0) means higher raw = better = invert. Ascending means direct. Applied to CPI, WGI, EPI, GSI via interpretation_rules.
- **Clear indicator points**: When clear indicator fires, it gets range_min (0) points, not midpoint. This is the lowest-risk award.
- **Tier 4 multiplier on overrides**: Applied to judgemental overrides too, since the finding source quality matters regardless of how points were determined.
- **Mitigating cap timing**: Applied after ALL indicators (including overrides) are scored, before the global score_cap/score_floor.

## Deviations from Plan

None -- plan executed exactly as written.

## Issues Encountered
None.

## User Setup Required
None -- no external service configuration required.

## Next Phase Readiness
- Scoring engine complete, ready for 06-02 (confidence grading + red flags + persistence)
- AssessConfidenceTool, CheckRedFlagsTool, SaveScoringOutcomeTool, GetScoresTool remain as NotImplementedError stubs
- All model updates for 06-02 already in place (failed_sources on AssessConfidenceInput, indicators_fired on CheckRedFlagsInput, etc.)

## Self-Check: PASSED

All 9 files verified present. All 3 commits verified in git log.

---
*Phase: 06-scoring-narrative*
*Completed: 2026-03-17*
