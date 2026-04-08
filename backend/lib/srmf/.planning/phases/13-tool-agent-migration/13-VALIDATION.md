---
phase: 13
slug: tool-agent-migration
status: draft
nyquist_compliant: true
wave_0_complete: true
created: 2026-03-25
---

# Phase 13 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 7.x |
| **Config file** | pyproject.toml |
| **Quick run command** | `.venv/bin/python -m pytest tests/ -q --tb=short -x` |
| **Full suite command** | `.venv/bin/python -m pytest tests/ -q` |
| **Estimated runtime** | ~12 seconds |

---

## Sampling Rate

- **After every task commit:** Run `.venv/bin/python -m pytest tests/ -q --tb=short -x`
- **After every plan wave:** Run `.venv/bin/python -m pytest tests/ -q`
- **Before `/gsd:verify-work`:** Full suite must be green
- **Max feedback latency:** 12 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 13-01-00 | 01 | 1 | DATA-05 SC4 | baseline | `test -f .planning/phases/13-tool-agent-migration/baseline_test_counts.txt` | n/a | pending |
| 13-01-01 | 01 | 1 | DATA-05 | unit | `.venv/bin/python -c "from srmf.tools.deps import ToolDeps; from srmf.store.adapter import LegacyDataStoreAdapter; print('OK')"` | yes | pending |
| 13-01-02 | 01 | 1 | DATA-05 | unit | `.venv/bin/python -m pytest tests/test_scoring_engine.py tests/test_source_catalog.py tests/test_brightdata_search.py tests/test_findings_store.py -q --tb=short` | yes | pending |
| 13-02-01 | 02 | 2 | DATA-05 | unit | `.venv/bin/python -c "from srmf.tools.cpi import CpiLookupTool; from srmf.tools.country_indices import CountryIndicesTool; print('OK')"` | yes | pending |
| 13-02-02 | 02 | 2 | DATA-05 | unit | `.venv/bin/python -m pytest tests/test_cpi.py tests/test_country_risk.py tests/test_worldbank.py tests/test_forced_labor.py tests/test_uflpa.py tests/test_modern_slavery.py -q --tb=short` | yes | pending |
| 13-03-01 | 03 | 3 | DATA-05 | unit | `.venv/bin/python -c "from srmf.tools.summarize import SummarizeTool; from srmf.tools.report import RenderReportTool; print('OK')"` | yes | pending |
| 13-03-02 | 03 | 3 | DATA-05 | unit | `.venv/bin/python -c "from srmf.agents.pre_compute import run_pre_compute; from srmf.agents.identity_agent import run_identity; print('OK')"` | yes | pending |
| 13-04-01 | 04 | 4 | DATA-05 | unit | `.venv/bin/python -c "from srmf.agents.graph import build_graph; print('OK')"` | yes | pending |
| 13-04-02 | 04 | 4 | DATA-05 | unit | `.venv/bin/python -m pytest tests/test_summarize.py tests/test_report.py tests/test_pre_compute.py tests/test_scoring_agent.py tests/test_narrative_agent.py -q --tb=short` | yes | pending |
| 13-05-01 | 05 | 5 | DATA-05 SC2 | integration | `.venv/bin/python -m pytest tests/ -q --tb=short` (after adapter NotImplementedError) | yes | pending |
| 13-05-02 | 05 | 5 | DATA-05 SC3 | integration | `test ! -d srmf/store && grep -rn "DataStore" srmf/ --include="*.py" \| wc -l \| xargs test 0 -eq` | n/a | pending |

*Status: pending -- green -- red -- flaky*

---

## Wave 0 Requirements

*Existing infrastructure covers all phase requirements.*

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| CLI output identical to pre-migration baseline | DATA-05 SC4 | Requires live external services (OpenRouter, Yente, BrightData) for full assessment run | Run `srmf assess -n "Acme Corp" -c US -s "Manufacturing"` after migration and diff against `.planning/phases/13-tool-agent-migration/baseline_output.txt`. Test count comparison is automated in Plan 05 Task 2. |

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify or Wave 0 dependencies
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references
- [x] No watch-mode flags
- [x] Feedback latency < 12s
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
