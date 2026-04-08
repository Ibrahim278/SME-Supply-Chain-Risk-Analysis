# Phase 6 Code Quality Audit — 2026-03-18

## High (should fix)

### 1. God method: `CalculateThemeScoreTool.run()` — 200 lines, 6 responsibilities
**File:** `srmf/tools/scoring.py:69-271`
**Principle:** Single Responsibility
**Problem:** Performs parsing findings, matching findings to indicators, scoring non-clear indicators (judgemental vs deterministic branches), scoring clear indicators, applying mitigating cap, and floor/ceiling + traffic light. Hardest method to read and test in isolation.
**Fix:** Extract `_match_findings_to_indicators()`, `_score_non_clear_indicators()`, `_score_clear_indicators()`, `_apply_mitigating_cap()`. The `run()` method becomes a 15-line orchestrator.

### 2. DRY: FileDataStore has 3 repeated patterns (17 occurrences total)
**File:** `srmf/store/file_store.py`
**Principle:** DRY (3x threshold exceeded)

**2a. Save-to-assessments pattern (5x)** — lines 186, 203, 219, 236, 96
Each `save_*` method repeats: `path = ... / "assessments" / "name.json"`, `mkdir`, `write_text(json.dumps(...))`, `_invalidate()`.
**Fix:** Extract `async def _save_json(self, filename: str, data: dict, cache_key: str)`.

**2b. Load-from-assessments pattern (4x)** — lines 194, 211, 227, 244
Each loader repeats: `_factory` closure checking `path.exists()`, `_load_json`, optional `model_validate`, wrapped in `_acached`.
**Fix:** Extract `async def _load_assessment(self, filename: str, cache_key: str, model=None)`.

**2c. Curated-data loader pattern (8x)** — lines 60-120
`epi`, `ituc`, `gsi`, `tip`, `cpi`, `ilab`, `wgi`, `child_labor`, `uflpa` all follow: `_factory` → `IndexType(await self._load_json(...))` → `_acached`.
**Fix:** Extract `async def _load_curated(self, key: str, filename: str, cls)` — each method becomes a one-liner.

### 3. DRY: `model_config = ConfigDict(extra="forbid")` repeated ~80 times
**File:** `srmf/tools/models.py` (throughout)
**Principle:** DRY
**Problem:** Every model class repeats the same config line.
**Fix:** Define `class StrictModel(BaseModel): model_config = ConfigDict(extra="forbid")` and inherit from it. Eliminates ~80 lines; policy changes in one place.

### 4. Missing `Any` import
**File:** `srmf/tools/scoring.py:307`
**Principle:** Correctness
**Problem:** `_safe_float(value: Any)` uses `Any` without importing it. Works at runtime due to `from __future__ import annotations` but breaks introspection tools (`get_type_hints()`).
**Fix:** Add `from typing import Any` to imports.

## Medium (fix when touching these files)

### 5. DRY: `_score_range` / `_score_continuous` duplicated normalization
**File:** `srmf/tools/scoring.py:346-361` and `382-391`
**Principle:** DRY
**Problem:** Both extract raw value, null-check, compute `risk_position` based on direction, clamp to [0,1], interpolate within `[range_min, range_max]`, clamp again. Identical 10-line sequence.
**Fix:** Extract `_interpolate(raw_value, scale_min, scale_max, range_min, range_max, descending) -> float` and `_extract_raw_float(indicator, finding) -> float | None`.

### 6. DRY: `JudgementalIndicator` construction duplicated
**File:** `srmf/tools/scoring.py:133-139` and `176-182`
**Principle:** DRY (2 identical 7-line blocks)
**Problem:** Same field mapping in two places. One maintenance change requires updating both.
**Fix:** Extract `_build_judgemental(indicator, scoring, matched) -> JudgementalIndicator`.

### 7. Dependency inversion: `rf` parameter untyped
**File:** `srmf/tools/scoring.py:286, 319`
**Principle:** Dependency Inversion
**Problem:** `_score_deterministic` and `_score_range` accept `rf` without type annotation (effectively `Any`).
**Fix:** Type as `rf: RiskFramework`.

### 8. DRY: `traffic_light` / `traffic_light_label` near-identical
**File:** `srmf/store/base.py:89-99`
**Principle:** DRY
**Problem:** Identical loop + range-check logic, differing only in return value (`color` vs `band["label"]`).
**Fix:** Extract `_find_traffic_band(score) -> tuple[str, dict]`, both methods call it.

### 9. God method: `_build_markdown` — 115 lines
**File:** `srmf/tools/report.py:153-288`
**Principle:** Single Responsibility
**Problem:** Assembles 8 distinct report sections in one method. Changes to one section risk breaking another.
**Fix:** Extract per-section helpers: `_md_header()`, `_md_theme_scores()`, `_md_red_flags()`, `_md_verification()`, `_md_narrative()`, `_md_gaps()`, `_md_sources()`.

## Low (nice to have)

### 10. Interface segregation: `DataStore` is a 30-method god interface
**File:** `srmf/store/base.py:415-501`
**Principle:** Interface Segregation
**Problem:** Spans config loading, curated data, sanctions cache, generic CRUD, and assessment persistence. A tool needing only `risk_framework()` depends on the entire interface.
**Fix:** Define `Protocol` classes for subsets (`ScoringStore`, `ResearchStore`). Significant refactor — defer.

### 11. Variable shadowing: `scoring_type` reassigned
**File:** `srmf/tools/scoring.py:150`
**Principle:** Clarity
**Problem:** `scoring_type` assigned at line 109, then overwritten at line 150 inside the judgemental branch with `scoring.get("type", "fixed")` — same value, confusing.
**Fix:** Remove line 150, reuse existing `scoring_type`.

### 12. Double iteration of indicators list
**File:** `srmf/tools/scoring.py:106, 206`
**Principle:** Hoist loop-invariant work
**Problem:** Indicators iterated twice (non-clear pass, clear pass). Every indicator tested with `_is_clear_indicator()` twice.
**Fix:** Partition into `clear` and `non_clear` lists once upfront.

### 13. Uncached linear scan in `red_flag()`
**File:** `srmf/store/base.py:107-111`
**Principle:** Hoist loop-invariant work
**Problem:** `red_flag(trigger_id)` does linear scan every call, unlike `_build_indicator_index()` which caches.
**Fix:** Build `_red_flag_index: dict[int, dict]` lazily.
