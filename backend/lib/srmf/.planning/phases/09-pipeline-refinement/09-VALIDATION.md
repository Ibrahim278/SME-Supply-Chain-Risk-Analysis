---
phase: 9
slug: pipeline-refinement
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-03-19
---

# Phase 9 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 7.x |
| **Config file** | tests/conftest.py |
| **Quick run command** | `.venv/bin/python -m pytest tests/ -x --tb=short -q` |
| **Full suite command** | `.venv/bin/python -m pytest tests/ --tb=short` |
| **Estimated runtime** | ~15 seconds |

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
| 09-01-01 | 01 | 1 | SC-1 | unit | `.venv/bin/python -m pytest tests/test_screening.py -x` | TBD | ⬜ pending |
| 09-01-02 | 01 | 1 | SC-1 | unit | `.venv/bin/python -m pytest tests/test_entity_config.py -x` | TBD | ⬜ pending |
| 09-02-01 | 02 | 2 | SC-2,3 | unit | `.venv/bin/python -m pytest tests/test_runner.py -x` | TBD | ⬜ pending |
| 09-02-02 | 02 | 2 | SC-2 | unit | `.venv/bin/python -m pytest tests/test_precompute.py -x` | TBD | ⬜ pending |
| 09-03-01 | 03 | 3 | SC-4,5 | unit+integ | `.venv/bin/python -m pytest tests/test_agents/ -x` | TBD | ⬜ pending |
| 09-04-01 | 04 | 4 | SC-6,7 | unit | `.venv/bin/python -m pytest tests/test_sanctions_alert.py tests/test_prompts.py -x` | TBD | ⬜ pending |
| 09-05-01 | 05 | 5 | SC-8 | unit+integ | `.venv/bin/python -m pytest tests/test_observability.py tests/test_graph.py -x` | TBD | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

*Existing infrastructure covers all phase requirements. pytest and conftest.py already installed and configured.*

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Parallel spinners in Rich progress | SC-8 | Visual UI output | Run `srmf assess` and verify adverse_media + disclosure show simultaneous spinners |
| Pre-compute hit summary in CLI | SC-8 | Visual UI output | Run `srmf assess` and verify "Pre-compute: N indicators loaded" appears |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 15s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
