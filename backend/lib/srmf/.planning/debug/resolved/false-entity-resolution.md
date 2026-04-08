---
status: awaiting_human_verify
trigger: "'Test Corp' falsely resolves to 'Power Test, Inc.' in the identity agent's entity resolution pipeline."
created: 2026-03-26T00:00:00Z
updated: 2026-03-26T00:02:00Z
---

## Current Focus

hypothesis: CONFIRMED -- GLEIF tool has no minimum similarity threshold; returns found=True for ANY API result regardless of match quality
test: Fix implemented and verified -- 16 GLEIF tests pass, 811/813 full suite pass (2 pre-existing failures unrelated)
expecting: User verification that the fix resolves the false resolution in real workflow
next_action: Await user confirmation

## Symptoms

expected: "Test Corp" is a fake/test entity and should return NO match -- no entity resolution
actual: The identity agent resolves "Test Corp" to "Power Test, Inc." -- a false positive match
errors: No errors -- it silently produces a wrong match
reproduction: Run standard assess command: `srmf assess -n "Test Corp" -c US -s "Manufacturing"`
started: Always been wrong -- entity resolution has never correctly handled this case

## Eliminated

- hypothesis: The LLM identity agent makes a bad decision about which candidate to accept
  evidence: The false match happens BEFORE the LLM agent runs. entity_resolver.py (pre-compute) calls resolve_entity() which calls GleifLookupTool, and the tool returns found=True with "Power Test, Inc." as the best match. The LLM agent never gets a chance to reject it because the entity profile is already set in the store with legal_name="Power Test, Inc." and resolution_depth="lei".
  timestamp: 2026-03-26T00:00:30Z

- hypothesis: The config thresholds (confirmed: 99, needs_review: 95, discard_below: 90) are being applied but are too loose
  evidence: These thresholds are ONLY used by entity_resolver.py for OpenSanctions match classification. They are NEVER applied to GLEIF name similarity scores. The GLEIF tool itself has zero threshold checking.
  timestamp: 2026-03-26T00:00:40Z

## Evidence

- timestamp: 2026-03-26T00:00:10Z
  checked: GLEIF tool (srmf/tools/gleif.py) -- how it decides found=True
  found: At line 161-167, the tool returns found=False ONLY when all_records is empty (i.e., GLEIF API returned zero results). At line 213, it returns found=True for ANY non-empty result set. There is NO similarity score threshold check. The _name_similarity function (line 64-66) is used for RANKING candidates but never for FILTERING them.
  implication: Any GLEIF API result, no matter how poor the name match, will be accepted as a positive entity resolution.

- timestamp: 2026-03-26T00:00:20Z
  checked: Name similarity score between "Test Corp" and "Power Test, Inc."
  found: Using the tool's own _name_similarity function (fuzz.token_sort_ratio with legal form normalization), the score is 72. After normalization: "test corporation" vs "power test, incorporated" = 72. This is well below the config's discard_below threshold of 90.
  implication: The match quality is objectively poor (72/100), but the code has no mechanism to reject it.

- timestamp: 2026-03-26T00:00:25Z
  checked: GLEIF API filter behavior
  found: GLEIF API filter[entity.legalName] is a contains/prefix search, not exact match. "Test Corp" would match ANY entity containing "Test" -- hence "Power Test, Inc." appears in results.
  implication: The GLEIF API intentionally returns broad results; the client-side code is supposed to filter by quality, but doesn't.

- timestamp: 2026-03-26T00:00:30Z
  checked: entity_resolver.py (srmf/tools/entity_resolver.py) -- how GLEIF results are consumed
  found: At lines 139-152, resolve_entity() checks gleif_data.found (boolean) and if True, unconditionally sets profile.legal_name = gleif_data.legal_name and resolution_depth = "lei". No secondary quality check on the name similarity score.
  implication: The entity resolver trusts the GLEIF tool's found flag blindly.

- timestamp: 2026-03-26T00:00:35Z
  checked: entity_resolution.json config thresholds
  found: Config has "discard_below": 90 in the thresholds section. But this threshold is only referenced in entity_resolver.py lines 168-174 for OpenSanctions match classification. The GLEIF tool never reads config.thresholds at all.
  implication: The config already defines the correct threshold policy (90); it's just not enforced for GLEIF results.

- timestamp: 2026-03-26T00:00:45Z
  checked: GleifLookupData model (srmf/tools/models.py line 567-583)
  found: GleifLookupData has a found bool but NO similarity_score or match_quality field. The similarity score is computed during ranking but discarded -- never returned in the tool output.
  implication: Even if downstream code wanted to quality-check the match, it has no access to the similarity score.

- timestamp: 2026-03-26T00:00:50Z
  checked: pre_compute.py -- how entity profile gets persisted
  found: At line 189, pre_compute checks if resolution_result.profile.lei exists and if so, saves a gleif_lei finding with summary "LEI found: {lei} ({legal_name})". At line 185, it saves the entity profile unconditionally. There is no quality gate between resolve_entity() and profile persistence.
  implication: The false positive propagates directly from GLEIF tool -> entity_resolver -> pre_compute -> assessment store, with no quality check at any layer.

- timestamp: 2026-03-26T00:01:30Z
  checked: Fix implementation -- all tests pass
  found: 16/16 GLEIF tests pass (13 updated existing + 3 new regression tests). 811/813 full test suite pass (2 failures are pre-existing and unrelated: test_e2e_graph needs live services, test_package_install has missing httpx in clean venv).
  implication: Fix is correct and does not introduce regressions.

## Resolution

root_cause: GleifLookupTool (srmf/tools/gleif.py) returns found=True for ANY GLEIF API result, regardless of name similarity quality. The tool ranks candidates by similarity but never enforces a minimum threshold before declaring a match. The entity_resolution.json config defines discard_below=90 but this is only applied to OpenSanctions scores, not GLEIF name similarity. For "Test Corp" queried against GLEIF, the API returns "Power Test, Inc." (a contains match on "Test"), the tool computes similarity=72 (below 90) but returns found=True anyway, and the entity resolver then sets profile.legal_name="Power Test, Inc." with resolution_depth="lei".

fix: |
  Changes applied to 3 files:

  1. srmf/tools/models.py -- Added `best_match_score: int | None = None` field to GleifLookupData
     to expose the similarity score in tool output.

  2. srmf/tools/gleif.py -- Added similarity threshold enforcement after candidate ranking:
     - After extracting best_sim from ranked candidates, compares against config.thresholds.discard_below (90)
     - If below threshold: returns found=False with candidates still populated (for LLM review),
       suggested_followup explaining the rejection, and indicator_hints for absence-based scoring
     - If above threshold: proceeds normally with found=True and best_match_score set
     - Also passes best_match_score through to the found=True result path

  3. tests/test_gleif.py -- Updated existing tests and added 3 new regression tests:
     - Updated 9 existing tests to use exact entity names from fixtures (e.g., "BMW FINANCE" instead
       of "BMW") so their queries produce high-similarity matches above the threshold
     - Added test_gleif_rejects_low_similarity_match: verifies "Test Corp" -> "Power Test, Inc." is rejected
     - Added test_gleif_accepts_high_similarity_match: verifies exact match is accepted
     - Added test_gleif_low_similarity_preserves_candidates: verifies candidates are still available when rejected

verification: |
  - 16/16 GLEIF tests pass (all 13 existing updated + 3 new regression tests)
  - 21/21 entity resolver tests pass
  - 811/813 full test suite pass (2 pre-existing failures unrelated to this change)
  - Regression test directly reproduces the reported bug: "Test Corp" vs "Power Test, Inc." returns found=False

files_changed:
  - srmf/tools/gleif.py
  - srmf/tools/models.py
  - tests/test_gleif.py
