---
phase: 7
slug: agent-pipeline
status: complete
nyquist_compliant: true
wave_0_complete: true
created: 2026-03-18
audited: 2026-03-18
---

# Phase 7 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 7.x |
| **Config file** | `pytest.ini`, `tests/conftest.py` |
| **Quick run command** | `.venv/bin/python -m pytest tests/ -x --tb=short -q` |
| **Full suite command** | `.venv/bin/python -m pytest tests/ --tb=short` |
| **Suite total** | 493 tests |
| **Estimated runtime** | ~7 seconds |

---

## Sampling Rate

- **After every task commit:** Run `.venv/bin/python -m pytest tests/ -x --tb=short -q`
- **After every plan wave:** Run `.venv/bin/python -m pytest tests/ --tb=short`
- **Before `/gsd:verify-work`:** Full suite must be green
- **Max feedback latency:** 7 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 07-01-01 | 01 | 1 | PIPE-06 | spike | `.venv/bin/python tests/spike_langgraph.py` | ✅ | ✅ green |
| 07-02-01 | 02 | 1 | PIPE-01 | unit | `.venv/bin/python -m pytest tests/test_findings_store.py -x` | ✅ | ✅ green |
| 07-02-02 | 02 | 1 | PIPE-02 | unit | `.venv/bin/python -m pytest tests/test_entity_resolver.py -x` | ✅ | ✅ green |
| 07-02-03 | 02 | 2 | PIPE-02 | unit | `.venv/bin/python -m pytest tests/test_research_agent.py -x` | ✅ | ✅ green |
| 07-02-04 | 02 | 2 | PIPE-03 | unit | `.venv/bin/python -m pytest tests/test_scoring_agent.py -x` | ✅ | ✅ green |
| 07-02-05 | 02 | 2 | PIPE-04 | unit | `.venv/bin/python -m pytest tests/test_narrative_agent.py -x` | ✅ | ✅ green |
| 07-03-01 | 03 | 3 | PIPE-05 | integration | `.venv/bin/python -m pytest tests/test_graph.py tests/test_e2e_graph.py -x` | ✅ | ✅ green |
| 07-03-02 | 03 | 3 | PIPE-06 | integration | `.venv/bin/python -m pytest tests/test_e2e_graph.py -x` | ✅ | ✅ green |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Additional Test Coverage (Post-Execution Fixes)

| Test File | Tests | Covers |
|-----------|-------|--------|
| `tests/test_indicator_mapping.py` | 38 | Indicator auto-mapping for all source types |
| `tests/test_gleif.py` | 26 | Dual-query GLEIF resolution with similarity ranking |
| `tests/test_report.py` | 20 | Report rendering with corrected field names |

---

## Wave 0 Requirements

Existing infrastructure covers all phase requirements:

- [x] `tests/spike_langgraph.py` — comprehensive spike for create_agent API verification
- [x] `tests/test_findings_store.py` — async store method tests (covers original test_store_async.py scope)
- [x] `tests/test_research_agent.py` — research agent wrapper tests (8 tests, mocked LLM)
- [x] `tests/test_scoring_agent.py` — scoring agent wrapper tests (4 tests, mocked LLM)
- [x] `tests/test_narrative_agent.py` — narrative agent wrapper tests (3 tests, mocked LLM)
- [x] `tests/test_graph.py` — parent StateGraph compilation and structure (4 tests)
- [x] `tests/test_e2e_graph.py` — E2E feedback loop, no-loop, max iterations, overwrite semantics (6 tests)

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Agent produces useful research findings | PIPE-02 | Requires real LLM + external APIs | Run full pipeline with real supplier, inspect findings in data/assessments/ |
| Report quality and completeness | PIPE-04 | Subjective assessment of narrative output | Review generated report for completeness, accuracy, readability |

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify or Wave 0 dependencies
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references
- [x] No watch-mode flags
- [x] Feedback latency < 15s
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** approved 2026-03-18

---

## Validation Audit 2026-03-18

| Metric | Count |
|--------|-------|
| Gaps found | 0 |
| Resolved | 0 |
| Escalated | 0 |
| Total tests (suite) | 493 |
| Phase-specific tests | 46 |
| All green | yes |
