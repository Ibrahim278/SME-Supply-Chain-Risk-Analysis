---
phase: 16
slug: structure-aware-summarize-pipeline
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-03-26
---

# Phase 16 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 7.x |
| **Config file** | `pyproject.toml` |
| **Quick run command** | `.venv/bin/python -m pytest tests/test_page_parser.py tests/test_evidence_ranker.py tests/test_summarize.py -q` |
| **Full suite command** | `.venv/bin/python -m pytest tests/ -q` |
| **Estimated runtime** | ~15 seconds |

---

## Sampling Rate

- **After every task commit:** Run `.venv/bin/python -m pytest tests/test_page_parser.py tests/test_evidence_ranker.py tests/test_summarize.py -q`
- **After every plan wave:** Run `.venv/bin/python -m pytest tests/ -q`
- **Before `/gsd:verify-work`:** Full suite must be green
- **Max feedback latency:** 15 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 16-01-01 | 01 | 1 | D-36 | unit | `.venv/bin/python -m pytest tests/test_page_parser.py -q` | ❌ W0 | ⬜ pending |
| 16-01-02 | 01 | 1 | D-06,D-07,D-08,D-09,D-10 | unit | `.venv/bin/python -m pytest tests/test_page_parser.py -q` | ❌ W0 | ⬜ pending |
| 16-01-03 | 01 | 1 | D-13,D-14,D-15,D-16,D-17 | unit | `.venv/bin/python -m pytest tests/test_page_parser.py -q` | ❌ W0 | ⬜ pending |
| 16-02-01 | 02 | 1 | D-18,D-19,D-20 | unit | `.venv/bin/python -m pytest tests/test_evidence_ranker.py -q` | ❌ W0 | ⬜ pending |
| 16-03-01 | 03 | 2 | D-02,D-03 | unit | `.venv/bin/python -m pytest tests/test_summarize.py -q` | ✅ | ⬜ pending |
| 16-03-02 | 03 | 2 | D-22,D-25,D-28,D-29 | unit | `.venv/bin/python -m pytest tests/test_summarize.py -q` | ✅ | ⬜ pending |
| 16-04-01 | 04 | 3 | D-23,D-30 | integration | `.venv/bin/python -m pytest tests/test_summarize.py -q` | ✅ | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/test_page_parser.py` — stubs for HTML/markdown section parsing, link extraction, boilerplate removal
- [ ] `tests/test_evidence_ranker.py` — stubs for hybrid scoring, evidence selection, short content optimization

*Existing `tests/test_summarize.py` covers summarize tool integration — update in-place per D-38.*

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| BrightData `scrape_as_html` MCP output format | D-01,D-02 | Requires live BrightData MCP connection | Run live assessment with `--debug`, verify HTML content in logs |

*All other behaviors have automated verification via mocked HTTP responses.*

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 15s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
