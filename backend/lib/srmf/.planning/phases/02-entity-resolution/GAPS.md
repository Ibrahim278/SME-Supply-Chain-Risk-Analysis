# Phase 02 Gaps (noted during UAT)

## 1. Screening results too lossy for downstream scoring

**Problem:** The entity resolver reduces rich Yente matches to flat name lists:
```python
sanctions_hits: list[str] = ["Sberbank of Russia"]  # loses score, datasets, topics
pep_hits: list[str] = []
```
The scorer can't distinguish exact vs fuzzy matches, can't identify BIS/MDB/INTERPOL specifically, can't flag review-zone matches, and can't audit WHY a risk indicator was fired.

**Root cause:** Two independent dimensions — score ("is this our entity?") and topics ("what lists are they on?") — are collapsed into a single boolean decision in the resolver. A score 0.72 match with "export.control" topic could be a completely different company.

**Design (evidence + adjudication pattern, per Codex review):**

Three-layer separation:
1. **YenteMatch** (tool layer) — raw Yente evidence, stays as-is
2. **ScreeningMatch** (resolver layer) — normalized triage with match_status
3. **IndicatorDecision** (scorer layer, future) — "T2_BIS fired because confirmed match on us_trade_csl"

New models:
```python
class ScreeningMatch(BaseModel):
    entity_id: str              # OpenSanctions entity ID for link
    name: str                   # matched entity name
    score: float                # 0.0-1.0 from Yente
    score_basis: list[str]      # ["name_match"] vs ["name_match", "lei_code_match"]
    match_status: str           # "confirmed" | "review" (NOT "confidence" — it's a policy bucket)
    topics: list[str]           # ["sanction", "debarment", "export.control"]
    datasets: list[str]         # ["us_ofac_sdn", ...]

class ScreeningResult(BaseModel):
    matches: list[ScreeningMatch]
    confirmed_count: int        # matches above confirmed threshold
    review_count: int           # matches in review zone
    needs_human_review: bool    # any matches in review zone (workflow flag, not risk conclusion)
```

Key design decisions:
- **No `has_sanctions` / `has_pep` on ScreeningResult** — those are policy-adjacent, scorer owns them
- **`match_status` not `confidence`** — it's a policy bucket from thresholds, not source certainty
- **Thresholds in shared config** (entity_resolution.json), not embedded in resolver or scorer
- **`sanctions_hits` / `pep_hits` kept temporarily** as deprecated derived fields, removed when scorer is built
- **Add `screening: ScreeningResult | None` to EntityProfile**
- **Capture `features` from Yente response** for `score_basis` (shows what contributed to score)

Scorer logic (future phase):
```
confirmed + "sanction" topic     → T2_EXACT_MATCH (auto-fire)
confirmed + "debarment" topic    → T2_MDB (auto-fire)
confirmed + "export.control"     → T2_BIS (auto-fire)
confirmed + "pep" topic          → T1_PEP_HIT (auto-fire)
confirmed + interpol dataset     → T1_INTERPOL (auto-fire)
review + any topic               → flag for human review, don't auto-fire
```

**Files to change:**
- `srmf/tools/models.py` — add ScreeningMatch, ScreeningResult models
- `srmf/tools/yente.py` — capture `features` keys in YenteMatch for score_basis
- `srmf/tools/entity_resolver.py` — build ScreeningResult from YenteMatches, attach to EntityProfile
- `srmf/models.py` — add `screening: ScreeningResult | None` to EntityProfile
- `tests/test_yente.py` — assert score_basis captured
- `tests/test_entity_resolver.py` — test ScreeningResult construction, match_status classification
