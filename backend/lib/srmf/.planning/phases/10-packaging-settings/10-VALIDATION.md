---
phase: 10
slug: packaging-settings
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-03-24
---

# Phase 10 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 9.0.2 + pytest-asyncio 1.3.0 |
| **Config file** | pyproject.toml `[tool.pytest.ini_options]` (created in this phase) |
| **Quick run command** | `.venv/bin/python -m pytest tests/ -x --tb=short` |
| **Full suite command** | `.venv/bin/python -m pytest tests/ --tb=short` |
| **Estimated runtime** | ~30 seconds |

---

## Sampling Rate

- **After every task commit:** Run `.venv/bin/python -m pytest tests/ -x --tb=short`
- **After every plan wave:** Run `.venv/bin/python -m pytest tests/ --tb=short`
- **Before `/gsd:verify-work`:** Full suite must be green
- **Max feedback latency:** 30 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 10-01-01 | 01 | 1 | PKG-01 | integration | `.venv/bin/pip install . && .venv/bin/pip show -f srmf \| grep conf/` | ❌ W0 | ⬜ pending |
| 10-01-02 | 01 | 1 | PKG-02 | unit | `.venv/bin/python -c "import os; pre=dict(os.environ); import srmf; post=dict(os.environ); assert pre==post"` | ❌ W0 | ⬜ pending |
| 10-01-03 | 01 | 1 | PKG-02 | unit | `.venv/bin/python -c "import os; pre=dict(os.environ); import srmf.cli; post=dict(os.environ); assert pre==post"` | ❌ W0 | ⬜ pending |
| 10-02-01 | 02 | 1 | PKG-03 | unit | `.venv/bin/python -m pytest tests/test_settings.py -x` | ❌ W0 | ⬜ pending |
| 10-02-02 | 02 | 1 | PKG-03 | unit | `.venv/bin/python -m pytest tests/test_settings.py::test_direct_construction -x` | ❌ W0 | ⬜ pending |
| 10-02-03 | 02 | 1 | PKG-03 | unit | `.venv/bin/python -m pytest tests/test_settings.py::test_missing_api_key -x` | ❌ W0 | ⬜ pending |
| 10-03-01 | 03 | 2 | QUAL-02 | e2e | `srmf assess -n "Test Corp" -c US -s "manufacturing"` | tests/test_cli.py (may need update) | ⬜ pending |
| 10-04-01 | 04 | 3 | REGR | regression | `.venv/bin/python -m pytest tests/ -x --tb=short` | ✅ 50+ test files | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/test_settings.py` — stubs for PKG-03: construction, from_env, validation, nested access
- [ ] `tests/test_packaging.py` — stubs for PKG-01, PKG-02: install verification, zero side effects
- [ ] `pyproject.toml` `[tool.pytest.ini_options]` section — framework config

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| CLI parity (srmf assess end-to-end) | QUAL-02 | Requires running LLM + external services | Run `srmf assess -n "Test Corp" -c US -s "manufacturing"` and verify output |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 30s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
