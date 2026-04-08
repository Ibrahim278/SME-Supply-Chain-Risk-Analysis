---
status: complete
phase: 04-country-risk-human-rights
source: [04-01-SUMMARY.md, 04-02-SUMMARY.md, 04-03-SUMMARY.md]
started: 2026-03-16T07:37:00Z
updated: 2026-03-16T08:10:00Z
---

## Current Test

[testing complete]

## Tests

### 1. CPI Lookup — Known Country
expected: CPI tool returns found=True with score, rank, year for Bangladesh (BD). Score in 20-30 range.
result: pass

### 2. CPI Lookup — Invalid Code
expected: CPI tool returns ok=False with "Invalid ISO-2" error for a garbage code like "123".
result: pass

### 3. Country Indices — Known Country
expected: CountryIndicesTool returns EPI score, ITUC rating, GSI prevalence, and TIP tier for Bangladesh (BD). All four should be non-null.
result: pass

### 4. WorldBank ESG — Known Country
expected: WorldbankEsgTool returns 6 WGI indicators with numeric values, a wgi_avg, and a child_labor_rate for Bangladesh (BD). wgi_indicator_count=6.
result: pass

### 5. WorldBank ESG — Partial Data Country
expected: WorldbankEsgTool returns available WGI indicators for a country with incomplete data. wgi_indicator_count < 6, computed average from available indicators.
result: skipped
reason: All 193 countries in curated WGI dataset have complete 6-indicator data. Scenario covered by unit tests with mock fixtures.

### 6. Forced Labor — Known Match
expected: CheckForcedLaborTool returns ilab_match=True with matched_goods for Bangladesh + textiles sector. matched_goods should include entries with child_labor and/or forced_labor flags.
result: pass

### 7. Forced Labor — No Match
expected: CheckForcedLaborTool returns ilab_match=False for a country+sector with no ILAB entries (e.g., Denmark + technology).
result: pass

### 8. Modern Slavery UK — Known Company
expected: CheckModernSlaveryTool returns found=True for a company name present in the UK Modern Slavery Registry CSV (e.g., "Tesco PLC"). match_score >= 80, quality_indicators present.
result: pass

### 9. Modern Slavery — Not Applicable Country
expected: CheckModernSlaveryTool returns match_status="not_applicable" for a non-UK/AU/CA country (e.g., US).
result: pass

### 10. GLEIF Ownership — Entity With LEI
expected: GleifLookupTool returns ownership_status field (disclosed/exempt/unknown) for a known LEI entity. The field should not be null or missing.
result: pass

### 11. UFLPA Entity Match
expected: CheckUflpaTool returns found=True with matched_entity and score>=80 for a known UFLPA entity name (e.g., "Hoshine Silicon Industry Co. Ltd").
result: pass

### 12. Screen Entity — UFLPA Fallback
expected: When Yente is unavailable, screen_entity falls back to curated UFLPA matching and returns T3_UFLPA indicator for a matching entity.
result: pass

## Summary

total: 12
passed: 11
issues: 0
pending: 0
skipped: 1

## Gaps

[none]
