# Phase 6 Codex Review — 2026-03-18

## Round 1 — RESOLVED

All 7 findings from the initial review have been fixed and verified (439/439 tests pass).

### 1. Entity profile write/read mismatch — FIXED
`save_entity_profile` now writes to disk via `FileDataStore.save_entity_profile()`, same path that `entity_profile()` reads. Follows `save_scoring_outcome`/`scoring_outcome` pattern.

### 2. Stale indicator IDs across phases — FIXED
Tool hints aligned to framework theme indicator IDs:
- `cpi.py`: `T5_CPI_LOW`/`T6_CPI_LOW` → `T5_CPI_INVERT`/`T6_CPI`
- `country_indices.py`: `T4_EPI_LOW`/`T6_ITUC_BAD`/`T6_MODERN_SLAVERY` → `T4_LOW_EPI`/`T6_ITUC`/`T6_GSI`
- `risk_framework.json` interpretation_rules `indicator_ids` aligned to match
- Integration test stale IDs fixed: `T6_WGI` → `T5_WGI_LOW`, `T4_ENVIRO_ALLEGE` → `T4_INCIDENT`

### 3. `source_id` mismatch for web evidence — FIXED
Added `"web"` to all `data_sources` lists in `risk_framework.json` alongside `"web_evidence"`. Web tools use `source_id = "web"`, so the scoring gating check now matches.

### 4. Judgemental red flags fire without evidence — FIXED
Added `if relevant_findings:` guard before appending to `needs_judgment` in `scoring.py`. Updated test that relied on old behavior.

### 5. Confidence reasoning not persisted — FIXED
Added `confidence_reasoning: str = ""` to `SaveScoringOutcomeInput` and `GetScoresData`. Threaded through `SaveScoringOutcomeTool` → `ScoringOutcome` and `GetScoresTool` → `GetScoresData`.

### 6. Report JSON missing fields — FIXED
Added `confidence_reasoning` and `requires_verification` fields to `ReportJson`. `RenderReportTool` now populates both from the scoring outcome and needs_review findings.

### 7. Numeric coercion unchecked — FIXED
Added `_safe_float()` helper in `scoring.py`. `_score_range()` and `_score_continuous()` now return 0 on non-numeric values instead of crashing.

---

## Round 2 — OPEN

Re-review after fixes. New findings only (no repeats from Round 1).

### 8. Partial `theme_scores` silently accepted — FIXED
Added warning log in `SaveScoringOutcomeTool` when themes are missing from `theme_scores`. Still defaults to 0 (intentional design), but now logs which themes are absent.

### 9. `T7_NO_SECTOR_CERT` indicator is dead — FIXED
Changed from `"evaluation": "deterministic"` to `"evaluation": "judgemental"` with `scoring_guidance` in `risk_framework.json`. LLM agent can now score it from web evidence, same as other T7 indicators.

### 10. Findings only persisted in memory — ACCEPTABLE
By design: single-pipeline-run architecture. Typed assessment outputs (scoring_outcome, entity_profile, report) persist to disk. Findings are working data consumed within one execution. Not an implementation gap — plan deliberately uses in-memory collections for this.

### 11. Report `assessment_date` non-deterministic — FIXED
Added `assessment_date: str = ""` to `RenderReportInput`. If provided, used as-is; falls back to `datetime.now()` for backward compatibility.

### 12. Theme assessment mismatch unvalidated — FIXED
Added warning log in `RenderReportTool` when theme_ids in `inp.theme_assessments` don't match `outcome.theme_scores` keys. Pure formatter design preserved (no hard failure), but mismatches are now observable.

### 13. Identified person key collision — DEFERRED
Low probability for single-supplier assessments. Plan explicitly chose `{name}_{role}` key. Will address if multi-supplier or collision cases arise.

### 14. Judgement overrides not bounds-checked — FIXED
Added clamping in `CalculateThemeScoreTool`: `range` overrides clamped to `[range_min, range_max]`, `fixed` overrides clamped to exact configured points. Warning logged on clamp.
