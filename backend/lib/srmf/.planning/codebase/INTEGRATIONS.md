# External Integrations

**Analysis Date:** 2026-03-14

## APIs & External Services

**Legal Entity & Company Registry:**
- GLEIF LEI Registry - Legal entity verification by name + country
  - SDK/Client: httpx + direct JSON API
  - Endpoint: `https://api.gleif.org/api/v1/lei-records`
  - Auth: None (public API)
  - Tool: `GleifLookupTool` in `srmf/tools/gleif.py`

**Sanctions & Watchlist Screening:**
- Yente / OpenSanctions - Aggregated sanctions, PEPs, watchlist matching
  - Endpoint: `{YENTE_BASE_URL}/match/default` (self-hosted, default: http://192.168.144.47:8002)
  - Auth: None (internal network)
  - Tool: `YenteMatchTool` in `srmf/tools/yente.py`
  - Data sources aggregated: OFAC, UN, EU, UK, INTERPOL
- OFAC SDN List, UN Sanctions, EU Sanctions, UK Sanctions - Downloaded offline as XML
  - Tool: `ScreenSanctionsFilesTool` in `srmf/tools/sanctions_files.py` (reads local files)
- Fallback sanctions/enforcement APIs (documented in DATA_REFERENCE.md section 1.2):
  - BIS/Trade Consolidated Screening List (`api.trade.gov`) - JSON, no auth
  - SAM.gov Exclusions - JSON, free API key required
  - INTERPOL Red Notices (`ws-public.interpol.int`) - JSON, no auth (browser User-Agent required)
  - World Bank Debarred Firms - JSON, public API key

**Company Registry (Multi-Country):**
- OpenCorporates - 140+ jurisdictions
  - Access: BrightData web scraping (search page + per-match scrape)
  - Tool: `OpenCorporatesLookupTool` in `srmf/tools/opencorporates.py`
- UK Companies House
  - Endpoint: `https://find-and-update.company-information.service.gov.uk/search/companies?q={supplier_name}`
  - Auth: Optional API key via `COMPANIES_HOUSE_API_KEY` env var (enhances coverage)
- France Recherche Entreprises (INPI)
  - Endpoint: `https://recherche-entreprises.api.gouv.fr/search?q={supplier_name}` (JSON API, no auth)
- US SEC EDGAR (EFTS)
  - Endpoint: `https://efts.sec.gov/LATEST/search-index?q={supplier_name}`
  - Auth: None (public)
- Bangladesh DIFE LIMA, US EPA ECHO, OSHA, India Zaubacorp/Tofler, China GSXT
  - Access: BrightData scraping (see `srmf/conf/source_catalog.json` countries section for URL patterns)

**Corruption & Governance Indices:**
- Transparency International CPI
  - Endpoint: `https://www.transparency.org/en/api/latest/cpi`
  - Auth: None (public API)
  - Tool: `CpiLookupTool` in `srmf/tools/cpi.py`
  - Data: Also available as local snapshot `data/curated/cpi_data.json`

**Environmental & Social Indices:**
- World Bank Worldwide Governance Indicators (WGI)
  - Endpoint: `https://api.worldbank.org/v2/country/{code}/indicator/{indicators}?source=3` (6 indicators: CC, GE, PV, RL, RQ, VA)
  - Endpoint: `https://api.worldbank.org/v2/country/{code}/indicator/{indicators}` (generic, includes child labor)
  - Auth: None (public API)
  - Tool: `WorldbankEsgTool` in `srmf/tools/country_indices.py`
  - Data: Also available as local snapshot `data/curated/wgi_scores.json`
- Yale Environmental Performance Index (EPI)
  - Data: Local snapshot `data/curated/epi_scores.json` (no live API, BrightData fallback available)
  - Tool: `CountryIndicesTool` in `srmf/tools/country_indices.py`

**Labour & Human Rights Data:**
- DOL ILAB List of Goods Produced by Child/Forced Labor
  - Data: Local snapshot `data/curated/ilab_goods.json` (pre-extracted from XLSX)
  - Tool: `CheckForcedLaborTool` in `srmf/tools/forced_labor.py`
- US CBP UFLPA Entity List
  - Data: Local snapshot `data/curated/uflpa_entities.json` (via OpenSanctions dataset)
  - Tool: `CheckUflpaTool` in `srmf/tools/forced_labor.py`
- US State Dept Trafficking in Persons (TIP) Report
  - Data: Local snapshot `data/curated/tip_tiers.json`
  - Tool: Consumed by `CountryIndicesTool`
- ITUC Global Rights Index
  - Data: Local snapshot `data/curated/ituc_ratings.json`
  - Tool: Consumed by `CountryIndicesTool`
- Walk Free Foundation Global Slavery Index (GSI)
  - Data: Local snapshot `data/curated/gsi_scores.json` (118KB)
  - Tool: Consumed by `CountryIndicesTool`
- World Bank Child Labor Rates
  - Data: Local snapshot `data/curated/wb_cl_rates.json`
  - Tool: Consumed by `CountryIndicesTool`

**Modern Slavery Statement Registries (Country-Specific):**
- UK Modern Slavery Statement Registry
  - Data: Local CSV file (scraped offline)
  - Tool: `CheckModernSlaveryTool` in `srmf/tools/modern_slavery.py`
- Australia Modern Slavery Register
  - Endpoint: `https://modernslaveryregister.gov.au/statements/?q={supplier_name}` (GET, paginated 20/page)
  - Auth: None (public registry)
- Canada S-211 Registry (Public Safety Canada)
  - Endpoint: `https://www.publicsafety.gc.ca/cnt/rsrcs/lbrr/ctlg/rslts-en.aspx?l=7&qs={supplier_name}`
  - Auth: None (binary lookup via BrightData)

**Additional Registries & Enforcement:**
- UK Health & Safety Executive (HSE), US OSHA, US EPA ECHO
- European Chemicals Agency (ECHA), US Consumer Product Safety Commission (CPSC)
- US Securities and Exchange Commission (SEC), UK Financial Conduct Authority (FCA)
- Court records (US Federal Courts, UK Judiciary, EU Court of Justice)
- Health Canada Recalls database
- Access: Direct scraping or API where available (via httpx or BrightData)

## Web Search & Scraping

**BrightData MCP (via .mcp.json):**
- Advanced scraping (browser automation, JavaScript rendering, residential IPs)
- Web search (`search_engine` MCP tool)
- Batch operations
- Runtime integration uses HTTP (streamable) transport via `config.BRIGHTDATA_MCP_URL` and `langchain_mcp_adapters`. The `.mcp.json` SSE config is for Claude Code development access only.
- Runtime dependency: `langchain_mcp_adapters` (HTTP transport client for MCP tool invocation)
- Tools:
  - `BrightdataSearchTool` in `srmf/tools/brightdata.py`
  - `SummarizePageTool` in `srmf/tools/brightdata.py` (scrape + LLM extraction)
- Circuit breaker: Max 3 consecutive connection failures before fallback to public APIs
- Fallback: Simple httpx GET with 10s timeout, 50KB max content

## LLM Integration

**OpenRouter (via langchain-openai adapter):**
- LLM provider for multi-agent pipeline
- Endpoint: `https://openrouter.ai/api/v1` (configurable via `OPENROUTER_BASE_URL`)
- Auth: `OPENROUTER_API_KEY` env var (required, sk-or-v1-...)
- Default model: `minimax/minimax-m2.5` (configurable via `LLM_MODEL`)
- Used by:
  - Research node (ReAct step, determine which tools to call)
  - Scoring node (interpret findings, apply judgment rules)
  - Narrative node (render final report)
- LangChain integration: `langchain-openai >= 0.2`

**Vector Embeddings:**
- Model: `qwen/qwen3-embedding-8b` (via OpenRouter, configurable via `EMBEDDING_MODEL`)
- Used for page content vectorization in summarization pipeline
- Chunk size: 1000 tokens
- Retrieval: Top-K=10 chunks

## Data Storage

**No persistent database** - All data store operations (save/get findings, profiles, scores) currently use file-based interface (`srmf/store/file_store.py`). Can be swapped for SQL/NoSQL at implementation time.

## Authentication & Identity

**No user authentication** - Assessment pipeline is batch/headless. OpenRouter API key is the only auth credential (service-to-service).

## Monitoring & Observability

**Error Tracking:** Not integrated (can be added via LangSmith or similar)

**Logs:**
- Python logging via rich (for terminal output)
- No centralized logging integration (can be added)

## CI/CD & Deployment

**Hosting:** Self-contained Python application
- Can be deployed as CLI tool, Python module, or containerized (no Dockerfile present)

**CI Pipeline:** None configured (can be added via GitHub Actions or similar)

## Environment Configuration

**Required env vars (must be set):**
- `OPENROUTER_API_KEY` - OpenRouter LLM access
- `YENTE_BASE_URL` - Yente aggregator endpoint (default provided, may need override)

**Optional env vars (enhance coverage when available):**
- `BRIGHTDATA_MCP_URL` - BrightData scraping endpoint (web scraping disabled if absent)
- `COMPANIES_HOUSE_API_KEY` - UK registry API key (free tier has lower limits)
- `LLM_MODEL` - Override default LLM model
- `EMBEDDING_MODEL` - Override default embedding model
- `SRMF_DATA_DIR` - Override curated data directory location

**Secrets location:** `.env` file (gitignored, load via `python-dotenv` in `srmf/config.py`)

**Config files location:** `srmf/conf/` (risk_framework.json, source_catalog.json, prompts.json)

## Webhooks & Callbacks

**Incoming:** None (pipeline is request-response synchronous)

**Outgoing:** None (can be added for async result delivery or third-party notification)

## Data Refresh Strategy

**No runtime downloads** - All external data is pre-fetched and cached as JSON files in `data/curated/`:
- CPI, EPI, GSI, ITUC, TIP, UFLPA, WGI, ILAB, WB child labor rates
- Refresh is a separate offline operation (future script in `scripts/`)
- Tools read from local snapshots to ensure deterministic, reproducible assessments

## Trust Tier Resolution

**Domain-based trust mapping** (defined in `source_catalog.json`):
- Tier 1 (Authoritative): Government (.gov, .org agencies), treasury.gov, ec.europa.eu, UN sanctions, World Bank, etc.
- Tier 2 (Curated): OpenCorporates, Transparency International, OpenSanctions, Companies House, etc.
- Tier 3 (Structured Web): Reuters, BBC, modern slavery registers, etc.
- Tier 4 (Unstructured Web): LinkedIn, Glassdoor, Wikipedia, general web search results
- Longest-domain-suffix match wins (e.g., `echo.epa.gov` → Tier 2 before `epa.gov`)
- Default tier: 4 (unverified web)

---

*Integration audit: 2026-03-14*
