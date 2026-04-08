---
phase: 16
reviewers: [codex]
reviewed_at: 2026-03-26T05:12:00Z
plans_reviewed: [16-01-PLAN.md, 16-02-PLAN.md, 16-03-PLAN.md, 16-04-PLAN.md, 16-05-PLAN.md]
---

# Cross-AI Code Review — Phase 16

## Codex Review

**1. Summary**
The Phase 16 design is directionally strong: the pipeline is cleaner, the new evidence models fit the existing tool envelope, and the single-page summarize flow now has a sensible acquire -> parse -> rank -> extract split. 1 high-severity issue and 3 medium-severity issues found that affect correctness.

**2. Strengths**
- The orchestration in summarize.py:93 is well factored. Acquisition, ranking, supplier-context lookup, embedding, and LLM extraction are separated cleanly instead of being mixed into one method.
- The new parser/ranker/model split is coherent. page_parser.py, evidence_ranker.py, and models.py give the summarize pipeline explicit intermediate data structures, which is a substantial improvement over opaque string handling.
- Backward compatibility was handled pragmatically. Mapping `relevant_links` back into deprecated `links` in summarize.py:414 avoids breaking older callers while still exposing richer structured output.
- The parser tests are useful and targeted. The new coverage around boilerplate removal, heading tracking, junk-link filtering, deduplication, markdown parsing, and oversized-section splitting is better than average for this kind of content-processing code.

**3. Concerns**
- `HIGH` The "lenient" LLM response parser still crashes on valid JSON that is not an object. `json.loads()` succeeds at summarize.py:363, but the code immediately assumes `parsed` has `.get()` at summarize.py:368. If the model returns `[]`, `"text"`, or any other JSON-valid non-object payload, the tool raises instead of degrading gracefully, which directly contradicts the D-28 goal.
- `HIGH` The page-cache reuse logic is unsafe because it keys only on normalized URL, while the same URL can be parsed through different pipelines. Cache lookup/reuse happens at summarize.py:215 and summarize.py:218, but batch mode routes the same URL through markdown-only processing at summarize.py:535. That means markdown-derived embeddings can later be reused against a different HTML-derived section list for the same URL, producing incorrect ranking or an index mismatch if counts differ.
- `MEDIUM` `scrape_batch()` does not actually perform per-URL fallback when the batch call partially succeeds. After parsing the batch response, it returns immediately; the individual fallback loop only runs if the entire batch request throws. That leaves URLs with `None` or thin content unretried, despite the function docstring promising "individual fallback."
- `MEDIUM` The HTML parser misses visible content that is not wrapped in its narrow text-tag allowlist. It skips non-tag descendants at page_parser.py:249 and only appends text for a small set of tags at page_parser.py:282. Pages that put meaningful body text directly in `div`/`section` containers can therefore yield zero sections and fall back unnecessarily, or be reported as "no usable content."
- `MEDIUM` `summarize_batch` still bypasses the new structure-aware HTML path entirely. It batch-scrapes markdown and sends it straight into `parse_markdown()` via `run_with_content()` at summarize.py:142. So the Phase 16 improvements are only consistently true for the single-URL tool, not for the batch tool exposed in the registry.

**4. Suggestions**
- Add a top-level `isinstance(parsed, dict)` guard in `_parse_extraction_response()`, and fall back to raw-text summary when the JSON shape is wrong.
- Make cache reuse content-aware. At minimum validate `source_format`, section count, and link count before reusing cached embeddings; better is to include a content hash in the cache key or payload.
- Fix `scrape_batch()` so partial failures retry per URL instead of returning early after the first batch parse.
- Expand HTML text extraction to handle block-level container text more robustly, or explicitly walk `NavigableString`s within the chosen content root.
- Decide whether `summarize_batch` is supposed to be Phase 16-capable. If yes, it needs an HTML-aware batch path; if no, document that limitation and keep its cache isolated from the HTML path.

**5. Risk Assessment**
Overall risk is `MEDIUM`. The branch is architecturally solid, but the current implementation has one real robustness bug in response parsing and one cache-correctness bug that can cross-contaminate markdown and HTML runs. The batch path also does not yet meet the full "structure-aware" promise.

---

## Consensus Summary

### Agreed Strengths
- Clean pipeline factoring (acquire -> parse -> rank -> extract)
- Explicit intermediate data structures via new Pydantic models
- Pragmatic backward compatibility approach

### Agreed Concerns
- HIGH: Lenient JSON parser crashes on non-dict JSON (arrays, strings)
- HIGH: Cache key collision between HTML and markdown paths for same URL
- MEDIUM: Batch tool does not use structure-aware HTML path (by design per D-30, but cache could cross-contaminate)

### Divergent Views
(Single reviewer — no divergent views to report)
