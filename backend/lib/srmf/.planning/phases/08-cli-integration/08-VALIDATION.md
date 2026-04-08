---
phase: 8
slug: cli-integration
status: validated
nyquist_compliant: true
wave_0_complete: true
created: 2026-03-19
validated: 2026-03-19
---

# Phase 8 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 9.0.2 + pytest-asyncio 0.23+ |
| **Config file** | pytest.ini (asyncio_mode = auto) |
| **Quick run command** | `.venv/bin/python -m pytest tests/test_cli.py -x --tb=short` |
| **Full suite command** | `.venv/bin/python -m pytest tests/ -x --tb=short -m "not integration"` |
| **Estimated runtime** | ~6 seconds (unit), ~180 seconds (with E2E) |

---

## Sampling Rate

- **After every task commit:** Run `.venv/bin/python -m pytest tests/test_cli.py -x --tb=short`
- **After every plan wave:** Run `.venv/bin/python -m pytest tests/ -x --tb=short -m "not integration"`
- **Before `/gsd:verify-work`:** Full suite must be green
- **Max feedback latency:** 6 seconds (unit tests only)

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 08-01-01 | 01 | 1 | CLIF-01 | unit | `.venv/bin/python -m pytest tests/test_cli.py::test_cli_help -x` | ✅ | ✅ green |
| 08-01-02 | 01 | 1 | CLIF-01 | unit | `.venv/bin/python -m pytest tests/test_cli.py::test_country_validation_valid tests/test_cli.py::test_country_validation_invalid tests/test_cli.py::test_country_validation_suggestions -x` | ✅ | ✅ green |
| 08-01-03 | 01 | 1 | CLIF-01 | unit | `.venv/bin/python -m pytest tests/test_cli.py::test_preflight_missing_api_key tests/test_cli.py::test_preflight_yente_unreachable -x` | ✅ | ✅ green |
| 08-01-04 | 01 | 1 | CLIF-02 | unit | `.venv/bin/python -m pytest tests/test_cli.py::test_report_paths_output_override -x` | ✅ | ✅ green |
| 08-01-05 | 01 | 1 | CLIF-02 | unit | `.venv/bin/python -m pytest tests/test_cli.py::test_report_paths_collision -x` | ✅ | ✅ green |
| 08-01-06 | 01 | 1 | CLIF-02 | unit | `.venv/bin/python -m pytest tests/test_cli.py::test_assess_command_invokes_pipeline -x` | ✅ | ✅ green |
| 08-01-07 | 01 | 1 | CLIF-03 | unit | `.venv/bin/python -m pytest tests/test_cli.py::test_progress_events -x` | ✅ | ✅ green |
| 08-02-01 | 02 | 2 | CLIF-01/02/03 | integration | `.venv/bin/python -m pytest tests/test_cli_e2e.py -x --show-output -m integration` | ✅ | ✅ green (human-verified) |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Additional Test Coverage

Tests beyond the per-task map that cover phase requirements:

| Test | File | Requirement |
|------|------|-------------|
| `test_country_validation_valid` | tests/test_cli.py | CLIF-01 |
| `test_slugify` | tests/test_cli.py | CLIF-02 |
| `test_report_paths_default` | tests/test_cli.py | CLIF-02 |
| `test_e2e_country_validation_rejects_bad_code` | tests/test_cli_e2e.py | CLIF-01 |

---

## Wave 0 Requirements

- [x] `tests/test_cli.py` — 12 unit tests for CLIF-01, CLIF-02, CLIF-03 (mocked pipeline)
- [x] `tests/test_cli_e2e.py` — E2E smoke test with real LLM (integration marker)

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Rich progress panel visual fidelity | CLIF-03 | Visual rendering cannot be asserted in headless test | Run `srmf assess --supplier-name "Acme" --country US --sector manufacturing`, verify stacked table shows completed/active/upcoming nodes with spinners |
| Verbose mode scrolling log layout | CLIF-03 | Layout split rendering needs visual inspection | Run with `--verbose`, verify progress panel pinned at top with scrolling log below |

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify or Wave 0 dependencies
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references
- [x] No watch-mode flags
- [x] Feedback latency < 15s
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** approved 2026-03-19

---

## Validation Audit 2026-03-19

| Metric | Count |
|--------|-------|
| Gaps found | 1 |
| Resolved | 1 |
| Escalated | 0 |

**Gap resolved:** 08-01-07 (CLIF-03 progress events) — added `test_progress_events` asserting event-to-state transitions via captured Rich Live renders.

**Bug found and fixed:** CLI used `@click.command("assess")` instead of `@click.group()` + `@cli.command("assess")`, causing `python -m srmf assess` to fail with "unexpected extra argument". Fixed by adding `cli` group.
