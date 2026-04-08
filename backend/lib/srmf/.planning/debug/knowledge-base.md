# GSD Debug Knowledge Base

Resolved debug sessions. Used by `gsd-debugger` to surface known-pattern hypotheses at the start of new investigations.

---

## false-entity-resolution — GLEIF tool accepts low-quality name matches
- **Date:** 2026-03-26
- **Error patterns:** false positive entity resolution, test corp power test, gleif similarity threshold, entity matching
- **Root cause:** GleifLookupTool returned found=True for any GLEIF API result regardless of name similarity quality. Config defined discard_below=90 but was only applied to OpenSanctions scores, not GLEIF name similarity. For "Test Corp" queried against GLEIF, the API returned "Power Test, Inc." (contains match on "Test"), similarity was 72 (below 90), but the tool returned found=True anyway, propagating the false match to entity_resolver and ultimately to the assessment store.
- **Fix:** Added best_match_score field to GleifLookupData to expose similarity scores. Modified gleif.py to enforce discard_below threshold after candidate ranking: if below threshold, return found=False with candidates preserved (for LLM review) and suggested_followup. Updated 9 existing tests to use exact entity names and added 3 new regression tests covering the "Test Corp" false positive case.
- **Files changed:** srmf/tools/gleif.py, srmf/tools/models.py, tests/test_gleif.py
---
