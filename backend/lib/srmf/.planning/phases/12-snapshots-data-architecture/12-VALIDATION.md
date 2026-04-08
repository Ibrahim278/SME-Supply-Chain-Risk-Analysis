---
phase: 12
slug: snapshots-data-architecture
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-03-25
---

# Phase 12 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 8.x + pytest-asyncio |
| **Config file** | `tests/conftest.py` (shared fixtures, --show-output) |
| **Quick run command** | `.venv/bin/python -m pytest tests/test_snapshots.py -q` |
| **Full suite command** | `.venv/bin/python -m pytest tests/ -q` |
| **Estimated runtime** | ~15 seconds (full suite) |

---

## Sampling Rate

- **After every task commit:** Run `.venv/bin/python -m pytest tests/test_snapshots.py -q`
- **After every plan wave:** Run `.venv/bin/python -m pytest tests/ -q`
- **Before `/gsd:verify-work`:** Full suite must be green
- **Max feedback latency:** 15 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 12-01-01 | 01 | 1 | DATA-01 | unit | `.venv/bin/python -m pytest tests/test_snapshots.py::test_config_snapshot_creation -x` | ❌ W0 | ⬜ pending |
| 12-01-02 | 01 | 1 | DATA-01 | unit | `.venv/bin/python -m pytest tests/test_snapshots.py::test_framework_validation_rejects -x` | ❌ W0 | ⬜ pending |
| 12-01-03 | 01 | 1 | DATA-01 | unit | `.venv/bin/python -m pytest tests/test_snapshots.py::test_prompt_snapshot_creation -x` | ❌ W0 | ⬜ pending |
| 12-01-04 | 01 | 1 | DATA-01 | unit | `.venv/bin/python -m pytest tests/test_snapshots.py::test_snapshot_id_deterministic -x` | ❌ W0 | ⬜ pending |
| 12-02-01 | 02 | 1 | DATA-02 | unit | `.venv/bin/python -m pytest tests/test_snapshots.py::test_reference_snapshot_resolution -x` | ❌ W0 | ⬜ pending |
| 12-02-02 | 02 | 1 | DATA-02 | unit | `.venv/bin/python -m pytest tests/test_snapshots.py::test_symlink_swap_isolation -x` | ❌ W0 | ⬜ pending |
| 12-03-01 | 03 | 1 | DATA-03 | unit | `.venv/bin/python -m pytest tests/test_snapshots.py::test_store_run_id_isolation -x` | ❌ W0 | ⬜ pending |
| 12-03-02 | 03 | 1 | DATA-03 | unit | `.venv/bin/python -m pytest tests/test_snapshots.py::test_concurrent_store_isolation -x` | ❌ W0 | ⬜ pending |
| 12-04-01 | 04 | 1 | DATA-04 | unit | `.venv/bin/python -m pytest tests/test_snapshots.py::test_run_context_frozen -x` | ❌ W0 | ⬜ pending |
| 12-04-02 | 04 | 1 | DATA-04 | unit | `.venv/bin/python -m pytest tests/test_snapshots.py::test_tooldeps_run_context -x` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/test_snapshots.py` — stubs for DATA-01 through DATA-04 (snapshot creation, validation, store isolation, RunContext)
- [ ] No new framework install needed — pytest + pytest-asyncio already available

*Existing infrastructure covers test framework requirements.*

---

## Manual-Only Verifications

*All phase behaviors have automated verification.*

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 15s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
