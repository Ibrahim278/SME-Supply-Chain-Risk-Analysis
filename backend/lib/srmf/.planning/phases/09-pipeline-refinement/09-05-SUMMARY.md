---
phase: 09-pipeline-refinement
plan: 05
subsystem: observability, cli, pipeline
tags: [rich, cli, budget, scoring, langraph]

requires:
  - phase: 09-pipeline-refinement/01-04
    provides: config extraction, AgentRunner, sub-agents, prompts
provides:
  - Updated CLI progress display for new pipeline shape
  - ExternalCallBudget system for per-agent external call caps
  - score_all_themes and apply_judgment_overrides batch scoring tools
  - Negative-status scoring fix for absence indicators
  - clear_run_state() to prevent stale store data
  - CLI __main__ guard for python -m srmf.cli invocation
affects: [pipeline-e2e, scoring, research-agents]

tech-stack:
  added: []
  patterns: [external-call-budget, batch-scoring]

key-files:
  created:
    - srmf/tools/budget.py
    - docs/PIPELINE_E2E_ISSUES.md
    - docs/PIPELINE_ARCHITECTURE_REDESIGN.md
  modified:
    - srmf/cli.py
    - srmf/tools/scoring.py
    - srmf/tools/models.py
    - srmf/tools/registry.py
    - srmf/agents/runner.py
    - srmf/agents/identity_agent.py
    - srmf/agents/adverse_media_agent.py
    - srmf/agents/disclosure_agent.py
    - srmf/agents/gap_filler_agent.py
    - srmf/config.py
    - srmf/conf/prompts.json
    - srmf/store/base.py
    - srmf/store/file_store.py

key-decisions:
  - "ExternalCallBudget over recursion_limit: LangGraph recursion_limit counts all node transitions equally. External call budget caps expensive calls while leaving internal tools unlimited."
  - "score_all_themes batch tool: reduces scoring from 14+ tool calls to 1, making scoring fit within step limits"
  - "Negative-status scoring: only absence-based indicators (T1_NO_*, T7_NO_*) fire on negative findings, not positive-risk indicators"
  - "RedFlag extra=ignore: LLM-added fields no longer crash deserialization"

patterns-established:
  - "ExternalCallBudget: wrap external tools with budget.apply_budget() to enforce per-agent caps"
  - "Batch scoring: score_all_themes + apply_judgment_overrides for 2-step scoring flow"

requirements-completed: [REFN-07, REFN-08]

duration: 180min
completed: 2026-03-21
---

# Phase 09 Plan 05: Observability + CLI + Pipeline E2E Fixes

**Updated CLI progress display, ExternalCallBudget system, batch scoring tools, and negative-status scoring fix — pipeline now produces complete reports E2E**

## Performance

- **Duration:** ~3 hours (including E2E debugging and Codex design discussion)
- **Tasks:** 2/2
- **Files modified:** 17

## Accomplishments
- CLI progress display updated for new pipeline nodes (pre_compute, identity, adverse_media, disclosure, scoring, narrative)
- ExternalCallBudget system prevents research agents from exhausting step budgets on web research
- score_all_themes batch tool reduces scoring from 14+ tool calls to 1
- Pipeline verified E2E: 37 findings saved, score 6.1/100, confidence A, full report generated

## Task Commits

1. **Task 1: Update CLI progress display and execution trace** - `92d99a8`
2. **Fix: CLI __main__ guard** - `bd89dc2`
3. **Fix: RedFlag, FindingRecord, stale store** - `5b1657b`
4. **Fix: External call budget, batch scoring, negative-status** - `4fe3777`

## Deviations from Plan

### Auto-fixed Issues

**1. CLI exited silently with no output**
- **Issue:** `srmf/cli.py` had no `if __name__ == "__main__"` guard
- **Fix:** Added guard at end of cli.py
- **Committed in:** bd89dc2

**2. RedFlag deserialization crash when red flags fire**
- **Issue:** `extra="forbid"` on RedFlag rejected LLM-added fields
- **Fix:** Changed to `extra="ignore"`
- **Committed in:** 5b1657b

**3. Research agents never saved findings (pre-existing, exposed by clear_run_state)**
- **Issue:** LangGraph recursion_limit counted internal tools same as external
- **Fix:** ExternalCallBudget system caps external calls per agent
- **Committed in:** 4fe3777

**4. Scoring agent couldn't complete in 20 steps (pre-existing)**
- **Issue:** 14+ tool calls needed, only 10 possible in 20 steps
- **Fix:** score_all_themes + apply_judgment_overrides batch tools
- **Committed in:** 4fe3777

**5. T1_NO_LEI never fired (pre-existing)**
- **Issue:** calculate_theme_score filtered out negative-status findings
- **Fix:** Absence indicators (T1_NO_*, T7_NO_*) now accept negative findings
- **Committed in:** 4fe3777

---

**Total deviations:** 5 auto-fixed (1 CLI bug, 1 schema bug, 3 pre-existing pipeline issues)
**Impact on plan:** All fixes necessary for E2E pipeline functionality. Design doc saved for future Phase 10 architectural refactor.

## Issues Encountered
- Pipeline appeared to work in previous runs because stale store data masked failures
- Codex design discussion produced architecture redesign doc for future Phase 10

## Next Phase Readiness
- Pipeline produces complete reports E2E
- Architecture redesign documented in docs/PIPELINE_ARCHITECTURE_REDESIGN.md for future work

---
*Phase: 09-pipeline-refinement*
*Completed: 2026-03-21*
