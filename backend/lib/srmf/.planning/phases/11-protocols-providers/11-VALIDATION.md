---
phase: 11
slug: protocols-providers
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-03-25
---

# Phase 11 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 8.0+ with pytest-asyncio 0.23+ |
| **Config file** | pyproject.toml [tool.pytest.ini_options] |
| **Quick run command** | `.venv/bin/python -m pytest tests/ -q -x` |
| **Full suite command** | `.venv/bin/python -m pytest tests/ -q` |
| **Estimated runtime** | ~3 seconds |

---

## Sampling Rate

- **After every task commit:** Run `.venv/bin/python -m pytest tests/ -q -x`
- **After every plan wave:** Run `.venv/bin/python -m pytest tests/ -q`
- **Before `/gsd:verify-work`:** Full suite must be green
- **Max feedback latency:** 5 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 11-01-01 | 01 | 1 | PROV-01 | unit | `.venv/bin/python -m pytest tests/test_interfaces.py -q -x` | ❌ W0 | ⬜ pending |
| 11-01-02 | 01 | 1 | PROV-01 | unit | `.venv/bin/python -m pytest tests/test_interfaces.py -q -x` | ❌ W0 | ⬜ pending |
| 11-02-01 | 02 | 1 | PROV-02 | unit | `.venv/bin/python -m pytest tests/test_providers.py -q -x` | ❌ W0 | ⬜ pending |
| 11-02-02 | 02 | 1 | PROV-02 | unit | `.venv/bin/python -m pytest tests/test_providers.py -q -x` | ❌ W0 | ⬜ pending |
| 11-03-01 | 03 | 1 | PROV-03 | unit | `.venv/bin/python -m pytest tests/test_providers.py -q -x` | ❌ W0 | ⬜ pending |
| 11-03-02 | 03 | 1 | PROV-03 | unit | `.venv/bin/python -m pytest tests/test_providers.py -q -x` | ❌ W0 | ⬜ pending |
| 11-04-01 | 04 | 2 | PROV-04 | smoke | `grep -r "get_llm" srmf/agents/ \|\| true` | existing | ⬜ pending |
| 11-04-02 | 04 | 2 | PROV-04 | regression | `.venv/bin/python -m pytest tests/ -q` | existing | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/test_interfaces.py` — covers PROV-01 (Protocol importability, @runtime_checkable checks, no side effects)
- [ ] `tests/test_providers.py` — covers PROV-02, PROV-03 (isinstance checks, behavioral tests for default providers, LLM cache-by-config test)

*Existing test infrastructure (pytest, pytest-asyncio, conftest.py) covers all framework requirements.*

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| No module-level singletons remain | PROV-04 | Grep check, not unit test | `grep -n "^_.*=" srmf/llm.py srmf/http.py srmf/tools/brightdata_mcp.py` — expect 0 mutable globals |
| get_llm absent from agents/ | PROV-04 | Grep check, not unit test | `grep -r "get_llm" srmf/agents/` — expect 0 hits |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 5s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
