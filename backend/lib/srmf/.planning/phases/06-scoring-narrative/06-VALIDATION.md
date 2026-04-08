---
phase: 6
slug: scoring-narrative
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-03-17
---

# Phase 6 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 8.x + pytest-asyncio (auto mode) |
| **Config file** | `pytest.ini` (asyncio_mode = auto) |
| **Quick run command** | `.venv/bin/python -m pytest tests/test_scoring_engine.py tests/test_confidence_redflags.py tests/test_report.py tests/test_findings_store.py -x --tb=short` |
| **Full suite command** | `.venv/bin/python -m pytest tests/ -x --tb=short` |
| **Estimated runtime** | ~15 seconds |

---

## Sampling Rate

- **After every task commit:** Run `.venv/bin/python -m pytest tests/test_scoring_engine.py tests/test_confidence_redflags.py tests/test_report.py tests/test_findings_store.py -x --tb=short`
- **After every plan wave:** Run `.venv/bin/python -m pytest tests/ -x --tb=short`
- **Before `/gsd:verify-work`:** Full suite must be green
- **Max feedback latency:** 15 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 06-01-01 | 01 | 1 | SCOR-07 | unit | `.venv/bin/python -m pytest tests/test_scoring_engine.py -k "config_driven" -x` | ❌ W0 | ⬜ pending |
| 06-01-02 | 01 | 1 | SCOR-01 | unit | `.venv/bin/python -m pytest tests/test_scoring_engine.py -k "fixed or ordinal or range or continuous" -x` | ❌ W0 | ⬜ pending |
| 06-01-03 | 01 | 1 | SCOR-02 | unit | `.venv/bin/python -m pytest tests/test_scoring_engine.py -k "composite" -x` | ❌ W0 | ⬜ pending |
| 06-01-04 | 01 | 1 | SCOR-03 | unit | `.venv/bin/python -m pytest tests/test_scoring_engine.py -k "traffic_light" -x` | ❌ W0 | ⬜ pending |
| 06-01-05 | 01 | 1 | SCOR-06 | unit | `.venv/bin/python -m pytest tests/test_scoring_engine.py -k "mitigating" -x` | ❌ W0 | ⬜ pending |
| 06-02-01 | 02 | 2 | SCOR-04 | unit | `.venv/bin/python -m pytest tests/test_confidence_redflags.py -k "confidence" -x` | ❌ W0 | ⬜ pending |
| 06-02-02 | 02 | 2 | SCOR-05 | unit | `.venv/bin/python -m pytest tests/test_confidence_redflags.py -k "red_flag" -x` | ❌ W0 | ⬜ pending |
| 06-02-03 | 02 | 2 | — | unit | `.venv/bin/python -m pytest tests/test_findings_store.py -x` | ❌ W0 | ⬜ pending |
| 06-03-01 | 03 | 3 | REPT-01 | unit | `.venv/bin/python -m pytest tests/test_report.py -k "narrative" -x` | ❌ W0 | ⬜ pending |
| 06-03-02 | 03 | 3 | REPT-02 | unit | `.venv/bin/python -m pytest tests/test_report.py -k "edd" -x` | ❌ W0 | ⬜ pending |
| 06-03-03 | 03 | 3 | REPT-03 | unit | `.venv/bin/python -m pytest tests/test_report.py -k "source" -x` | ❌ W0 | ⬜ pending |
| 06-03-04 | 03 | 3 | REPT-04 | unit | `.venv/bin/python -m pytest tests/test_report.py -k "markdown" -x` | ❌ W0 | ⬜ pending |
| 06-03-05 | 03 | 3 | REPT-05 | unit | `.venv/bin/python -m pytest tests/test_report.py -k "json" -x` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/test_scoring_engine.py` — stubs for SCOR-01, SCOR-02, SCOR-03, SCOR-06, SCOR-07
- [ ] `tests/test_confidence_redflags.py` — stubs for SCOR-04, SCOR-05
- [ ] `tests/test_report.py` — stubs for REPT-01, REPT-02, REPT-03, REPT-04, REPT-05
- [ ] `tests/test_findings_store.py` — stubs for findings CRUD + store layer additions

*Existing infrastructure covers framework install (pytest already in requirements.txt).*

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| LLM narrative quality | REPT-01 | Prose quality is subjective | Review executive summary for coherence, accuracy, and risk framing |
| EDD checklist relevance | REPT-02 | Checklist items are LLM-generated | Review EDD items match red flags fired |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 15s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
