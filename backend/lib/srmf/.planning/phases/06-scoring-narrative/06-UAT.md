---
status: complete
phase: 06-scoring-narrative
source: [06-01-SUMMARY.md, 06-02-SUMMARY.md, 06-03-SUMMARY.md]
started: 2026-03-17T18:16:00Z
updated: 2026-03-17T20:30:00Z
---

## Current Test

[testing complete]

## Tests

### 1. Full Pipeline Integration — Scoring Rules
expected: Run `PYTHONPATH=. .venv/bin/python tests/test_phase6_integration.py` — Step 1 should show all 7 themes loaded from risk_framework.json with correct weights (T1=0.1, T2=0.15, T3=0.2, T4=0.1, T5=0.15, T6=0.15, T7=0.15) and a mix of deterministic + judgemental indicators per theme.
result: PASS — All 7 themes loaded correctly. T1: 8 indicators (7 det + 1 jdg), T3: 6 indicators (3 det + 3 jdg), T7: 6 indicators (2 det + 4 jdg). Weights confirmed.

### 2. Full Pipeline Integration — Theme Score Calculation
expected: Step 2 should show T3 Labour scoring ~40 (amber) after two-pass with ILAB judgemental override, T5 Governance scoring ~19 from CPI inversion, T6 Country scoring ~15 from ITUC. T1/T2 should show CLEAR indicators firing (0 pts). Themes with no findings (T4, T7) score 0.
result: PASS — T3=40.0 (AMBER) after two-pass (TIP=10 + ILAB_HIT=30), T5=19.0 from CPI inversion, T6=15.0 from ITUC. T1/T2 fired CLEAR=0pts. T4/T7=0 with no indicators.

### 3. Full Pipeline Integration — Confidence & Red Flags
expected: Step 3 should show confidence grade A (8 sources, 6 tier 1-2). Step 4 should show 0 deterministic red flags triggered but 5 judgemental triggers needing review.
result: PASS — Grade A (8 sources, 6 tier 1-2). 0 deterministic red flags. 5 judgemental triggers needing review (#4 TIP pairing, #5 forced labor, #6 env harm, #7 CPI+corruption, #9 adverse media).

### 4. Full Pipeline Integration — Composite Score & Persistence
expected: Step 5 should show composite ~13/100 (weighted avg across themes). Step 6 should round-trip verify same score from persistence. Research gaps should include T4 and T7.
result: PASS — Composite 13.1/100. Round-trip verified. Research gaps: T4, T7.

### 5. Full Pipeline Integration — Report Output
expected: Step 7 should produce a complete markdown report with: header (supplier name, country, sector, date), overall score GREEN, theme scores table (T3 AMBER, others GREEN, T4/T7 marked "No data available"), REQUIRES VERIFICATION section for the yente needs_review finding, sources section with 8 sources (tier 4 web_search marked [unverified]), and EDD NOT required.
result: PASS — Full report generated (2640 chars). Header correct. GREEN overall. T3 AMBER, T4/T7 "No data available". REQUIRES VERIFICATION shows "Dhaka Textile Corp" yente match. 8 sources listed, web_search [unverified]. EDD=NO. JSON report mirrors markdown.

### 6. Scoring Is Config-Driven (No Hardcoded Logic)
expected: `grep -n "T[0-9]_" srmf/tools/scoring.py` should return nothing — zero hardcoded indicator IDs.
result: PASS — grep returned empty. All scoring dispatches on config fields (indicator["scoring"]["type"]).

### 7. Full Test Suite Regression
expected: Run `.venv/bin/python -m pytest tests/ --tb=short` — all tests pass (~439+) with zero regressions from earlier phases (01-05).
result: PASS — 439 passed, 0 failures, 9 warnings (deprecation only) in 370.60s.

## Summary

total: 7
passed: 7
issues: 0
pending: 0
skipped: 0

## Gaps

[none]
