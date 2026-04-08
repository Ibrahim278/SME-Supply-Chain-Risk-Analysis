---
phase: 2
slug: entity-resolution
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-03-15
---

# Phase 2 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 8.x + pytest-asyncio 0.23+ |
| **Config file** | `pytest.ini` (asyncio_mode = auto) |
| **Quick run command** | `.venv/bin/python -m pytest tests/ -x --tb=short -q` |
| **Full suite command** | `.venv/bin/python -m pytest tests/ --tb=short` |
| **Estimated runtime** | ~10 seconds |

---

## Sampling Rate

- **After every task commit:** Run `.venv/bin/python -m pytest tests/ -x --tb=short -q`
- **After every plan wave:** Run `.venv/bin/python -m pytest tests/ --tb=short`
- **Before `/gsd:verify-work`:** Full suite must be green
- **Max feedback latency:** 15 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 02-01-01 | 01 | 1 | ENTY-01 | unit | `.venv/bin/python -m pytest tests/test_gleif.py -x` | No -- Wave 0 | pending |
| 02-01-02 | 01 | 1 | ENTY-01 | unit | `.venv/bin/python -m pytest tests/test_gleif.py::test_parent_lei_resolution -x` | No -- Wave 0 | pending |
| 02-01-03 | 01 | 1 | ENTY-01 | unit | `.venv/bin/python -m pytest tests/test_gleif.py::test_gleif_not_found -x` | No -- Wave 0 | pending |
| 02-01-04 | 01 | 1 | ENTY-02 | unit | `.venv/bin/python -m pytest tests/test_yente.py -x` | No -- Wave 0 | pending |
| 02-01-05 | 01 | 1 | ENTY-02 | unit | `.venv/bin/python -m pytest tests/test_yente.py::test_below_threshold_discarded -x` | No -- Wave 0 | pending |
| 02-02-01 | 02 | 2 | ENTY-03 | unit | `.venv/bin/python -m pytest tests/test_opencorporates.py -x` | No -- Wave 0 | pending |
| 02-02-02 | 02 | 2 | ENTY-04 | unit | `.venv/bin/python -m pytest tests/test_entity_resolver.py -x` | No -- Wave 0 | pending |
| 02-02-03 | 02 | 2 | ENTY-04 | unit | `.venv/bin/python -m pytest tests/test_entity_resolver.py::test_source_failure_resilience -x` | No -- Wave 0 | pending |
| 02-02-04 | 02 | 2 | ENTY-04 | unit | `.venv/bin/python -m pytest tests/test_entity_resolver.py::test_resolution_depth -x` | No -- Wave 0 | pending |

*Status: pending / green / red / flaky*

---

## Wave 0 Requirements

- [ ] `tests/test_gleif.py` -- stubs for ENTY-01 (GLEIF lookup, disambiguation, parent LEI)
- [ ] `tests/test_yente.py` -- stubs for ENTY-02 (Yente match, threshold filtering)
- [ ] `tests/test_opencorporates.py` -- stubs for ENTY-03 (OC search scraping)
- [ ] `tests/test_entity_resolver.py` -- stubs for ENTY-04 (composite resolution, fallback, depth)
- [ ] `tests/fixtures/gleif_parent_response.json` -- parent relationship fixture
- [ ] `srmf/conf/entity_resolution.json` -- config file (must exist before tools reference it)

*If none: "Existing infrastructure covers all phase requirements."*

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| BrightData scraping returns valid HTML | ENTY-03 | External service, login-gated | Manual curl/BrightData test against live OC page |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 15s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
