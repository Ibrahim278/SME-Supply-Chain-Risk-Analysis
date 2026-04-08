# Technology Stack

**Analysis Date:** 2026-03-14

**Status:** Early development. Foundation modules (`srmf/tools/`, `srmf/store/`, `srmf/conf/`, `srmf/config.py`) exist with 24 tool stubs. Planned but not yet created: `srmf/models.py`, `srmf/entity.py`, `srmf/llm.py`, `srmf/http.py`, `srmf/cli.py`, `srmf/agents/`.

## Languages

**Primary:**
- Python 3.10+ - Core implementation language for all business logic

## Runtime

**Environment:**
- Python virtual environment (`.venv/`)
- Entry point via CLI (click-based tools) and as imported library for LangGraph integration

**Package Manager:**
- pip
- Lockfile: `requirements.txt` (pinned versions)

## Frameworks & Core Libraries

**Orchestration & Agentic Workflows:**
- LangGraph >= 0.2 - Orchestration engine for multi-agent ReAct pipeline (Research → Scoring → Narrative nodes)
- LangChain >= 0.3 - LLM abstraction and tool integration layer
- langchain-openai >= 0.2 - OpenRouter LLM client adapter. Also provides `OpenAIEmbeddings` for vector retrieval in page summarization
- langchain-mcp-adapters >= 0.1 - MCP-to-LangChain bridge for BrightData integration

**MCP Integration:**
- mcp >= 1.0 - Model Context Protocol for tool/resource messaging

**Data Models & Validation:**
- Pydantic >= 2.0 - Type-safe models for all tool inputs, outputs, and configuration parsing
  - `ToolResult[T]` generic envelope for all tool returns
  - `FindingRecord`, `PersonRecord`, `GleifAddress` and 15+ domain models in `srmf/tools/models.py`
  - Configuration models for risk framework, source catalog

**HTTP & Async I/O:**
- httpx >= 0.27 - Async HTTP client with connection pooling
  - Timeouts: connect=5s, read=15s, write=5s, pool=10s
  - Max connections: 10, max keepalive: 5
  - Used by all API tools: GLEIF, Yente, World Bank, CPI, Companies House
- aiolimiter >= 1.1 - Rate limiting for concurrent requests to external APIs

**Web Scraping & Search:**
- BrightData MCP (via context7/brightdata MCP servers) - Scraping, browser automation, web search
  - Two agent-facing tools (`brightdata_search`, `summarize_page`) plus an internal `brightdata_scrape` helper in `srmf/tools/brightdata_mcp.py`
  - Circuit breaker: max 3 consecutive connection failures before fallback
  - Fallback timeout: 10s, max content length: 50KB

**Text Processing:**
- html2text >= 2024.2 - Convert HTML to Markdown (for page summarization)
- thefuzz[speedup] >= 0.20 - Fuzzy string matching for entity name resolution (sanctions screening, company registry)

**Numerical:**
- numpy >= 1.26 - Cosine similarity on np.float32 arrays for summarize_page vector retrieval pipeline

**Utilities:**
- pycountry >= 24.6 - ISO country code & currency lookup
- openpyxl >= 3.1 - XLSX parsing (for pre-extracted ILAB goods list)
- pyyaml >= 6.0 - YAML parsing (for config and enrichment patterns)
- python-dotenv >= 1.0 - Environment variable loading from `.env`
- click >= 8.1 - CLI framework (command-line tool entry points)
- rich >= 13.0 - Terminal formatting and progress visualization

**Testing:**
- pytest >= 8.0 - Test runner and assertion library
- pytest-asyncio >= 0.23 - Async test support for coroutine tools
- respx >= 0.21 - Mock HTTP responses in tests (pytest plugin, not unittest-based)

## Configuration

**Environment:**
- `.env` file (gitignored) - Runtime secrets and optional overrides
- `srmf/config.py` - Central config module, loads env vars and defines defaults
- Required env vars:
  - `OPENROUTER_API_KEY` - OpenRouter API key for LLM access (sk-or-v1-...)
  - `BRIGHTDATA_MCP_URL` - BrightData MCP endpoint (optional, disables web scraping if absent)
  - `YENTE_BASE_URL` - Self-hosted Yente/OpenSanctions aggregator (default: http://192.168.144.47:8002)
- Optional env vars:
  - `COMPANIES_HOUSE_API_KEY` - UK Companies House API key (enhances GB company registry coverage)
  - `LLM_MODEL` - Model override (default: minimax/minimax-m2.5)
  - `EMBEDDING_MODEL` - Vector embedding model (default: qwen/qwen3-embedding-8b)
  - `SRMF_DATA_DIR` - Override curated data directory (default: `data/`)

**Configuration Files:**
- `srmf/conf/risk_framework.json` (v1.0.0) - Scoring methodology
  - 7 risk themes, traffic-light bands (green/amber/red), scoring rules
  - 30+ indicators with fixed/range/ordinal point mappings
  - Red flag triggers, confidence grades, interpretation rules
  - Read by `RiskFramework` wrapper class in `srmf/store/base.py` on demand via `store.risk_framework()`
- `srmf/conf/source_catalog.json` (v2.0.0) - Integrated trust tiers + data source registry
  - 4 trust tiers (Authoritative, Curated, Structured Web, Unstructured Web)
  - 25 sources: domain sources (GLEIF, OFAC, YENTE), aggregates, local snapshots, resolvers
  - Domain-to-tier mapping (longest-suffix match), 50+ government/commercial domains
  - Country-specific playbooks (BD, GB, US, FR, IN, CN) with registry URLs and scrape patterns
  - Global patterns for modern slavery, forced labor, sanctions screening

- `srmf/conf/prompts.json` - LLM prompt templates for research/scoring/narrative nodes (planned -- not yet created)

## Data Storage

**File System:**
- `data/curated/` - Pre-extracted JSON snapshots (updated offline, not downloaded at runtime)
  - `cpi_data.json` (364KB) - Transparency International Corruption Perceptions Index
  - `epi_scores.json` - Yale Environmental Performance Index
  - `gsi_scores.json` (118KB) - Global Slavery Index
  - `ilab_goods.json` (95KB) - DOL ILAB List of Goods Produced by Child/Forced Labor
  - `ituc_ratings.json` - ITUC Global Rights Index
  - `tip_tiers.json` - US State Dept Trafficking in Persons Report
  - `uflpa_entities.json` (4KB) - Uyghur Forced Labor Prevention Act entity list
  - `wb_cl_rates.json` - World Bank child labor rates
  - `wgi_scores.json` (817KB) - World Bank Worldwide Governance Indicators

**Data Access:**
- `srmf/store/base.py` - Abstract `DataStore` interface
- `srmf/store/file_store.py` - File-based implementation (reads JSON from disk)
- Tools receive `DataStore` instance via dependency injection (`ToolDeps`)

## APIs & External Data Sources

**Live APIs (via httpx):**
- GLEIF LEI Registry: `https://api.gleif.org/api/v1/lei-records`
- World Bank WGI: `https://api.worldbank.org/v2/country/{code}/indicator/{indicators}?source=3`
- World Bank generic: `https://api.worldbank.org/v2/country/{code}/indicator/{indicators}`
- Transparency International CPI: `https://www.transparency.org/en/api/latest/cpi`
- Yente (self-hosted): `{YENTE_BASE_URL}/match/default`

**Local Snapshots + Scrape Patterns:**
- See `srmf/conf/source_catalog.json` §countries for 50+ registry URLs (Companies House, EPA ECHO, OSHA, OpenCorporates, etc.)

## LangGraph Runtime

**Execution Model:**
- Multi-agent ReAct pipeline: 3 sequential subgraph nodes with conditional feedback loop (Research, Scoring, Narrative)
- Each node runs async tools
- Max iterations: 2 (feedback loop hard limit)

**Future integration:** Designed for FastAPI backend integration. All tool/agent functions are async, store is per-request (not process-global), no `asyncio.run()` in library code.

## Tool System

**Architecture:**
- `ToolBase[I, O]` ABC - Generic tool class with input/output models
- `ToolResult[O]` envelope - All tools return wrapped results (ok: bool, data: O, error: str)
- `make_tool()` factory - Wraps ToolBase instances for LangGraph consumption
- 24 tool stubs across 13 module files: gleif, yente, opencorporates, cpi, country_indices, forced_labor, modern_slavery, sanctions_files, brightdata, source_catalog, findings, scoring, report
- Dependency injection: `ToolDeps` dataclass injects `DataStore` + `httpx.AsyncClient`

## Build & Development

**No build step** - Pure Python, no compilation or bundling. Direct execution via `.venv/bin/python`.

**Testing:**
```bash
.venv/bin/python -m pytest tests/ -x --tb=short
.venv/bin/python -m pytest tests/ --cov=srmf  # Coverage (if installed)
```

**Code Import Verification:**
```bash
.venv/bin/python -c "from srmf.<module> import <tool>"
```

---

*Stack analysis: 2026-03-14*
