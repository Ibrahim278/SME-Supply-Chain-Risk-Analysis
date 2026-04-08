---
phase: 15
slug: events-quality-verification
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-03-25
---

# Phase 15 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 8.x + pytest-asyncio 0.23+ |
| **Config file** | pyproject.toml [tool.pytest.ini_options] |
| **Quick run command** | `.venv/bin/python -m pytest tests/test_events.py tests/test_service.py tests/test_interfaces.py -x -q` |
| **Full suite command** | `.venv/bin/python -m pytest tests/ -q` |
| **Estimated runtime** | ~15 seconds |

---

## Sampling Rate

- **After every task commit:** Run `.venv/bin/python -m pytest tests/test_events.py tests/test_service.py tests/test_interfaces.py -x -q`
- **After every plan wave:** Run `.venv/bin/python -m pytest tests/ -q`
- **Before `/gsd:verify-work`:** Full suite must be green
- **Max feedback latency:** 15 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 15-01-01 | 01 | 1 | OBSV-01 | unit | `.venv/bin/python -m pytest tests/test_events.py -x` | ❌ W0 | ⬜ pending |
| 15-01-02 | 01 | 1 | OBSV-01 | unit | `.venv/bin/python -m pytest tests/test_interfaces.py -x` | ✅ (needs update) | ⬜ pending |
| 15-01-03 | 01 | 1 | OBSV-01 | unit | `.venv/bin/python -m pytest tests/test_observability.py -x` | ❌ W0 | ⬜ pending |
| 15-02-01 | 02 | 2 | OBSV-03 | unit | `.venv/bin/python -m pytest tests/test_service.py::TestSrmfService -x` | ✅ (needs update) | ⬜ pending |
| 15-03-01 | 03 | 3 | QUAL-01 | integration | `.venv/bin/python -m pytest tests/test_integration_platform.py -x` | ❌ W0 | ⬜ pending |
| 15-03-02 | 03 | 3 | QUAL-01 | integration | `.venv/bin/python -m pytest tests/test_integration_platform.py::test_concurrent_isolation -x` | ❌ W0 | ⬜ pending |
| 15-03-03 | 03 | 3 | QUAL-01 | integration | `.venv/bin/python -m pytest tests/test_integration_platform.py::test_event_sequence -x` | ❌ W0 | ⬜ pending |
| 15-03-04 | 03 | 3 | QUAL-02 | integration | `.venv/bin/python -m pytest tests/test_cli_parity.py -x` | ❌ W0 | ⬜ pending |
| 15-03-05 | 03 | 3 | SC5 | integration | `.venv/bin/python -m pytest tests/test_package_install.py -x` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/test_events.py` — event dataclass shapes, to_dict(), taxonomy completeness (OBSV-01)
- [ ] `tests/test_observability.py` — AgentCallback emits typed events via EventSink (OBSV-01)
- [ ] `tests/test_integration_platform.py` — mock platform integration, event sequence, concurrency (QUAL-01)
- [ ] `tests/test_cli_parity.py` — structural scoring parity (QUAL-02)
- [ ] `tests/test_package_install.py` — wheel install + import verification (SC5)
- [ ] CollectorEventSink utility in tests/conftest.py

*Existing infrastructure covers test_interfaces.py and test_service.py (need updates, not new files).*

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| CLI Rich progress rendering | OBSV-01 | Rich layout requires visual inspection | Run `srmf assess -n "Test" -c US -s "Manufacturing" -v`, verify node status/timing renders |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 15s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
