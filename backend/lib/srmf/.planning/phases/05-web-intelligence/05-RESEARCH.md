# Phase 5: Web Intelligence - Research

**Researched:** 2026-03-17
**Domain:** BrightData MCP integration, LLM-based content summarization, vector retrieval, source trust tiering
**Confidence:** HIGH

## Summary

Phase 5 implements four tools: BrightdataSearchTool (single + batch), SummarizeTool (single + batch), and SourceCatalogTool. The primary technical challenges are: (1) refactoring `brightdata_search()` in `brightdata_mcp.py` from returning raw strings to structured dicts, (2) implementing a hybrid summarization pipeline with chunking, embedding via OpenRouter, cosine retrieval, and LLM extraction, (3) extending SourceTrustCatalog with catalog browsing methods, and (4) adding batch variants using BrightData MCP's `search_engine_batch` and `scrape_batch` tools.

The existing codebase provides strong foundations: `brightdata_mcp.py` already handles MCP connection, circuit breaker, captcha detection, and output normalization. The `SourceTrustCatalog` class already implements `domain_tier()` with longest-suffix-match. All tool stubs exist. The ToolDeps dataclass needs extension for LLM + embeddings injection. Two new pip dependencies (numpy, pypdf) are required.

**Primary recommendation:** Build incrementally -- first extend infrastructure (ToolDeps, config, llm.py, models), then implement tools bottom-up (source_catalog, search, summarize), then add batch variants last.

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions
- SummarizeTool (not SummarizePageTool) in `srmf/tools/summarize.py`, LangGraph tool name `summarize`
- Models: SummarizeInput, SummarizeData (dropping "Page")
- Hybrid approach: <=10k chars full content to LLM, >10k chars chunk + embed via OpenRouter + cosine retrieve top-k + LLM summarize
- OpenRouter embeddings: configurable via EMBEDDING_MODEL env var (default qwen/qwen3-embedding-8b), setup in srmf/llm.py alongside get_llm()
- Custom paragraph packer for chunking: split on \n\n, pack to ~1000 chars, sentence-split only oversized paragraphs. No LangChain text splitter.
- Per-run page cache only: stored in DataStore via persist("page_cache", url_key, ...), in-memory per assessment run, no disk persistence
- Minimal URL normalization for cache key: lowercase hostname, strip fragment (#), keep query params
- LLM picks relevant links: summarization LLM returns structured JSON {"summary": "...", "links": [{"url": "...", "anchor_text": "..."}]} -- tool parses with Pydantic
- Tier number + label on output: source_tier (int) + source_tier_label (str)
- ok=True + explicit message when no relevant content found -- message in data.summary field
- ok=False with error for scrape failures (BrightData down, captcha, circuit breaker)
- failed_sources: list[str] field on SummarizeData (same pattern as ScreenEntityData.failed_sources)
- Min content threshold: <100 chars after scrape -> skip LLM, return ok=True with data.summary = "Page had no usable content"
- PDF fallback: BrightData scrape first; if content < threshold AND URL looks like PDF, download via httpx + extract text with pypdf
- extraction_goal boundary: agent provides pure search intent. LLM formatting/output instructions hardcoded internally.
- Constructor injection via ToolDeps: takes DataStore + LLM + Embeddings (not singletons)
- Domain extraction: urllib.parse.urlparse(url).hostname -> pass to SourceTrustCatalog.domain_tier(). Use input URL (accept redirect gap).
- BrightData search: structured JSON output confirmed ({"organic": [{"link", "title", "description"}], "current_page": int})
- Refactor brightdata_search() in brightdata_mcp.py to return structured dict (not string)
- SearchHit model fields: title, url (mapped from link), description (not snippet). Add source_domain, source_tier, source_tier_label.
- Configurable max_pages param (default 1) for pagination support
- Expose geo_location and engine choice on BrightdataSearchInput
- DataStore dependency on search tool for tier tagging
- ok=True with empty list for no results
- Batch search tool: BrightdataBatchSearchTool using MCP search_engine_batch (up to 10 queries)
- Batch scrape support: add brightdata_scrape_batch() to brightdata_mcp.py using MCP scrape_batch (up to 10 URLs)
- SummarizeBatchTool: separate tool that takes list of URLs + extraction_goal
- Source catalog: separate global_sources and country_sources sections
- Raw URL templates with {supplier_name} placeholders
- Tiers resolved in tool via SourceTrustCatalog.source_tier()
- Discovery + lookup modes: empty category -> list available categories. Category provided -> free-text match. Unknown category -> ok=True, empty results.
- Tips + certifications included in output
- Structured output model: SourceCatalogData with typed fields
- Country input: ISO-2 country code. Tool uppercases internally.
- Data access: via DataStore.source_trust_catalog() (lazy-loaded, cached)
- Extend SourceTrustCatalog: add catalog browsing methods
- Extend SourceEntry model: add notes, tool, search_pattern, coverage fields
- Optional sector filter on SourceCatalogInput
- Both search and summarize tagged with source_domain, source_tier, source_tier_label
- Flag tier 4 but don't cap -- SummarizeTool returns tier=4 with label "Unstructured Web"
- ToolDeps extension: add llm (BaseChatModel | None) and embeddings (Embeddings | None) as optional fields. Existing tools ignore them.
- New dependencies: numpy + pypdf. Add to requirements.txt.
- Testing strategy: unit tests mock brightdata_search/scrape, LLM.ainvoke, embeddings.embed_query. Integration tests marked @pytest.mark.integration.

### Claude's Discretion
- Exact LLM system prompt wording for summarization
- Cosine similarity implementation details (numpy array storage format)
- Safety char limit on LLM input
- Error message phrasing across tools
- Exact free-text category matching algorithm for source catalog
- pypdf page extraction implementation details
- Batch scrape concurrency/ordering
- Registry import paths and tool registration into toolsets.research
- Exact constructor signatures (follow existing ToolBase patterns)
- Batch model per-item error handling (SummarizeBatchInput/Data design)
- Pagination cursor mechanics for multi-page search
- PDF extracted text normalization before summarization pipeline
- Tier label resolution method (use existing trust_tier_config(tier)["label"])

### Deferred Ideas (OUT OF SCOPE)
None -- discussion stayed within phase scope
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| WEBX-01 | BrightData search returns ranked results for a query | Refactor brightdata_search() to return structured dict, implement BrightdataSearchTool.run() with SearchHit parsing, tier tagging, geo_location/engine support |
| WEBX-02 | BrightData scrape extracts page content as markdown | Already implemented in brightdata_mcp.py (brightdata_scrape). Add brightdata_scrape_batch() for batch variant. PDF fallback via httpx + pypdf. |
| WEBX-03 | summarize_page extracts risk-relevant evidence from scraped pages via LLM | SummarizeTool with hybrid short/long page handling, paragraph packer chunking, OpenRouter embeddings, cosine retrieval, LLM structured JSON extraction |
| WEBX-04 | Source catalog lookup routes to country-specific data sources | SourceCatalogTool with discovery/lookup modes, SourceTrustCatalog catalog browsing extension, free-text category matching |
| WEBX-05 | Web evidence tiered by domain trust from source_catalog.json | domain_tier() already in SourceTrustCatalog, SearchHit and SummarizeData get source_domain + source_tier + source_tier_label fields |
</phase_requirements>

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| langchain-openai | 1.1.11 | OpenAIEmbeddings for vector retrieval | Already installed, provides embeddings via OpenRouter with OpenAI-compatible API |
| numpy | latest | Cosine similarity computation for chunk retrieval | Standard for numerical operations, no heavier alternatives needed |
| pypdf | latest | PDF text extraction fallback when BrightData scrape returns thin content | Lightweight pure-Python PDF reader, no C dependencies |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| langchain-mcp-adapters | 0.2.1+ | BrightData MCP client (already in use) | All BrightData operations |
| thefuzz | 0.20+ | Free-text category matching in source catalog | When matching user category input to known categories |
| pydantic | 2.0+ | All model definitions (already in use) | Input/output models for all tools |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| numpy cosine | scipy.spatial.distance | scipy is much heavier; numpy is sufficient for simple cosine |
| pypdf | pdfplumber | pdfplumber has better table extraction but heavier dependencies; pypdf is pure Python and sufficient for text extraction |
| Custom paragraph packer | LangChain RecursiveCharacterTextSplitter | Decision locked: custom packer for precise control over paragraph boundaries |

**Installation:**
```bash
.venv/bin/pip install numpy pypdf
```

**Version verification:** numpy and pypdf are not yet installed. They should be added to `requirements.txt` at their current versions upon install. All other dependencies are already in the venv.

## Architecture Patterns

### Recommended Project Structure
```
srmf/tools/
    brightdata_mcp.py      # MODIFY: refactor brightdata_search() return type, add batch functions
    brightdata.py           # MODIFY: implement BrightdataSearchTool, add BrightdataBatchSearchTool
    summarize.py            # CREATE: SummarizeTool + SummarizeBatchTool (moved from brightdata.py)
    source_catalog.py       # MODIFY: implement SourceCatalogTool
    models.py               # MODIFY: rename/extend models, add batch models
    deps.py                 # MODIFY: add llm + embeddings fields to ToolDeps
    registry.py             # MODIFY: update build_toolsets() for new ToolDeps fields, register new tools
    base.py                 # UNCHANGED
srmf/
    llm.py                  # MODIFY: add get_embeddings() + cosine_similarity_top_k()
    config.py               # ALREADY DONE: EMBEDDING_MODEL, PAGE_CHUNK_SIZE, PAGE_RETRIEVAL_TOP_K already present
    store/base.py           # MODIFY: extend SourceTrustCatalog with catalog browsing methods
tests/
    test_brightdata_search.py    # CREATE: BrightdataSearchTool unit tests
    test_summarize.py            # CREATE: SummarizeTool unit tests
    test_source_catalog.py       # CREATE: SourceCatalogTool unit tests
    test_batch_tools.py          # CREATE: batch tool unit tests
```

### Pattern 1: Tool with ToolDeps Injection
**What:** Tools receive dependencies through ToolDeps dataclass, not singletons
**When to use:** Tools that need LLM, embeddings, or DataStore access
**Example:**
```python
# SummarizeTool receives all deps via ToolDeps (constructor injection)
class SummarizeTool(ToolBase[SummarizeInput, SummarizeData]):
    input_model = SummarizeInput
    source_id = "web"
    name = "summarize"
    description = "Scrape and summarize a URL. extraction_goal describes WHAT to look for."

    def __init__(self, deps: ToolDeps) -> None:
        self._store = deps.store
        self._llm = deps.llm          # BaseChatModel | None
        self._embeddings = deps.embeddings  # Embeddings | None
```

### Pattern 2: Hybrid Short/Long Content Path
**What:** Content under threshold (10k chars) goes directly to LLM; longer content uses chunk + embed + retrieve + LLM
**When to use:** SummarizeTool -- avoids unnecessary embedding costs for short pages
**Example:**
```python
if len(content) <= 10_000:
    # Short path: send full content to LLM
    result = await self._llm_summarize(content, extraction_goal)
else:
    # Long path: chunk -> embed -> cosine retrieve top-k -> LLM
    chunks = paragraph_pack(content, target_size=PAGE_CHUNK_SIZE)
    chunk_embeddings = await self._embed_chunks(chunks)
    relevant = self._retrieve_top_k(chunks, chunk_embeddings, extraction_goal)
    result = await self._llm_summarize(relevant, extraction_goal)
```

### Pattern 3: Structured LLM Output with Pydantic Parsing
**What:** LLM returns JSON, tool parses with Pydantic model
**When to use:** SummarizeTool -- LLM returns {"summary": "...", "links": [...]}
**Example:**
```python
class LlmSummarizeResponse(BaseModel):
    summary: str
    links: list[PageLink] = []

# In summarize method:
raw_response = await llm.ainvoke([system_msg, user_msg])
parsed = LlmSummarizeResponse.model_validate_json(raw_response.content)
```

### Pattern 4: BrightData Search Structured Return
**What:** Refactored brightdata_search() returns parsed dict instead of raw string
**When to use:** BrightdataSearchTool needs structured access to organic results
**Example:**
```python
# brightdata_mcp.py -- refactored
async def brightdata_search(...) -> dict:
    # ... MCP call ...
    content = _normalize_tool_output(raw)
    return json.loads(content)  # {"organic": [...], "current_page": int}
```

### Pattern 5: Page Cache via DataStore.persist()
**What:** Cache scraped + chunked + embedded page data in DataStore for re-use within a run
**When to use:** When same URL is summarized with different extraction_goals
**Example:**
```python
# Cache key: normalized URL
url_key = _normalize_url(url)
cached = self._store.fetch("page_cache", url_key)
if cached:
    chunks, embeddings = cached["chunks"], cached["embeddings"]
else:
    content = await brightdata_scrape(url)
    chunks = paragraph_pack(content, target_size=PAGE_CHUNK_SIZE)
    embeddings = await self._embed_chunks(chunks)
    self._store.persist("page_cache", url_key, {
        "chunks": chunks,
        "embeddings": embeddings,
        "raw_content": content,
    })
```

### Anti-Patterns to Avoid
- **Calling get_llm()/get_embeddings() singletons inside tools**: Use ToolDeps injection. Singletons make testing hard and create hidden coupling.
- **Embedding extraction_goal with formatting instructions**: extraction_goal must be pure search intent. LLM instructions are hardcoded in the system prompt, separate from the embedding query.
- **Using operator.add on state lists**: Forbidden per CLAUDE.md. Use overwrite semantics.
- **Downloading data at runtime**: Forbidden per CLAUDE.md. Use existing curated data files.
- **Returning ok=False for "no results"**: No results is a valid outcome. Use ok=True with empty data.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Embeddings API | Custom HTTP POST to OpenRouter | `OpenAIEmbeddings` from langchain-openai | Handles batching, retries, rate limits automatically |
| PDF text extraction | Manual PDF parsing | pypdf `PdfReader` | PDF is a complex format with font encoding, CMap tables, etc. |
| MCP protocol | Custom WebSocket/HTTP client | langchain-mcp-adapters `MultiServerMCPClient` | Already working in brightdata_mcp.py, handles protocol details |
| Text chunking (LangChain splitter) | N/A | Custom paragraph packer | Decision locked: custom packer gives precise paragraph boundary control |

**Key insight:** The embeddings and MCP layers are already handled by established libraries in the project. The only custom logic needed is the paragraph packer (locked decision) and cosine similarity (trivial with numpy).

## Common Pitfalls

### Pitfall 1: OpenAIEmbeddings with Non-OpenAI Models
**What goes wrong:** `tiktoken_enabled=True` (default) causes crash because tiktoken doesn't have encoding for `qwen/qwen3-embedding-8b`
**Why it happens:** OpenAIEmbeddings assumes OpenAI model names for token counting
**How to avoid:** Set `tiktoken_enabled=False` and `check_embedding_ctx_length=False` when constructing OpenAIEmbeddings for OpenRouter non-OpenAI models
**Warning signs:** `KeyError` or `ValueError` mentioning tiktoken encoding names
**Verified:** Tested locally -- instantiation succeeds with both flags disabled

### Pitfall 2: brightdata_search() Return Type Change Breaking Callers
**What goes wrong:** Changing brightdata_search() from `str` to `dict` could break existing callers
**Why it happens:** Existing code (if any) may expect string output
**How to avoid:** CONTEXT.md confirms "No existing callers -- safe to change." Verify with grep before modifying.
**Warning signs:** Tests failing with "expected str, got dict"

### Pitfall 3: JSON Parse Failure on BrightData Search Response
**What goes wrong:** BrightData may return non-JSON content (error messages, rate limit pages)
**Why it happens:** MCP tool errors may not always be caught before normalization
**How to avoid:** Wrap json.loads() in try/except, treat parse failure as BrightDataError
**Warning signs:** JSONDecodeError in brightdata_search()

### Pitfall 4: LLM Returning Non-JSON for Structured Output
**What goes wrong:** LLM may not always return valid JSON despite system prompt instructions
**Why it happens:** LLMs are probabilistic; especially with long or confusing input content
**How to avoid:** Use try/except around JSON parse, fall back to raw text as summary with empty links list. Consider adding "RESPOND IN JSON ONLY" instruction.
**Warning signs:** ValidationError from Pydantic on LLM response

### Pitfall 5: Numpy Not Installed at Test Time
**What goes wrong:** Import errors in summarize.py when numpy isn't installed
**Why it happens:** numpy isn't in current requirements.txt
**How to avoid:** Add numpy and pypdf to requirements.txt BEFORE implementing tools
**Warning signs:** ModuleNotFoundError: No module named 'numpy'

### Pitfall 6: Page Cache Storing Numpy Arrays in DataStore
**What goes wrong:** FileDataStore.persist() stores objects in a Python dict. Numpy arrays serialize fine in-memory but could cause issues if persist() ever changes to JSON serialization.
**Why it happens:** DataStore.persist() is a simple dict store currently
**How to avoid:** Store embeddings as numpy arrays (they stay in-memory per FileDataStore). If serialization is ever needed, convert to list first. For now the in-memory dict is fine.
**Warning signs:** TypeError about numpy array serialization

### Pitfall 7: ToolDeps Frozen Dataclass Extension
**What goes wrong:** Adding fields to a frozen dataclass may break existing callers that don't pass the new fields
**Why it happens:** ToolDeps is `@dataclass(frozen=True)` -- all fields must be passed at construction time unless they have defaults
**How to avoid:** New fields MUST have `None` defaults: `llm: BaseChatModel | None = None`, `embeddings: Embeddings | None = None`
**Warning signs:** TypeError about missing required arguments in build_toolsets() or tests

### Pitfall 8: SummarizePageTool Import in registry.py
**What goes wrong:** registry.py currently imports `SummarizePageTool` from `srmf.tools.brightdata`. After renaming to `SummarizeTool` in `srmf/tools/summarize.py`, the old import breaks.
**Why it happens:** Tool is being moved and renamed
**How to avoid:** Update the import in registry.py to `from srmf.tools.summarize import SummarizeTool`. Also remove the old stub from brightdata.py.
**Warning signs:** ImportError on module load

## Code Examples

Verified patterns from the existing codebase:

### OpenAIEmbeddings Construction for OpenRouter
```python
# Source: Local verification + langchain-openai 1.1.11 model_fields inspection
from langchain_openai import OpenAIEmbeddings
from srmf import config

def create_embeddings() -> OpenAIEmbeddings:
    return OpenAIEmbeddings(
        model=config.EMBEDDING_MODEL,        # "qwen/qwen3-embedding-8b"
        openai_api_base=config.OPENROUTER_BASE_URL,
        openai_api_key=config.OPENROUTER_API_KEY,
        # CRITICAL: disable tiktoken for non-OpenAI models
        tiktoken_enabled=False,
        check_embedding_ctx_length=False,
    )
```

### Cosine Similarity with Numpy
```python
# Source: Old plan phase-3-research-tools.md Task 22
import numpy as np

def cosine_similarity_top_k(
    query_embedding: np.ndarray,
    chunk_embeddings: np.ndarray,
    k: int,
) -> list[int]:
    """Return indices of top-k most similar chunks."""
    # Normalize to avoid division issues
    norms = np.linalg.norm(chunk_embeddings, axis=1) * np.linalg.norm(query_embedding)
    # Avoid division by zero
    norms = np.where(norms == 0, 1e-10, norms)
    sims = chunk_embeddings @ query_embedding / norms
    return np.argsort(sims)[-k:][::-1].tolist()
```

### Custom Paragraph Packer
```python
# Source: CONTEXT.md decision -- split on \n\n, pack to ~1000 chars, sentence-split oversized
import re

def paragraph_pack(text: str, target_size: int = 1000) -> list[str]:
    """Pack paragraphs into chunks of approximately target_size characters."""
    paragraphs = text.split("\n\n")
    chunks: list[str] = []
    current: list[str] = []
    current_len = 0

    for para in paragraphs:
        para = para.strip()
        if not para:
            continue
        if len(para) > target_size:
            # Flush current buffer
            if current:
                chunks.append("\n\n".join(current))
                current, current_len = [], 0
            # Sentence-split oversized paragraph
            sentences = re.split(r'(?<=[.!?])\s+', para)
            sent_buf: list[str] = []
            sent_len = 0
            for sent in sentences:
                if sent_len + len(sent) > target_size and sent_buf:
                    chunks.append(" ".join(sent_buf))
                    sent_buf, sent_len = [], 0
                sent_buf.append(sent)
                sent_len += len(sent) + 1
            if sent_buf:
                chunks.append(" ".join(sent_buf))
        elif current_len + len(para) > target_size:
            chunks.append("\n\n".join(current))
            current = [para]
            current_len = len(para)
        else:
            current.append(para)
            current_len += len(para) + 2  # +2 for \n\n

    if current:
        chunks.append("\n\n".join(current))

    return chunks
```

### SourceTrustCatalog Catalog Browsing Extension
```python
# Source: Existing SourceTrustCatalog in store/base.py + source_catalog.json structure
# The catalog has: data["global"][category]["sources"] and data["countries"][code][category]["sources"]

def global_sources(self, category: str = "") -> list[dict]:
    """Return global sources, optionally filtered by category."""
    if not category:
        return []
    cat_data = self._data.get("global", {}).get(category)
    if not cat_data:
        return []
    return cat_data.get("sources", [])

def country_sources(self, country: str, category: str = "") -> list[dict]:
    """Return country-specific sources, optionally filtered by category."""
    country_data = self._data.get("countries", {}).get(country.upper(), {})
    if not category:
        return []
    cat_data = country_data.get(category)
    if not cat_data:
        return []
    return cat_data.get("sources", [])

def available_categories(self, country: str = "") -> list[tuple[str, int]]:
    """Return available categories with source counts."""
    cats: list[tuple[str, int]] = []
    # Global categories
    for cat, data in self._data.get("global", {}).items():
        count = len(data.get("sources", []))
        cats.append((cat, count))
    # Country categories
    if country:
        for cat, data in self._data.get("countries", {}).get(country.upper(), {}).items():
            count = len(data.get("sources", []))
            cats.append((cat, count))
    return cats
```

### Existing Tool DI Pattern (from ScreenEntityTool)
```python
# Source: srmf/tools/screening.py -- existing pattern for tools with multiple deps
class ScreenEntityTool(ToolBase[ScreenEntityInput, ScreenEntityData]):
    def __init__(self, client: httpx.AsyncClient, store=None) -> None:
        self._client = client
        self._store = store  # Optional dependency
```

### BrightData MCP Test Pattern
```python
# Source: tests/test_brightdata_mcp.py -- established pattern for mocking MCP
with patch("srmf.tools.brightdata_mcp.BRIGHTDATA_ENABLED", True), \
     patch("srmf.tools.brightdata_mcp._mcp_client", None), \
     patch("srmf.tools.brightdata_mcp._tool_map", None), \
     patch("srmf.tools.brightdata_mcp._connect_failures", 0), \
     patch("srmf.tools.brightdata_mcp.MultiServerMCPClient", return_value=mock_client):
    result = await brightdata_scrape("https://example.com")
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| SummarizePageTool in brightdata.py | SummarizeTool in summarize.py | Phase 5 (decision) | Tool renamed, moved to own module, format-agnostic |
| SearchHit.snippet field | SearchHit.description field | Phase 5 (decision) | Match BrightData's actual field naming |
| brightdata_search() returns str | brightdata_search() returns dict | Phase 5 (decision) | Structured access to organic results, pagination info |
| Links extracted via regex from markdown | LLM picks relevant links in structured JSON | Phase 5 (decision) | Agent gets only actionable links, not all page links |

**Deprecated/outdated:**
- `SummarizePageTool`, `SummarizePageInput`, `SummarizePageData` names -- renamed to drop "Page"
- `SearchHit.snippet` field name -- renamed to `description` to match BrightData API

## Existing Code State

### Already Implemented (Do Not Rewrite)
- `brightdata_mcp.py`: Full MCP client with singleton, circuit breaker, captcha detection, `_normalize_tool_output()`, `brightdata_scrape()`, `brightdata_search()` (to be refactored)
- `SourceTrustCatalog`: `domain_tier()`, `source_tier()`, `entity_multiplier()`, `trust_tier_config()`
- `config.py`: `EMBEDDING_MODEL`, `PAGE_CHUNK_SIZE`, `PAGE_RETRIEVAL_TOP_K` already present
- `FileDataStore.persist()`/`fetch()`/`fetch_many()`: In-memory dict storage for page cache
- All 255 tests pass

### Stubs to Implement
- `BrightdataSearchTool.run()` in `srmf/tools/brightdata.py` -- currently raises NotImplementedError
- `SummarizePageTool.run()` in `srmf/tools/brightdata.py` -- currently raises NotImplementedError (to be moved to summarize.py and renamed)
- `SourceCatalogTool.run()` in `srmf/tools/source_catalog.py` -- currently raises NotImplementedError

### Models to Rename/Extend (in models.py)
- `SummarizePageInput` -> `SummarizeInput` (same fields: url, extraction_goal)
- `SummarizePageData` -> `SummarizeData` (add: source_tier_label, failed_sources)
- `SearchHit`: rename `snippet` -> `description`, add `source_domain`, `source_tier`, `source_tier_label`
- `SourceEntry`: add `search_pattern`, `coverage` fields (notes and tool already exist)
- `SourceCatalogData`: restructure from flat `sources` list to `global_sources`, `country_sources`, `general_tips`, `certifications`, `available_categories`
- `BrightdataSearchInput`: add `engine`, `geo_location`, `max_pages` fields
- New batch models: `BrightdataBatchSearchInput`, `BrightdataBatchSearchData`, `SummarizeBatchInput`, `SummarizeBatchData`

### FileDataStore Note
The DataStore ABC does NOT have a `fetch_all()` method. Only `persist()`, `fetch()`, and `fetch_many()` exist. The page cache will use `fetch(collection, id)` for per-URL lookup, which is sufficient since cache keys are URL-based.

## Open Questions

1. **Pagination Mechanics for Multi-Page Search**
   - What we know: max_pages param is on the input, BrightData returns current_page in response
   - What's unclear: How to request page 2+ from BrightData MCP (does search_engine accept a page/offset param?)
   - Recommendation: Implement max_pages=1 as default. For multi-page, call search_engine multiple times if the MCP tool accepts a page parameter, or use search_engine_batch with the same query and different page params. Test with a spike.

2. **Embeddings Cost for Long Pages**
   - What we know: OpenRouter charges per token for embeddings. Embedding 50+ chunks per page could add up.
   - What's unclear: Exact cost per embedding call through OpenRouter for qwen3-embedding-8b
   - Recommendation: The 10k char threshold for short-path avoids most embedding calls. For long pages, chunk embedding is necessary and the cost is acceptable.

3. **LLM JSON Reliability**
   - What we know: LLM must return structured JSON for summary + links parsing
   - What's unclear: How reliably the chosen model returns valid JSON vs. markdown-wrapped JSON
   - Recommendation: Parse with try/except, fallback to treating raw response as summary with empty links. Consider using response_format={"type": "json_object"} if OpenRouter model supports it.

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 8.0+ with pytest-asyncio (asyncio_mode=auto) |
| Config file | pytest.ini |
| Quick run command | `.venv/bin/python -m pytest tests/test_brightdata_search.py tests/test_summarize.py tests/test_source_catalog.py -x --tb=short` |
| Full suite command | `.venv/bin/python -m pytest tests/ -x --tb=short` |

### Phase Requirements -> Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| WEBX-01 | BrightData search returns ranked results | unit | `.venv/bin/python -m pytest tests/test_brightdata_search.py -x` | Wave 0 |
| WEBX-02 | BrightData scrape extracts content | unit | `.venv/bin/python -m pytest tests/test_brightdata_mcp.py -x` | Exists (tests/test_brightdata_mcp.py) |
| WEBX-03 | Summarize extracts risk-relevant evidence via LLM | unit | `.venv/bin/python -m pytest tests/test_summarize.py -x` | Wave 0 |
| WEBX-04 | Source catalog routes to country-specific sources | unit | `.venv/bin/python -m pytest tests/test_source_catalog.py -x` | Wave 0 |
| WEBX-05 | Web evidence tiered by domain trust | unit | `.venv/bin/python -m pytest tests/test_brightdata_search.py tests/test_summarize.py -k tier -x` | Wave 0 |

### Sampling Rate
- **Per task commit:** `.venv/bin/python -m pytest tests/ -x --tb=short`
- **Per wave merge:** `.venv/bin/python -m pytest tests/ -x --tb=short`
- **Phase gate:** Full suite green before /gsd:verify-work

### Wave 0 Gaps
- [ ] `tests/test_brightdata_search.py` -- covers WEBX-01, WEBX-05 (search tier tagging)
- [ ] `tests/test_summarize.py` -- covers WEBX-03, WEBX-05 (summarize tier tagging)
- [ ] `tests/test_source_catalog.py` -- covers WEBX-04
- [ ] `tests/test_batch_tools.py` -- covers batch search + batch summarize
- [ ] Framework install: `.venv/bin/pip install numpy pypdf` -- required before implementation
- [ ] `requirements.txt` update -- add numpy, pypdf

## Sources

### Primary (HIGH confidence)
- Local codebase inspection: `srmf/tools/brightdata_mcp.py`, `srmf/tools/brightdata.py`, `srmf/tools/source_catalog.py`, `srmf/tools/models.py`, `srmf/store/base.py`, `srmf/tools/deps.py`, `srmf/tools/registry.py`, `srmf/llm.py`, `srmf/config.py`
- Local verification: OpenAIEmbeddings constructor with OpenRouter config tested locally
- `srmf/conf/source_catalog.json` -- full source catalog structure verified
- `docs/plan/phase-3-research-tools.md` Tasks 21-22 -- old plan reference for summarize pipeline flow
- `tests/test_brightdata_mcp.py` -- established MCP mocking pattern

### Secondary (MEDIUM confidence)
- CONTEXT.md: BrightData search_engine JSON output confirmed via live MCP call during context session
- CONTEXT.md: search_engine_batch and scrape_batch MCP tool existence confirmed

### Tertiary (LOW confidence)
- Pagination mechanism for multi-page search -- needs spike to confirm how search_engine handles page params

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH -- all libraries already installed or well-understood (numpy, pypdf are standard)
- Architecture: HIGH -- all patterns derived from existing codebase conventions and locked decisions
- Pitfalls: HIGH -- verified locally (tiktoken issue confirmed, ToolDeps frozen dataclass confirmed)

**Research date:** 2026-03-17
**Valid until:** 2026-04-17 (stable -- internal codebase patterns, no rapidly-moving external dependencies)
