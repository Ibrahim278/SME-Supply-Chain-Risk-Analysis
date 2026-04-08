# Phase 16: Structure-aware Summarize Pipeline - Context

**Gathered:** 2026-03-26
**Status:** Ready for planning

<domain>
## Phase Boundary

Replace the naive long-page RAG path (paragraph_pack -> embed -> cosine top-k) in SummarizeTool with a structure-aware evidence extraction pipeline that:
1. Scrapes via `scrape_as_html` (new), falling back to markdown if HTML is unavailable or degraded
2. Parses HTML into structured SectionRecord/LinkRecord objects using BeautifulSoup4
3. Falls back to markdown heading-based section parsing when HTML fails
4. Ranks sections and links with a hybrid scorer (embedding + lexical + heading boost + entity context)
5. Sends a structured evidence bundle to the extraction LLM
6. Returns enriched output with evidence provenance, relevant links with context, answers, gaps, and confidence

Covers the entire `docs/SUMMARIZE_IMPROVEMENT.md` spec (all 13 internal phases) in a single roadmap phase. The planner will break this into ordered plans.

Agent prompt updates (adverse_media, identity agents) to consume the new output format are included in scope.

</domain>

<decisions>
## Implementation Decisions

### HTML Acquisition & Scrape Layer
- **D-01:** HTML-first via BrightData `scrape_as_html`, markdown fallback when HTML is unavailable or degraded. One MCP call per URL in the normal path.
- **D-02:** New `scrape_url_html()` function in `scrape.py`, parallel to existing `scrape_url()`. Calls `scrape_as_html`. Same domain tracking and circuit breaker. Existing markdown path untouched.
- **D-03:** New `scrape_html()` method on BrightData provider (`srmf/providers/brightdata.py`), parallel to existing `scrape()`. Calls `scrape_as_html` MCP tool. `NullBrightDataClient` gets matching method. Module-level `brightdata_scrape_html()` wrapper in `brightdata_mcp.py`.
- **D-04:** HTML fallback trigger: if HTML section parser produces 0 sections (empty after boilerplate removal), fall back to markdown path. Parser itself is the quality gate. Parsing is fast.

### Boilerplate Removal
- **D-05:** Combined approach: try main-content extraction first (`<main>`, `<article>`, `[role=main]`). If found, parse only within it. If not found, do tag-based removal (`<nav>`, `<header>`, `<footer>`, `<aside>`, cookie/banner/social/share/newsletter class patterns) on full document.
- **D-06:** Use BeautifulSoup4 with `html.parser` backend. Already in dependency tree via langchain ecosystem. Easy CSS selector API.

### Section Parsing
- **D-07:** Normalize heading boundaries: any heading tag (h1-h6) = section boundary. heading_path tracks nesting by actual level. No attempt to "fix" broken hierarchy (h1->h4->h2).
- **D-08:** Pages with no headings: treat entire main content as single section, or split on paragraph boundaries if content exceeds max section size (5k chars).
- **D-09:** Section text includes all text-bearing HTML elements: paragraphs, lists, tables (converted to pipe-delimited text), blockquotes, short pre/code blocks (<500 chars). Longer pre/code blocks excluded (likely source code). Tables are high-value for risk data (sanctions lists, board members, financials).
- **D-10:** Max section size: 5k chars. Oversized sections sub-split at paragraph boundaries while preserving heading metadata.
- **D-11:** PDF text flows through the markdown fallback parser. Picks up headings if present, falls back to paragraph boundaries if not.
- **D-12:** `paragraph_pack()` deleted entirely. Markdown section parser replaces it everywhere, including the batch tool's markdown path.

### Link Extraction
- **D-13:** Extract links from HTML DOM with context: href, anchor_text, surrounding_text, nearest_heading, heading_path, rel attributes, is_same_domain, source_section_id.
- **D-14:** Fallback: extract markdown links and infer nearby section/context from markdown path.
- **D-15:** Filter junk links: javascript:, empty anchors, mailto:, tel:, pure fragment links unless clearly useful, repeated nav/footer links.
- **D-16:** Vague anchor detection: hardcoded list of ~10-15 known vague phrases ("learn more", "click here", "read more", etc.). Full-match only — "Click here to view SEC filing" is NOT vague because it has substantive text beyond the phrase.
- **D-17:** Link deduplication: dedup by normalized href, keep the occurrence with the richest surrounding context (longest surrounding_text + most specific anchor).

### Ranking
- **D-18:** Full hybrid scoring from the start with hardcoded weights. All signals: embedding similarity, lexical overlap, heading boost, exact supplier name hits, country/sector hits, risk-keyword hits, boilerplate down-ranking.
- **D-19:** Separate ranking tracks for sections and links, then merge. Top N sections + top M links.
- **D-20:** Short content optimization: always parse into sections. Content <10k chars total: include ALL sections without running embedding/ranking. Long content: rank and select top-N/M.

### Input Contract
- **D-21:** Supplier context (name, country, sector) read from ToolDeps/RunContext, not added to SummarizeInput. Supplier identity is run-level context, not per-invocation data. Matches v2.0 provider pattern.

### Output Contract
- **D-22:** Extend SummarizeData in-place with optional new fields: `evidence_used`, `relevant_links`, `answers`, `gaps`, `extraction_confidence`. Existing `summary` field stays and is always populated.
- **D-23:** Deprecate `SummarizeData.links` field. New callers use `relevant_links` only. Agent prompts (adverse_media, identity) updated in Phase 16 to read `relevant_links`.
- **D-24:** `answers` dict: kept, LLM populates freely with natural sub-answer keys from extraction goal. Returns `{}` if nothing to break down.

### Extraction Prompt
- **D-25:** Structured markdown with section IDs for the evidence bundle. Sections as `## [S-03] Heading Path > Subheading` followed by text. Links as a reference table. LLM cites IDs in structured JSON response.
- **D-26:** Evidence budget: moderate — top 10 sections, top 15 links, max 5k chars per section. 50k LLM safety limit stays.
- **D-27:** Keep using `summarize_llm` (already configurable via `SUMMARIZE_LLM_MODEL` env var). No separate extraction model config.
- **D-28:** LLM parse failure: lenient parsing with defaults. Parse available fields, fill missing with defaults (empty lists, "low" confidence). `summary` is the only field where absence triggers raw text fallback. No retry on malformed JSON.

### Confidence Scoring
- **D-29:** LLM self-assessment with heuristic floor. LLM provides confidence in JSON output. Heuristic floor: <2 relevant sections caps at medium, 0 relevant sections forces low. Prevents hallucinated high-confidence from sparse pages.

### Batch Tool
- **D-30:** SummarizeBatchTool stays markdown-only. Uses the markdown fallback path of the new pipeline (markdown section parser, not paragraph_pack). Still gets improved section parsing and ranking, just misses HTML DOM features. Keeps batch MCP efficiency.

### Caching
- **D-31:** Full structured cache: cache section records + embeddings in page_cache to avoid re-parsing and re-embedding on repeat visits within a run.

### Module Structure
- **D-32:** Separate modules alongside summarize.py:
  - `srmf/tools/page_parser.py` — HTML and markdown parsing into SectionRecord/LinkRecord
  - `srmf/tools/evidence_ranker.py` — Hybrid scoring and evidence selection
  - `summarize.py` stays as the tool orchestrator (scrape -> parse -> rank -> extract via LLM)

### Settings
- **D-33:** Core pipeline params added to SrmfSettings: `evidence_max_sections` (10), `evidence_max_links` (15), `evidence_max_section_chars` (5000), `summarize_short_threshold` (10000). Remove unused `page_chunk_size` and `page_retrieval_top_k`.
- **D-34:** Ranking weights, boilerplate CSS selectors, vague anchor list: hardcoded constants. No runtime configurability for implementation details.

### Observability
- **D-35:** Standard logging (`logger.info()` for key metrics: source format, section count, link count; `logger.debug()` for ranking scores and details). No new typed EventSink events.

### Models
- **D-36:** SectionRecord, LinkRecord, RankedEvidence, PageMetadata models in `srmf/tools/models.py` following existing convention. All Pydantic models in one file.

### Testing
- **D-37:** Synthetic HTML/markdown fixtures for unit tests (heading parsing, link extraction, boilerplate removal, ranking). 2-3 trimmed real-page snippets (anonymized) for regression/integration tests.
- **D-38:** Update existing test_summarize.py in place: delete tests for removed functions (paragraph_pack), update for changed behavior, add new test functions. New test files: `test_page_parser.py`, `test_evidence_ranker.py`.

### Claude's Discretion
- Embedding task instruction prefixes (verify if qwen3-embedding-8b supports them via OpenRouter; add if supported, skip if not)
- Exact ranking weight values (embedding=0.4, lexical=0.2, heading=0.15, entity_match=0.15, boilerplate_penalty=0.1 as starting point)
- Exact boilerplate CSS selector patterns
- Exact vague anchor phrase list
- Section ID format (S-01, L-01 etc.)
- Link same-domain detection logic (compare against scraped page's domain)
- Table-to-text conversion format details
- LLM extraction system prompt exact wording
- Error message phrasing
- BeautifulSoup4 parser configuration details
- Cache serialization format for section records

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Summarize Pipeline Spec
- `docs/SUMMARIZE_IMPROVEMENT.md` — Full spec: 13 implementation phases, data models, acceptance criteria, constraints. THIS IS THE PRIMARY SPEC for Phase 16.

### Architecture & Patterns
- `docs/FRAMEWORK.md` — Scoring methodology, point tables, traffic-light bands. Relevant for understanding how evidence feeds scoring.
- `docs/DATA_REFERENCE.md` — External data source endpoints and formats.

### Existing Code (Phase 16 modifies or extends)
- `srmf/tools/summarize.py` — Current SummarizeTool and SummarizeBatchTool. The primary refactoring target.
- `srmf/tools/scrape.py` — Scrape layer: scrape_url(), scrape_batch(), clean_markdown(), pdf_fallback(). Add scrape_url_html().
- `srmf/tools/models.py` — SummarizeInput, SummarizeData, PageLink, SummarizeBatchInput/Data. Extend SummarizeData, add SectionRecord/LinkRecord/RankedEvidence/PageMetadata.
- `srmf/providers/brightdata.py` — BrightData provider: scrape(), scrape_batch(). Add scrape_html().
- `srmf/tools/brightdata_mcp.py` — Module-level BrightData functions. Add brightdata_scrape_html().
- `srmf/settings.py` — SrmfSettings dataclass. Add new evidence params, remove page_chunk_size/page_retrieval_top_k.
- `srmf/tools/deps.py` — ToolDeps dataclass. Supplier context read from here or RunContext.
- `srmf/llm.py` — cosine_similarity_top_k() and embedding helpers. Used by evidence_ranker.

### Agent Prompts (updated for new output)
- `srmf/conf/prompts.json` — Agent system prompts. adverse_media and identity agent prompts reference summarize output.
- `srmf/agents/adverse_media_agent.py` — Reads summarize tool output. Needs to consume relevant_links instead of links.
- `srmf/agents/identity_agent.py` — Reads summarize tool output. Needs to consume relevant_links instead of links.

### Prior Context
- `.planning/phases/05-web-intelligence/05-CONTEXT.md` — Phase 5 decisions on SummarizeTool design, BrightData integration, source trust tiering, and domain trust handling.

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `srmf/tools/scrape.py`: BrightData scraping with circuit breaker, domain failure tracking, PDF fallback, clean_markdown(). Extend with scrape_url_html().
- `srmf/llm.py::cosine_similarity_top_k()`: Cosine similarity computation for embedding retrieval. Used by evidence_ranker.
- `srmf/tools/base.py`: ToolBase ABC + ToolResult envelope + make_tool factory. SummarizeTool uses this.
- `srmf/providers/brightdata.py`: Full BrightData provider with MCP client, circuit breaker, tool map. Extend with scrape_html().
- `srmf/tools/deps.py::ToolDeps`: Frozen dataclass for DI. Already carries supplier_country, llm, embeddings.
- `srmf/utils.py::normalize_url()`: URL normalization for cache keys.

### Established Patterns
- Pydantic v2 with ConfigDict(extra="forbid") on all tool models
- Async-first: all tool methods are async def run()
- Generic envelope: ToolResult[O] wraps every tool return
- DI via constructor injection (ToolDeps)
- Domain failure tracking in scrape.py (_failed_domains set)
- @timed decorator for performance instrumentation on external calls

### Integration Points
- `srmf/tools/registry.py` — build_toolsets() instantiates SummarizeTool with deps. May need updates for new module imports.
- `srmf/settings.py` — Add new evidence params, remove old chunk params.
- `srmf/agents/adverse_media_agent.py` / `identity_agent.py` — Agent prompt sections referencing summarize output format.
- `srmf/conf/prompts.json` — System prompts that describe tool outputs to agents.

</code_context>

<specifics>
## Specific Ideas

- Batch tool stays markdown-only because BrightData MCP's `scrape_batch` tool only returns markdown — there's no HTML batch equivalent. Quality vs throughput tradeoff: single-URL for quality, batch for throughput.
- "Click here to view SEC filing" is NOT vague — full-match prevents false positives on anchors that contain vague phrases but have substantive text.
- Tables on risk pages (sanctions lists, board composition, financial summaries) are high-value evidence. Table-to-text conversion preserves structured data.
- The confidence heuristic floor catches LLM overconfidence on sparse pages — prevents "high confidence" when the page had barely any relevant content.

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope

</deferred>

---

*Phase: 16-structure-aware-summarize-pipeline*
*Context gathered: 2026-03-26*
