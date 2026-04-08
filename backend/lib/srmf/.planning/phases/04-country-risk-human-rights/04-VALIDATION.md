---
phase: 4
slug: country-risk-human-rights
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-03-16
---

# Phase 4 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 7.x + pytest-asyncio (asyncio_mode=auto) |
| **Config file** | pytest.ini |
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
| 04-01-01 | 01 | 1 | CTRY-01 | unit | `.venv/bin/python -m pytest tests/test_cpi.py -x` | ❌ W0 | ⬜ pending |
| 04-01-02 | 01 | 1 | CTRY-02, CTRY-07 | unit | `.venv/bin/python -m pytest tests/test_worldbank.py -x` | ❌ W0 | ⬜ pending |
| 04-01-03 | 01 | 1 | CTRY-03, CTRY-04, CTRY-05, CTRY-06 | unit | `.venv/bin/python -m pytest tests/test_country_risk.py -x` | ❌ W0 | ⬜ pending |
| 04-02-01 | 02 | 1 | HRTS-02 | unit | `.venv/bin/python -m pytest tests/test_forced_labor.py -x` | ❌ W0 | ⬜ pending |
| 04-02-02 | 02 | 1 | HRTS-03 | unit | `.venv/bin/python -m pytest tests/test_modern_slavery.py -x` | ❌ W0 | ⬜ pending |
| 04-03-01 | 03 | 2 | HRTS-01 | unit | `.venv/bin/python -m pytest tests/test_uflpa.py -x` | ❌ W0 | ⬜ pending |
| 04-03-02 | 03 | 2 | HRTS-04 | unit | `.venv/bin/python -m pytest tests/test_gleif.py -x` | ✅ (extend) | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/test_cpi.py` — stubs for CTRY-01 (CPI lookup)
- [ ] `tests/test_country_risk.py` — stubs for CTRY-03, CTRY-04, CTRY-05, CTRY-06 (CountryIndicesTool)
- [ ] `tests/test_worldbank.py` — stubs for CTRY-02, CTRY-07 (WorldbankEsgTool with DataStore)
- [ ] `tests/test_forced_labor.py` — stubs for HRTS-02 (ILAB sector matching)
- [ ] `tests/test_uflpa.py` — stubs for HRTS-01 (UFLPA curated fallback)
- [ ] `tests/test_modern_slavery.py` — stubs for HRTS-03 (UK/AU/CA)
- [ ] `tests/test_gleif.py` (extend existing) — stubs for HRTS-04 (BO ownership check)

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| AU modern slavery scrape returns real data | HRTS-03 | Requires live BrightData MCP + real AU registry | Run integration test with `@pytest.mark.integration`, verify JSON response has expected fields |
| CA modern slavery scrape returns real data | HRTS-03 | Requires live BrightData MCP + real CA catalogue | Run integration test with `@pytest.mark.integration`, verify JSON response has expected fields |
| GLEIF Level 2 live query returns ownership | HRTS-04 | Requires live GLEIF API access | Run integration test with known LEI (e.g., Apple: 2549009LMMPO8TEN4E86) |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 15s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
