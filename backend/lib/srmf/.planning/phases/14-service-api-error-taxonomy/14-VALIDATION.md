---
phase: 14
slug: service-api-error-taxonomy
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-03-25
---

# Phase 14 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 7.x |
| **Config file** | `pyproject.toml` |
| **Quick run command** | `.venv/bin/python -m pytest tests/ -q --tb=short` |
| **Full suite command** | `.venv/bin/python -m pytest tests/ -q` |
| **Estimated runtime** | ~12 seconds |

---

## Sampling Rate

- **After every task commit:** Run `.venv/bin/python -m pytest tests/ -q --tb=short`
- **After every plan wave:** Run `.venv/bin/python -m pytest tests/ -q`
- **Before `/gsd:verify-work`:** Full suite must be green
- **Max feedback latency:** 15 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 14-01-01 | 01 | 1 | OBSV-02 | unit | `.venv/bin/python -m pytest tests/test_errors.py -q` | ❌ W0 | ⬜ pending |
| 14-02-01 | 02 | 1 | SRVC-01 | unit | `.venv/bin/python -m pytest tests/test_service.py -q` | ❌ W0 | ⬜ pending |
| 14-02-02 | 02 | 1 | SRVC-02 | unit | `.venv/bin/python -m pytest tests/test_service.py -q` | ❌ W0 | ⬜ pending |
| 14-03-01 | 03 | 2 | SRVC-03 | integration | `.venv/bin/python -m pytest tests/test_cli.py -q` | ✅ | ⬜ pending |
| 14-03-02 | 03 | 2 | SRVC-01 | integration | `.venv/bin/python -m pytest tests/test_service.py -q` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/test_errors.py` — stubs for error taxonomy (OBSV-02)
- [ ] `tests/test_service.py` — stubs for SrmfService API (SRVC-01, SRVC-02)

*Existing infrastructure covers remaining phase requirements.*

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| CLI produces identical output to pre-refactor | SRVC-03 | Requires live services for full pipeline | Run `srmf assess -n "Test" -c US -s Manufacturing` before and after, diff reports |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 15s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
