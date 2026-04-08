---
phase: 1
slug: foundation
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-03-14
---

# Phase 1 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 9.0.2 + pytest-asyncio 1.3.0 |
| **Config file** | none — Wave 0 creates pytest.ini with asyncio_mode = auto |
| **Quick run command** | `.venv/bin/python -m pytest tests/ -x --tb=short` |
| **Full suite command** | `.venv/bin/python -m pytest tests/ -v --tb=short` |
| **Estimated runtime** | ~5 seconds |

---

## Sampling Rate

- **After every task commit:** Run `.venv/bin/python -m pytest tests/ -x --tb=short`
- **After every plan wave:** Run `.venv/bin/python -m pytest tests/ -v --tb=short`
- **Before `/gsd:verify-work`:** Full suite must be green
- **Max feedback latency:** 10 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 01-01-01 | 01 | 1 | INFR-01 | unit | `.venv/bin/python -m pytest tests/test_state.py -x` | ❌ W0 | ⬜ pending |
| 01-01-02 | 01 | 1 | INFR-04 | unit | `.venv/bin/python -m pytest tests/test_entity.py -x` | ❌ W0 | ⬜ pending |
| 01-02-01 | 02 | 1 | INFR-02 | unit | `.venv/bin/python -m pytest tests/test_http.py -x` | ❌ W0 | ⬜ pending |
| 01-02-02 | 02 | 1 | INFR-03 | unit | `.venv/bin/python -m pytest tests/test_llm.py -x` | ❌ W0 | ⬜ pending |
| 01-02-03 | 02 | 1 | INFR-05 | unit | `.venv/bin/python -m pytest tests/test_prompts.py -x` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `pytest.ini` — asyncio_mode = auto (prevents silent async test skips with pytest-asyncio strict mode)
- [ ] `tests/conftest.py` — shared fixtures (FileDataStore instance, sample config paths)
- [ ] `tests/test_state.py` — stubs for INFR-01 (PipelineState, initial_state, route_after_scoring)
- [ ] `tests/test_entity.py` — stubs for INFR-04 (EntityProfile, country_iso3, country_name_to_iso2)
- [ ] `tests/test_http.py` — stubs for INFR-02 (get_http_client singleton, retry on 429/503 via respx)
- [ ] `tests/test_llm.py` — stubs for INFR-03 (create_llm, get_llm singleton)
- [ ] `tests/test_prompts.py` — stubs for INFR-05 (load_prompt, variable substitution)

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| LLM responds to test prompt | INFR-03 | Requires live OpenRouter API key | Run `.venv/bin/python -c "import asyncio; from srmf.llm import get_llm; print(asyncio.run(get_llm().ainvoke('test')))"` |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 10s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
