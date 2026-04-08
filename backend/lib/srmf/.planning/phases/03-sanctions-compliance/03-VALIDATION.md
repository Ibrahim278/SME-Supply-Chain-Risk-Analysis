---
phase: 3
slug: sanctions-compliance
status: draft
nyquist_compliant: true
wave_0_complete: false
created: 2026-03-15
---

# Phase 3 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 8.0+ with pytest-asyncio (asyncio_mode=auto) |
| **Config file** | pytest.ini (existing) |
| **Quick run command** | `.venv/bin/python -m pytest tests/test_screening.py tests/test_sanctions_files.py -x --tb=short` |
| **Full suite command** | `.venv/bin/python -m pytest tests/ -x --tb=short` |
| **Estimated runtime** | ~15 seconds |

---

## Sampling Rate

- **After every task commit:** Run `.venv/bin/python -m pytest tests/test_screening.py tests/test_sanctions_files.py -x --tb=short`
- **After every plan wave:** Run `.venv/bin/python -m pytest tests/ -x --tb=short`
- **Before `/gsd:verify-work`:** Full suite must be green
- **Max feedback latency:** 15 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 03-01-01 | 01 | 1 | SNCT-01 | unit | `.venv/bin/python -m pytest tests/test_screening.py::test_yente_sanctions_routing -x` | ❌ W0 | ⬜ pending |
| 03-01-02 | 01 | 1 | SNCT-01 | unit | `.venv/bin/python -m pytest tests/test_screening.py::test_dataset_routing_exhaustive -x` | ❌ W0 | ⬜ pending |
| 03-01-03 | 01 | 1 | SNCT-04 | unit | `.venv/bin/python -m pytest tests/test_screening.py::test_fuzzy_cap -x` | ❌ W0 | ⬜ pending |
| 03-01-04 | 01 | 1 | SNCT-04 | unit | `.venv/bin/python -m pytest tests/test_screening.py::test_pep_threshold_divergence -x` | ❌ W0 | ⬜ pending |
| 03-01-05 | 01 | 1 | SNCT-05 | unit | `.venv/bin/python -m pytest tests/test_screening.py::test_person_pep_screening -x` | ❌ W0 | ⬜ pending |
| 03-01-06 | 01 | 1 | SNCT-05 | unit | `.venv/bin/python -m pytest tests/test_screening.py::test_partial_person_failure -x` | ❌ W0 | ⬜ pending |
| 03-02-01 | 02 | 1 | SNCT-02 | unit | `.venv/bin/python -m pytest tests/test_sanctions_files.py::test_ofac_parsing -x` | ❌ W0 | ⬜ pending |
| 03-02-02 | 02 | 1 | SNCT-03 | unit | `.venv/bin/python -m pytest tests/test_sanctions_files.py::test_un_parsing -x` | ❌ W0 | ⬜ pending |
| 03-02-03 | 02 | 1 | SNCT-03 | unit | `.venv/bin/python -m pytest tests/test_sanctions_files.py::test_eu_parsing -x` | ❌ W0 | ⬜ pending |
| 03-02-04 | 02 | 1 | SNCT-03 | unit | `.venv/bin/python -m pytest tests/test_sanctions_files.py::test_uk_parsing -x` | ❌ W0 | ⬜ pending |
| 03-ALL-01 | 01 | 1 | ALL | unit | `.venv/bin/python -m pytest tests/test_screening.py::test_xml_fallback_trigger -x` | ❌ W0 | ⬜ pending |
| 03-ALL-02 | 01 | 1 | ALL | unit | `.venv/bin/python -m pytest tests/test_screening.py::test_both_fail -x` | ❌ W0 | ⬜ pending |
| 03-ALL-03 | 01 | 1 | ALL | unit | `.venv/bin/python -m pytest tests/test_screening.py::test_screening_config -x` | ❌ W0 | ⬜ pending |
| 03-INT-01 | 01 | 2 | ALL | integration | `.venv/bin/python -m pytest tests/test_screening.py -m integration -x` | ✅ | ✅ green |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/test_screening.py` — covers SNCT-01, SNCT-04, SNCT-05, fallback, config
- [ ] `tests/test_sanctions_files.py` — covers SNCT-02, SNCT-03
- [ ] Existing test infrastructure (conftest.py, pytest.ini, fixtures/) is already in place

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Live Yente endpoint response | SNCT-01 | Requires running Yente server | Run integration tests with live Yente at http://192.168.144.47:8002 |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 15s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
