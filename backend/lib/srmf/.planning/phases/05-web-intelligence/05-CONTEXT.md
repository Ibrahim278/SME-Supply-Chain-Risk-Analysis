# Phase 5: Web Intelligence - Context

**Gathered:** 2026-03-16
**Status:** Ready for planning

<domain>
## Phase Boundary

The system can search the web for risk-relevant information about an entity, scrape and summarize pages (including PDFs), and route queries to country-specific sources with trust tiering. Covers WEBX-01 through WEBX-05.

</domain>

<decisions>
## Implementation Decisions

### SummarizeTool Design
- **Renamed from SummarizePageTool** → `SummarizeTool` in `srmf/tools/summarize.py` (format-agnostic, handles any URL content including PDFs). LangGraph tool name becomes `summarize` (not `summarize_page`).
- Models renamed: `SummarizeInput`, `SummarizeData` (dropping "Page")
- **Hybrid approach**: ≤10k chars send full content to LLM, >10k chars chunk + embed via OpenRouter + cosine retrieve top-k + LLM summarize
- **OpenRouter embeddings**: configurable via `EMBEDDING_MODEL` env var (default `qwen/qwen3-embedding-8b`), setup in `srmf/llm.py` alongside `get_llm()`
- **Custom paragraph packer** for chunking: split on `\n\n`, pack to ~1000 chars, sentence-split only oversized paragraphs. No LangChain text splitter.
- **Per-run page cache only**: stored in DataStore via `persist("page_cache", url_key, ...)`, in-memory per assessment run, no disk persistence
- **Minimal URL normalization** for cache key: lowercase hostname, strip fragment (#), keep query params
- **LLM picks relevant links**: summarization LLM returns structured JSON `{"summary": "...", "links": [{"url": "...", "anchor_text": "..."}]}` — tool parses with Pydantic. Agent gets only LLM-selected actionable links, not all page links.
- **Tier number + label** on output: `source_tier` (int) + `source_tier_label` (str, e.g., "Structured Web")
- **ok=True + explicit message** when no relevant content found — message goes in `data.summary` field (e.g., "No risk-relevant content found on this page"). ToolResult has no separate message field; `data` is always a `SummarizeData` instance when ok=True.
- **ok=False with error** for scrape failures (BrightData down, captcha, circuit breaker). Failed source tracking: include `failed_sources: list[str]` field on `SummarizeData` (same pattern as `ScreenEntityData.failed_sources` — tools return failed sources in output, agent/graph collects into `metadata["failed_sources"]`).
- **Min content threshold**: <100 chars after scrape → skip LLM, return ok=True with `data.summary = "Page had no usable content"`
- **PDF fallback**: BrightData scrape first; if content < threshold AND URL looks like PDF, download via httpx + extract text with pypdf (lightweight, pure Python — chosen over pdfplumber)
- **extraction_goal boundary**: agent provides pure search intent (what to look for). LLM formatting/output instructions are hardcoded internally in the tool. Agent never controls output format.
- **Constructor injection via ToolDeps**: takes DataStore + LLM + Embeddings (not singletons). LLM and embeddings added to ToolDeps dataclass.
- **Domain extraction**: `urllib.parse.urlparse(url).hostname` → pass to `SourceTrustCatalog.domain_tier()`. Use input URL (accept redirect gap).

### BrightData Search Tool
- **Structured JSON output** (verified via live MCP call): `{"organic": [{"link", "title", "description"}], "current_page": int}`
- **Refactor `brightdata_search()`** in `brightdata_mcp.py` to return structured dict (not string). No existing callers — safe to change.
- **SearchHit model fields**: `title`, `url` (mapped from `link`), `description` (not `snippet` — match BrightData's field names). Add `source_domain`, `source_tier`, `source_tier_label` for trust tagging.
- **Configurable max pages**: optional `max_pages` param (default 1) for pagination support
- **Expose geo_location**: optional 2-letter country code on `BrightdataSearchInput` — agent decides based on context
- **Expose engine choice**: google/bing/yandex on input — useful for region-specific searches (yandex for Russian/Central Asian suppliers)
- **DataStore dependency**: added (reversed earlier decision) — needed for `SourceTrustCatalog.domain_tier()` to tag search results with trust tiers
- **ok=True with empty list** for no results — absence of results is valid
- **Batch search tool**: `BrightdataBatchSearchTool` using MCP `search_engine_batch` (up to 10 queries). Same DataStore dependency for tier tagging. Needs new models: `BrightdataBatchSearchInput`, `BrightdataBatchSearchData`.
- **Batch scrape support**: add `brightdata_scrape_batch()` to `brightdata_mcp.py` using MCP `scrape_batch` (up to 10 URLs)
- **SummarizeTool handles failure tracking**: search tool doesn't track `session.failed_sources` — SummarizeTool catches MCP failures on scrape and tracks `web_evidence`

### Source Catalog Routing
- **Separate sections**: output has `global_sources` and `country_sources` (not merged into one list)
- **Raw URL templates**: return URLs with `{supplier_name}` placeholders — agent fills them in
- **Tiers resolved in tool**: each SourceEntry gets resolved trust tier via `SourceTrustCatalog.source_tier()`
- **Discovery + lookup modes**: empty category → list available categories with source counts. Category provided → free-text match against known categories. Unknown category → ok=True, empty results. Never fail on bad input.
- **Tips + certifications included**: return `general_tips` and `certifications` when available for the country
- **Structured output model**: `SourceCatalogData` updated with typed fields: `global_sources: list[SourceEntry]`, `country_sources: list[SourceEntry]`, `general_tips: str | None = None`, `certifications: list[str] | None = None`, `available_categories: list[CategoryInfo] | None = None` (where `CategoryInfo` has `category: str, source_count: int`)
- **Country input**: ISO-2 country code (consistent with all Phase 4 tools). Tool uppercases internally. Unknown/malformed codes → ok=True, empty results.
- **Data access**: via `DataStore.source_trust_catalog()` (lazy-loaded, cached)
- **Extend SourceTrustCatalog**: add catalog browsing methods (`global_sources(category)`, `country_sources(country, category)`, `available_categories(country)`)
- **Extend SourceEntry model**: add `notes` (str|None), `tool` (str|None), `search_pattern` (str|None), `coverage` (dict|None) to match source_catalog.json
- **Optional sector filter**: `SourceCatalogInput` gets optional `sector` field for sector-specific categories (e.g., BD's `apparel_sector`)

### Domain Trust Tiering
- **Both search and summarize tagged**: SearchHit and SummarizeData both include `source_domain`, `source_tier`, `source_tier_label`
- **Flag tier 4 but don't cap**: SummarizeTool returns tier=4 with label "Unstructured Web" — scoring engine applies `entity_multiplier` (0.5x) downstream
- **Use input URL for tier**: accept redirect gap — most risk-relevant URLs are direct links, not shorteners
- **Agent passes source_tier in findings**: explicit chain: URL → domain_tier() → tool output → agent → save_finding → scoring engine. No re-resolution.
- **Extract hostname first**: `urlparse(url).hostname` → `domain_tier()`. domain_tier() handles www. stripping and suffix matching.

### Cross-Cutting
- **ToolDeps extension**: add `llm: BaseChatModel | None = None` and `embeddings: Embeddings | None = None` as optional fields to ToolDeps dataclass. Existing tools ignore them. Only SummarizeTool uses them. Minimal disruption to existing tool instantiation. If `deps.llm` is None, `build_toolsets()` still constructs SummarizeTool — it handles None gracefully by skipping the LLM summarization step (returns raw scraped content or an error). This allows CLI to optionally skip embeddings for lightweight runs.
- **New dependencies**: numpy (cosine similarity) + pypdf (PDF fallback, lightweight pure Python). Add to requirements.txt.
- **Batch search output**: list of per-query results `[{query: str, results: list[SearchHit]}]`. Agent knows which results came from which query.
- **Batch summarize tool**: separate `SummarizeBatchTool` that takes list of URLs + extraction_goal. Internally uses `scrape_batch` (one MCP call), then processes each through chunk/embed/summarize pipeline. Returns list of SummarizeData.
- **Testing strategy**: unit tests mock brightdata_search/scrape, LLM.ainvoke, embeddings.embed_query. Integration tests (marked @pytest.mark.integration) hit live BrightData + OpenRouter. Integration tests are mandatory — same pattern as Phases 2-4.

### Claude's Discretion
- Exact LLM system prompt wording for summarization
- Cosine similarity implementation details (numpy array storage format)
- Safety char limit on LLM input
- Error message phrasing across tools
- Exact free-text category matching algorithm for source catalog
- pypdf page extraction implementation details
- Batch scrape concurrency/ordering
- Registry import paths and tool registration into `toolsets.research`
- Exact constructor signatures (follow existing ToolBase patterns)
- Batch model per-item error handling (`SummarizeBatchInput/Data` design)
- Pagination cursor mechanics for multi-page search
- PDF extracted text normalization before summarization pipeline
- Tier label resolution method (use existing `trust_tier_config(tier)["label"]`)

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Web Intelligence Tools
- `docs/plan/phase-3-research-tools.md` §Task 21-22 — Old plan for BrightData tools, summarize_page design (vector retrieval flow, embedding setup, page cache, chunking), source_catalog implementation
- `docs/DATA_REFERENCE.md` — External data source endpoints and formats (for source_catalog routing)
- `docs/FRAMEWORK.md` §5 — Red-flag triggers that may fire on web evidence (forced labor allegations, sanctions evasion)

### Configuration
- `srmf/conf/source_catalog.json` — Source registry, trust tiers (4 levels), domain-to-tier mapping (~40 domains), country playbooks, global/country source categories
- `srmf/conf/risk_framework.json` → `interpretation_rules` — How web evidence findings feed into scoring indicators

### Existing Code (Phase 5 builds on)
- `srmf/tools/brightdata_mcp.py` — BrightData MCP client with `brightdata_search()`, `brightdata_scrape()`, circuit breaker, singleton pattern. Refactor `brightdata_search()` return type.
- `srmf/tools/brightdata.py` — BrightdataSearchTool stub (implement), SummarizePageTool stub (move to summarize.py and rename)
- `srmf/tools/source_catalog.py` — SourceCatalogTool stub (implement)
- `srmf/tools/models.py` — SearchHit, PageLink, SourceEntry, BrightdataSearchInput/Data, SummarizePageInput/Data, SourceCatalogInput/Data (rename and extend)
- `srmf/store/base.py` — DataStore ABC, SourceTrustCatalog with domain_tier()/source_tier() (extend with catalog browsing)
- `srmf/tools/deps.py` — ToolDeps dataclass (extend with LLM + embeddings)
- `srmf/tools/registry.py` — build_toolsets() factory (update for new ToolDeps fields)
- `srmf/llm.py` — get_llm() singleton (add get_embeddings() + cosine_similarity_top_k())
- `srmf/config.py` — Add EMBEDDING_MODEL, PAGE_CHUNK_SIZE, PAGE_RETRIEVAL_TOP_K config values

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `srmf/tools/brightdata_mcp.py`: Full BrightData MCP client with singleton, circuit breaker, captcha detection — extend with `brightdata_search_batch()` and `brightdata_scrape_batch()`
- `srmf/store/base.py::SourceTrustCatalog`: domain_tier() with longest-suffix-match, source_tier(), entity_multiplier() — extend with catalog browsing methods
- `srmf/tools/base.py`: ToolBase ABC + ToolResult envelope + make_tool factory — all new tools use this
- `srmf/llm.py::get_llm()`: LLM singleton via OpenRouter — add get_embeddings() here
- `srmf/tools/deps.py::ToolDeps`: frozen dataclass for DI — extend with llm + embeddings fields
- `srmf/entity.py`: pycountry helpers for country code conversion

### Established Patterns
- Pydantic v2 with ConfigDict(extra="forbid") on all models
- Async-first: all tool methods are async def run()
- Generic envelope: ToolResult[O] wraps every tool return
- DI via constructor injection (DataStore, httpx.AsyncClient)
- session.failed_sources tracking for confidence grading
- Module-level cache with lru_cache for config loading
- thefuzz for fuzzy matching (token_sort_ratio)

### Integration Points
- `srmf/tools/models.py` — Rename SummarizePageInput/Data → SummarizeInput/Data, rename SearchHit.snippet → description, add trust tier fields
- `srmf/tools/deps.py` — Add llm + embeddings to ToolDeps
- `srmf/tools/registry.py` — Update build_toolsets() for new ToolDeps, register new batch tools
- `srmf/store/base.py` — Extend SourceTrustCatalog with catalog browsing
- `srmf/llm.py` — Add get_embeddings() and cosine_similarity_top_k()
- `srmf/config.py` — Add EMBEDDING_MODEL, PAGE_CHUNK_SIZE, PAGE_RETRIEVAL_TOP_K
- `requirements.txt` — Add numpy, pypdf

</code_context>

<specifics>
## Specific Ideas

- "why cant the summarize llm extract the relevant links?" — LLM picks links, not regex extraction + dump. Agent gets only actionable links.
- "why is it called summarize page tool? why cant it just be summarize tool?" — Renamed to SummarizeTool, format-agnostic (handles pages, PDFs, any URL content)
- "did you verify that it returns raw text?" — Live MCP call confirmed BrightData search returns structured JSON with organic results, not raw text
- "is there bulk search?" — Discovered search_engine_batch (up to 10 queries) and scrape_batch (up to 10 URLs) MCP tools
- "you are an agent. so what would you prefer?" — Source catalog designed with agent-first UX: discovery mode for exploration, lookup mode for specific queries
- "use what brightdata returns" — SearchHit fields match BrightData's naming (description not snippet, url mapped from link)

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope

</deferred>

---

*Phase: 05-web-intelligence*
*Context gathered: 2026-03-16*
