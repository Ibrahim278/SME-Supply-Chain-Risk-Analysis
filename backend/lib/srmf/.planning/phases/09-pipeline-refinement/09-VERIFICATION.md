---
phase: 09-pipeline-refinement
verified: 2026-03-21T04:20:37Z
status: passed
score: 8/8 must-haves verified
re_verification: false
human_verification:
  - test: "Run E2E assessment with live API keys"
    expected: "Pre-compute row appears first, identity next, adverse_media + disclosure run simultaneously with parallel active rows, scoring after both complete, gap_filler only if grade C, narrative last, report file written"
    why_human: "Requires live OPENROUTER_API_KEY and Yente server; visual display behavior cannot be verified programmatically"
  - test: "Verify parallel spinners are visually simultaneous"
    expected: "Both adverse_media and disclosure rows show yellow >> markers at the same time during E2E run"
    why_human: "Rich Live terminal rendering needs visual confirmation"
---

# Phase 9: Pipeline Refinement Verification Report

**Phase Goal:** Refine the assessment pipeline -- externalize config, extract AgentRunner, build pre-compute node, split research agent into sub-agents, add prompt templates, update observability
**Verified:** 2026-03-21T04:20:37Z
**Status:** passed
**Re-verification:** No -- initial verification

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | All hardcoded indicator IDs removed from screening.py -- config-driven via FrameworkIndicators loader with fail-fast validation | VERIFIED | Regex scan of screening.py finds 0 T1_/T2_/T3_ string literals in executable code. FrameworkIndicators in entity_config.py with 9 validation checks and fail-fast ValueError. screening_roles in risk_framework.json with pep_indicators, interpol_indicators, sanctions config. xml_list_routing in entity_resolution.json. |
| 2 | Pre-compute node runs all deterministic lookups (country indices + resolve_entity) before any LLM agent invocation | VERIFIED | srmf/agents/pre_compute.py run_pre_compute() uses asyncio.gather for concurrent country_task + entity_task. graph.py wires START -> pre_compute -> conditional(identity\|scoring). Pre-compute persists findings to store via build_finding_record. |
| 3 | AgentRunner pattern extracts shared retry/fallback/error logic from agent wrappers into a reusable runner class | VERIFIED | srmf/agents/runner.py contains AgentRunner.run() handling GraphRecursionError, transient errors (httpx.TimeoutException/ConnectError), and ValueError with fallback. All 7 agent wrappers (research, identity, adverse_media, disclosure, gap_filler, scoring, narrative) call AgentRunner.run(). |
| 4 | Research agent split into identity, adverse_media, disclosure, and gap_filler sub-agents with <10 tools each | VERIFIED | 4 new agent files exist: identity_agent.py (153 lines), adverse_media_agent.py (136 lines), disclosure_agent.py (136 lines), gap_filler_agent.py (179 lines). Tool counts: identity=9, adverse_media=7, disclosure=6, gap_filler=6 -- all <10. |
| 5 | Parent StateGraph implements new pipeline shape with parallel fan-in (adverse_media + disclosure) and conditional gap-filler routing | VERIFIED | graph.py wires: identity -> adverse_media, identity -> disclosure (fan-out); adverse_media -> scoring, disclosure -> scoring (fan-in); scoring -> conditional(gap_filler\|narrative); gap_filler -> scoring (feedback loop). route_after_scoring checks confidence_grade, loop_count, and _FILLABLE_THEMES. |
| 6 | Sanctions alert report renders on short-circuit path (exact sanctions match -> skip research agents -> scoring -> narrative) | VERIFIED | RenderSanctionsAlertTool in report.py renders SANCTIONS ALERT with entity match details, OpenSanctions link, country risk snapshot, EDD recommendation. narrative_agent.py checks short_circuit flag: True -> direct template render (no LLM), False -> full agent. route_after_precompute returns "scoring" on short_circuit=True, skipping identity/adverse_media/disclosure. |
| 7 | Per-agent prompt templates in prompts.json with pre-compute awareness, scope constraints, and stop conditions | VERIFIED | prompts.json contains 7 templates (research, scoring, narrative + identity, adverse_media, disclosure, gap_filler). All 4 new templates verified to contain "already done" (pre-compute awareness), "YOUR SCOPE" (scope constraints), and "STOP CONDITION" (stop conditions). Gap-filler has {research_gaps} variable. Identity has {disambiguation_mode} and {disambiguation_score_margin}. All 4 sub-agent wrappers use load_prompt(). |
| 8 | Rich progress display shows all pipeline nodes including parallel spinners for adverse_media + disclosure | VERIFIED | PIPELINE_NODES = ["pre_compute", "identity", "adverse_media", "disclosure", "scoring", "narrative"] in cli.py. _NODE_DISPLAY_NAMES maps all nodes to human-readable labels. gap_filler added dynamically. Pre-compute event handler displays country indicator count, sanctions hits, PEP matches, short-circuit flag. Execution trace in UsageTracker with record_node(). Per-agent token usage in _per_agent dict. Execution trace persisted to store and rendered in report investigation notes. |

**Score:** 8/8 truths verified

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `srmf/conf/risk_framework.json` | screening_roles section | VERIFIED | Contains pep_indicators, interpol_indicators, sanctions config with 6 family_indicators |
| `srmf/conf/entity_resolution.json` | xml_list_routing | VERIFIED | 4 entries (ofac, un, eu, uk) all routing to T2_SANCTIONS |
| `srmf/tools/entity_config.py` | FrameworkIndicators, load_framework_indicators() | VERIFIED | 259 lines, exports FrameworkIndicators, load_framework_indicators, reset_framework_indicators, ScreeningRolesConfig, SanctionsRolesConfig, SanctionsRefinementConfig |
| `srmf/tools/screening.py` | Zero hardcoded indicator IDs | VERIFIED | Regex scan confirms 0 hardcoded T1_/T2_/T3_ strings in executable code |
| `srmf/agents/runner.py` | AgentRunner with Invocation, AgentContext, AgentRunSpec | VERIFIED | 118 lines, all 4 dataclasses + AgentRunner class with retry/fallback/recursion logic |
| `srmf/agents/pre_compute.py` | run_pre_compute() with asyncio.gather | VERIFIED | 390 lines, concurrent country + entity resolution, short-circuit detection, Yente-down degradation |
| `srmf/agents/state.py` | PipelineState with short_circuit, route_after_precompute | VERIFIED | short_circuit bool field, adverse_media_done/timing, disclosure_done/timing, route_after_precompute(), updated route_after_scoring() with _FILLABLE_THEMES |
| `srmf/agents/identity_agent.py` | Identity sub-agent using AgentRunner | VERIFIED | 153 lines, uses load_prompt("identity"), AgentRunner.run(), ExternalCallBudget |
| `srmf/agents/adverse_media_agent.py` | Adverse media sub-agent | VERIFIED | 136 lines, returns ONLY adverse_media_done + adverse_media_timing |
| `srmf/agents/disclosure_agent.py` | Disclosure sub-agent | VERIFIED | 136 lines, returns ONLY disclosure_done + disclosure_timing |
| `srmf/agents/gap_filler_agent.py` | Gap-filler sub-agent | VERIFIED | 179 lines, _translate_gaps for natural language, load_prompt("gap_filler") |
| `srmf/agents/graph.py` | Rewired graph with fan-out/fan-in | VERIFIED | 135 lines, 7 nodes, fan-out identity -> [adverse_media, disclosure], fan-in -> scoring, conditional gap_filler |
| `srmf/tools/registry.py` | Per-agent Toolsets | VERIFIED | Toolsets has identity, adverse_media, disclosure, gap_filler, scoring, narrative, research (alias) |
| `srmf/conf/prompts.json` | 4 new prompt templates | VERIFIED | identity, adverse_media, disclosure, gap_filler templates with scope/stop/precompute |
| `srmf/tools/report.py` | RenderSanctionsAlertTool | VERIFIED | Class exists with OpenSanctions link, country snapshot, EDD recommendation |
| `srmf/cli.py` | Updated progress display | VERIFIED | PIPELINE_NODES updated, _NODE_DISPLAY_NAMES, model_map for new agents, execution trace persistence |
| `srmf/observability.py` | Execution trace | VERIFIED | UsageTracker.execution_trace list, record_node() method, summary() includes trace |
| `tests/test_entity_config.py` | 14+ validation tests | VERIFIED | 375 lines |
| `tests/test_runner.py` | AgentRunner tests | VERIFIED | 297 lines |
| `tests/test_pre_compute.py` | Pre-compute tests | VERIFIED | 369 lines |
| `tests/test_identity_agent.py` | Identity agent tests | VERIFIED | 130 lines |
| `tests/test_adverse_media_agent.py` | Adverse media tests | VERIFIED | 103 lines |
| `tests/test_disclosure_agent.py` | Disclosure tests | VERIFIED | 102 lines |
| `tests/test_gap_filler_agent.py` | Gap-filler tests | VERIFIED | 185 lines |
| `tests/test_e2e_graph.py` | E2E graph tests | VERIFIED | 495 lines |
| `tests/test_prompts.py` | Prompt template tests | VERIFIED | 259 lines |
| `tests/test_report.py` | Sanctions alert tests | VERIFIED | 859 lines |
| `tests/test_observability.py` | Execution trace tests | VERIFIED | 68 lines |

### Key Link Verification

| From | To | Via | Status | Details |
|------|----|-----|--------|---------|
| srmf/tools/entity_config.py | srmf/conf/risk_framework.json | load_framework_indicators reads screening_roles | WIRED | Lines 132-253: opens risk_framework.json, parses screening_roles via ScreeningRolesConfig |
| srmf/tools/screening.py | srmf/tools/entity_config.py | imports load_framework_indicators | WIRED | Confirmed by Plan 01 summary; screening reads all indicators from FrameworkIndicators |
| srmf/agents/research_agent.py | srmf/agents/runner.py | AgentRunner.run() | WIRED | research_agent.py line 192: await AgentRunner.run(spec, ctx) |
| srmf/agents/scoring_agent.py | srmf/agents/runner.py | AgentRunner.run() | WIRED | scoring_agent.py line 100 |
| srmf/agents/narrative_agent.py | srmf/agents/runner.py | AgentRunner.run() | WIRED | narrative_agent.py line 140 |
| srmf/agents/graph.py | srmf/agents/pre_compute.py | pre_compute node | WIRED | graph.py line 21: imports run_pre_compute; line 65-69: add_node("pre_compute") |
| srmf/agents/pre_compute.py | srmf/tools/entity_resolver.py | resolve_entity() call | WIRED | pre_compute.py line 172: await resolve_entity(...) |
| srmf/agents/graph.py | srmf/agents/identity_agent.py | identity node | WIRED | graph.py line 23: imports run_identity; line 70: add_node("identity") |
| srmf/agents/graph.py | srmf/agents/adverse_media_agent.py | adverse_media node | WIRED | graph.py line 24: imports run_adverse_media; lines 77-80: add_node + fan-out edge |
| srmf/agents/graph.py | srmf/agents/disclosure_agent.py | disclosure node | WIRED | graph.py line 25: imports run_disclosure; lines 83-86: add_node + fan-out edge |
| srmf/agents/graph.py | srmf/agents/gap_filler_agent.py | conditional gap_filler | WIRED | graph.py line 26: imports run_gap_filler; lines 95-100: add_node + conditional edge |
| srmf/agents/identity_agent.py | srmf/conf/prompts.json | load_prompt("identity") | WIRED | identity_agent.py line 75: load_prompt("identity", variables) |
| srmf/agents/narrative_agent.py | srmf/tools/report.py | short_circuit routing | WIRED | narrative_agent.py line 52: if state.get("short_circuit") -> _render_sanctions_alert |
| srmf/cli.py | srmf/agents/graph.py | PIPELINE_NODES matches graph shape | WIRED | cli.py line 41: nodes match graph.py nodes exactly (minus gap_filler which is dynamic) |
| srmf/observability.py | srmf/agents/pre_compute.py | Pre-compute emits events | WIRED | pre_compute.py line 371-377: _emit("pre_compute_done", ...); cli.py line 517: handles pre_compute_done |
| srmf/cli.py | srmf/observability.py | Execution trace persisted to store | WIRED | cli.py lines 578-583: await store.persist("execution_trace", ...); report.py lines 42, 132, 301: reads and renders trace |

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|-------------|------------|-------------|--------|----------|
| REFN-01 | 09-01-PLAN | Config-driven indicator mapping | VERIFIED | screening_roles in risk_framework.json, FrameworkIndicators loader, zero hardcoded IDs |
| REFN-02 | 09-02-PLAN | Pre-compute deterministic lookups before LLM agents | VERIFIED | run_pre_compute with asyncio.gather, graph wired START -> pre_compute |
| REFN-03 | 09-02-PLAN | AgentRunner extracts shared retry/fallback logic | VERIFIED | AgentRunner class, all 7 wrappers use it |
| REFN-04 | 09-03-PLAN | Research agent split into 4 sub-agents with <10 tools each | VERIFIED | identity (9), adverse_media (7), disclosure (6), gap_filler (6) |
| REFN-05 | 09-03-PLAN | Parallel fan-in graph with conditional gap-filler | VERIFIED | Fan-out identity -> [adverse_media, disclosure], fan-in -> scoring, conditional gap_filler |
| REFN-06 | 09-04-PLAN | Sanctions alert report on short-circuit path | VERIFIED | RenderSanctionsAlertTool, narrative short_circuit routing, OpenSanctions link |
| REFN-07 | 09-04-PLAN, 09-05-PLAN | Per-agent prompt templates with scope/stop constraints | VERIFIED | 4 new templates in prompts.json, all with pre-compute awareness, scope, stop conditions |
| REFN-08 | 09-05-PLAN | Rich progress display with new nodes and parallel spinners | VERIFIED | PIPELINE_NODES updated, _NODE_DISPLAY_NAMES, execution trace, per-agent token usage |

**Note:** REFN-01 through REFN-08 are referenced in ROADMAP.md but are not defined in REQUIREMENTS.md (which was last updated 2026-03-14, before Phase 9 was added). This is a documentation gap, not a functional gap -- the requirements are fully specified in the roadmap success criteria.

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| (none) | -- | -- | -- | No TODO/FIXME/PLACEHOLDER/stub patterns found in any key file |

### Human Verification Required

### 1. Full E2E Assessment Run

**Test:** Run `.venv/bin/python -m srmf.cli assess -n "Foxconn" -c TW -s Electronics -v` with live API keys
**Expected:** Pre-compute row appears first with country indicator count, identity runs next, adverse_media + disclosure run simultaneously with yellow >> markers, scoring after both complete, gap_filler only if grade C, narrative last, report file written
**Why human:** Requires live OPENROUTER_API_KEY and Yente server; visual display behavior needs terminal observation

### 2. Parallel Spinners Visual Confirmation

**Test:** During E2E run, observe the Rich progress table
**Expected:** Both "Adverse Media" and "Disclosure" rows show `>>` active markers simultaneously for at least several seconds
**Why human:** Rich Live terminal rendering timing is visual-only

### Gaps Summary

No gaps found. All 8 success criteria from the ROADMAP are verified against the actual codebase. All 27 key artifacts exist, are substantive (not stubs), and are wired together correctly. All 575 tests pass. No anti-patterns found.

The only items requiring human verification are live E2E runs with external APIs and visual confirmation of the parallel progress display, which cannot be tested programmatically.

---

_Verified: 2026-03-21T04:20:37Z_
_Verifier: Claude (gsd-verifier)_
