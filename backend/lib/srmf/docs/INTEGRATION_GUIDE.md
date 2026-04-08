# SRMF Integration Guide

Guide for platform teams consuming the SRMF library as an async Python package.

---

## 1. Quick Start

Minimal working example: construct providers, build `SrmfService`, call `run_assessment`.

```python
import asyncio
import httpx

from srmf.service import (
    AssessmentRequest,
    AssessmentResult,
    SrmfService,
)
from srmf.settings import SrmfSettings, LlmSettings
from srmf.providers.config import FileConfigProvider
from srmf.providers.prompts import FilePromptProvider
from srmf.providers.reference_data import FileReferenceDataProvider
from srmf.providers.store import FileAssessmentStore
from srmf.providers.llm import DefaultLlmProvider
from srmf.snapshots import generate_run_id


async def main():
    # 1. Build settings (or use SrmfSettings.from_env() for env-based config)
    settings = SrmfSettings(
        llm=LlmSettings(
            openrouter_api_key="sk-or-...",
            model="minimax/minimax-m2.7",
        ),
    )

    # 2. Construct providers
    config_provider = FileConfigProvider(settings.paths.config_dir)
    prompt_provider = FilePromptProvider(settings.paths.config_dir)
    ref_provider = FileReferenceDataProvider(settings.paths.data_dir)
    llm_provider = DefaultLlmProvider(settings.llm)

    # 3. Per-run store (isolated by run_id)
    run_id = generate_run_id()
    store = FileAssessmentStore(settings.paths.data_dir, run_id=run_id)

    # 4. Build service and run
    async with httpx.AsyncClient() as http_client:
        service = SrmfService(
            settings=settings,
            assessment_store=store,
            config_provider=config_provider,
            prompt_provider=prompt_provider,
            reference_data_provider=ref_provider,
            llm_provider=llm_provider,
            http_client=http_client,
        )

        request = AssessmentRequest(
            supplier_name="Acme Corp",
            country_code="US",
            run_id=run_id,
            sector="Manufacturing",
        )

        result: AssessmentResult = await service.run_assessment(request)

    print(result.scoring_outcome.composite_score)  # e.g., 48.0
    print(result.scoring_outcome.traffic_light)     # GREEN | AMBER | RED
    print(result.report_markdown[:200])

asyncio.run(main())
```

---

## 2. Installation

SRMF is embedded into the platform repo via git subtree at `backend/lib/srmf`. This preserves SRMF's identity as a standalone package (own pyproject.toml, tests, config) while giving platform developers full source visibility and monorepo-like ergonomics. The standalone SRMF repo remains the canonical upstream.

### Initial Setup

```bash
# Add SRMF as a subtree under backend/lib/srmf/
git subtree add --prefix=backend/lib/srmf git@github.com:rwadud/srmf.git v2.0.0 --squash

# Install as editable package
pip install -e backend/lib/srmf
```

Or add it as a path dependency in the platform's `backend/requirements.txt`:

```
-e lib/srmf
```

### Pulling Upstream Updates

When a new SRMF release is tagged:

```bash
git subtree pull --prefix=backend/lib/srmf git@github.com:rwadud/srmf.git v2.1.0 --squash
```

The `--squash` flag collapses SRMF's commit history into a single merge commit, keeping the platform log clean.

### Pushing Changes Back Upstream

When platform-side fixes to SRMF code should land in the standalone repo:

```bash
git subtree push --prefix=backend/lib/srmf git@github.com:rwadud/srmf.git platform-patches
```

This creates a branch on the SRMF repo containing only the changes under `backend/lib/srmf/`, with paths rewritten to the SRMF repo root. Open a PR on the SRMF repo from that branch.

### Directory Layout

```
sme/
  backend/
    app/
      api/
      services/
      workers/
      ...
    lib/
      srmf/                  # <-- subtree root
        pyproject.toml
        srmf/
          service.py
          settings.py
          ...
        tests/
    Dockerfile
    requirements.txt
  frontend/
  docker-compose.yml
```

### Docker Changes

The Docker build context remains `backend/` -- no context widening needed.

In the Dockerfile, copy and install SRMF before the main application code:

```dockerfile
COPY requirements.txt ./
COPY lib/srmf ./lib/srmf
RUN pip install --no-cache-dir -r requirements.txt
RUN pip install --no-cache-dir -e ./lib/srmf    # editable in dev
# RUN pip install --no-cache-dir ./lib/srmf     # non-editable in prod
COPY . .
```

In docker-compose.yml, add a volume mount for dev hot-reload (both backend and worker):

```yaml
volumes:
  - ./backend/lib/srmf:/app/lib/srmf
```

Add `--reload-dir /app/lib/srmf/srmf` to the uvicorn command so the dev server picks up SRMF changes.

### Reference Data is NOT Packaged

The `data/` directory (curated indices, sanctions XML, UK modern slavery CSVs) is **not** included in the Python package. In platform deployments, mount reference data as a shared volume and point to it via `SRMF_DATA_DIR` or `PathSettings.data_dir`. See Section 10 for details.

To download/refresh reference data from upstream sources:

```bash
srmf fetch-data          # downloads CPI, WGI, ILAB, TIP, UFLPA, EPI, ITUC, child labor, GSI
srmf fetch-data --list   # shows available datasets and their status
```

This writes curated JSON files to `data/curated/`. In production, run periodically (e.g., weekly cron) and deploy the updated files to the shared volume.

---

## 3. SrmfService Constructor

`SrmfService.__init__` accepts all dependencies explicitly. No globals, no env var reads.

```python
from srmf.service import SrmfService

SrmfService(
    settings:                SrmfSettings,
    assessment_store:        AssessmentStore,
    config_provider:         ConfigProvider,
    prompt_provider:         PromptProvider,
    reference_data_provider: ReferenceDataProvider,
    llm_provider:            LlmProvider,
    http_client:             httpx.AsyncClient,
    brightdata_client:       BrightDataClient | None = None,
)
```

| Parameter | Type | Protocol defined in | Required |
|---|---|---|---|
| `settings` | `SrmfSettings` | `srmf.settings` | Yes |
| `assessment_store` | `AssessmentStore` | `srmf.interfaces` | Yes |
| `config_provider` | `ConfigProvider` | `srmf.interfaces` | Yes |
| `prompt_provider` | `PromptProvider` | `srmf.interfaces` | Yes |
| `reference_data_provider` | `ReferenceDataProvider` | `srmf.interfaces` | Yes |
| `llm_provider` | `LlmProvider` | `srmf.interfaces` | Yes |
| `http_client` | `httpx.AsyncClient` | httpx | Yes |
| `brightdata_client` | `BrightDataClient` | `srmf.interfaces` | No |

The `run_assessment` method is the sole orchestration entry point:

```python
async def run_assessment(
    self,
    request: AssessmentRequest,
    event_sink: EventSink | None = None,
) -> AssessmentResult
```

When `event_sink` is `None`, a silent `NullEventSink` is used.

---

## 4. AssessmentRequest

Frozen dataclass defined in `srmf.service`.

| Field | Type | Required | Description |
|---|---|---|---|
| `supplier_name` | `str` | Yes | Legal or trading name of the supplier |
| `country_code` | `str` | Yes | ISO-2 country code (e.g., "US", "DE", "CN") |
| `run_id` | `str` | Yes | Unique per run. Use `srmf.snapshots.generate_run_id()` or provide your own. |
| `sector` | `str` | No | Industry sector. Defaults to `""`. |
| `options` | `AssessmentOptions \| None` | No | `include_findings=True` attaches the full findings list to the result. Default `False` (only `findings_count` is populated). |

---

## 5. AssessmentResult

Frozen dataclass returned by `run_assessment()`. Defined in `srmf.service`.

| Field | Type | Description |
|---|---|---|
| `run_id` | `str` | Echoes the request's `run_id` |
| `schema_version` | `str` | Result schema version (currently `"1"`) |
| `report_markdown` | `str` | Full risk assessment report in Markdown |
| `report_json` | `dict` | Structured report data (includes `markdown` key with the full report text) |
| `scoring_outcome` | `ScoringOutcome \| None` | Structured scoring result (see below) |
| `entity_profile` | `dict` | Resolved entity identity (legal name, LEI, registry ID, etc.) |
| `findings_count` | `int` | Total number of findings collected |
| `findings` | `list[dict]` | Full findings list (only populated when `include_findings=True`) |
| `warnings` | `list[str]` | Non-fatal degradation warnings |
| `run_metadata` | `RunMetadata \| None` | Execution metrics |
| `config_snapshot_id` | `str` | Hash of the config used (for audit trail) |
| `reference_data_versions` | `dict[str, str]` | Versions of reference data used (`curated`, `sanctions`, `modern_slavery`) |

### ScoringOutcome

Pydantic model defined in `srmf.models`.

| Field | Type | Description |
|---|---|---|
| `theme_scores` | `dict[str, float]` | Per-theme scores keyed by theme ID (`T1`-`T7`) |
| `composite_score` | `float` | Weighted composite risk score (0-100) |
| `traffic_light` | `str` | `GREEN`, `AMBER`, or `RED` |
| `confidence_grade` | `str` | `A`, `B`, or `C` |
| `confidence_reasoning` | `str` | Explanation for the confidence grade |
| `red_flags` | `list[dict]` | All evaluated red flags. Each dict has `id`, `trigger`, `themes`, `evidence`, `fired` (bool), `reasoning`, `sources`. Only flags with `fired=True` are triggered; `fired=False` flags were evaluated and dismissed. |
| `research_gaps` | `list[str]` | Themes lacking sufficient evidence |
| `judgement_reasoning` | `dict[str, dict]` | Per-theme scoring rationale |
| `indicators_fired` | `dict[str, list[dict]]` | Per-theme indicator details |

### RunMetadata

| Field | Type | Description |
|---|---|---|
| `duration_seconds` | `float` | Total wall-clock time |
| `token_usage` | `dict[str, int]` | Keys: `input_tokens`, `output_tokens`, `llm_calls` |
| `tool_call_counts` | `dict[str, int]` | Key: `total` |
| `nodes_executed` | `list[str]` | Ordered list of graph nodes that ran |
| `failed_sources` | `list[str]` | Sources that failed during the run |

---

## 6. Provider Protocols

All protocols are defined in `srmf.interfaces` and are `@runtime_checkable`. SRMF uses structural subtyping -- your implementations do not need to inherit from these protocols.

### ConfigProvider

Provides risk framework configuration and source trust catalog.

```python
class ConfigProvider(Protocol):
    async def risk_framework(self) -> RiskFramework: ...
    async def source_trust_catalog(self) -> SourceTrustCatalog: ...
    async def entity_resolution_config(self) -> dict: ...
    async def create_snapshot(self) -> AssessmentConfigSnapshot: ...
```

**Default implementation:** `srmf.providers.config.FileConfigProvider` -- loads from JSON files in a config directory.

**Platform replacement:** Read from PostgreSQL admin-managed tables. The `create_snapshot()` method must return an `AssessmentConfigSnapshot` with a deterministic `snapshot_id` for auditability.

### PromptProvider

Provides agent prompt templates. Separated from `ConfigProvider` because prompts have a different operational lifecycle (A/B testing, per-tenant overrides).

```python
class PromptProvider(Protocol):
    async def load_prompts(self) -> dict[str, str]: ...
    async def create_snapshot(self) -> PromptSnapshot: ...
```

`load_prompts()` returns a dict mapping agent names to system prompt strings.

**Default implementation:** `srmf.providers.prompts.FilePromptProvider` -- loads from `prompts.json`.

**Platform replacement:** Read from DB tables with per-tenant overrides.

### ReferenceDataProvider

Provides typed access to 11 reference data sources (CPI, WGI, ILAB, TIP, UFLPA, EPI, GSI, ITUC, child labor, sanctions XML, UK modern slavery).

```python
class ReferenceDataProvider(Protocol):
    async def cpi(self) -> CpiData: ...
    async def ilab(self) -> IlabData: ...
    async def tip(self) -> TipIndex: ...
    async def uflpa(self) -> UflpaData: ...
    async def wgi(self) -> WgiIndex: ...
    async def epi(self) -> EpiIndex: ...
    async def gsi(self) -> GsiIndex: ...
    async def ituc(self) -> ItucIndex: ...
    async def child_labor(self) -> ChildLaborIndex: ...
    async def sanctions_path(self, list_name: str) -> Path | None: ...
    async def modern_slavery_statements(self) -> ModernSlaveryUkData: ...
    async def resolve_snapshot(self) -> ReferenceDataSnapshot: ...
```

**Default implementation:** `srmf.providers.reference_data.FileReferenceDataProvider` -- reads from `data/curated/`, `data/cache/`, `data/uk_modern_slavery/`.

**Platform replacement:** Read from a mounted volume with versioned directories and `active` symlinks, or from cloud storage.

### AssessmentStore

Per-run mutable storage for assessment artifacts (findings, entity profile, scoring outcome, report).

```python
class AssessmentStore(Protocol):
    async def persist(self, collection: str, key: str, data: Any) -> None: ...
    async def fetch(self, collection: str, key: str) -> Any | None: ...
    async def fetch_all(self, collection: str) -> dict[str, Any]: ...
    async def save_entity_profile(self, profile: dict) -> None: ...
    async def entity_profile(self) -> dict | None: ...
    async def save_scoring_outcome(self, outcome: ScoringOutcome) -> None: ...
    async def scoring_outcome(self) -> ScoringOutcome | None: ...
    async def save_report(self, report: dict) -> None: ...
    async def report(self) -> dict | None: ...
    async def save_pipeline_input(self, inp: PipelineInput) -> None: ...
    async def pipeline_input(self) -> PipelineInput | None: ...
```

Collections SRMF writes to via `persist()`: `findings`, `identified_persons`, `page_cache`, `execution_trace`.

**Default implementation:** `srmf.providers.store.FileAssessmentStore` -- in-memory dicts plus file-backed JSON under `data/assessments/{run_id}/`.

**Platform replacement:** `PostgresAssessmentStore` backed by normalized tables. Each `SrmfService` instance receives a dedicated store instance scoped to a single `run_id`.

### LlmProvider

Constructs LLM and embeddings instances. SRMF uses LangChain `BaseChatModel` and `Embeddings` interfaces.

```python
class LlmProvider(Protocol):
    def get_llm(self, model: str | None = None) -> BaseChatModel: ...
    def get_summarize_llm(self) -> BaseChatModel: ...
    def get_embeddings(self) -> Embeddings | None: ...
```

`get_llm(model=None)` returns the default model. When `model` is provided, it returns a model-specific instance (used for per-agent model overrides).

**Default implementation:** `srmf.providers.llm.DefaultLlmProvider` -- wraps `ChatOpenAI` via OpenRouter with config-keyed caching.

**Platform replacement:** Provide platform-managed LLM clients with tenant-specific API keys, rate limits, or model routing.

### BrightDataClient

Web scraping and search. Optional -- pass `None` to disable web research.

```python
class BrightDataClient(Protocol):
    async def scrape(self, url: str) -> str: ...
    async def scrape_batch(self, urls: list[str]) -> str: ...
    async def search(
        self,
        query: str,
        engine: str = "google",
        geo_location: str | None = None,
    ) -> dict: ...
    async def search_batch(self, queries: list[dict]) -> str: ...
```

**Default implementation:** SRMF ships a module-level bridge in `srmf.tools.brightdata_mcp`. The `SrmfService` injects the client via `set_client()` before graph execution.

**Platform replacement:** Inject a platform-managed MCP connection, or `None` to disable web scraping entirely.

### EventSink

Receives typed pipeline events for observability.

```python
class EventSink(Protocol):
    async def emit(self, event: AssessmentEvent) -> None: ...
```

**Default implementation:** `srmf.interfaces.NullEventSink` -- silently discards all events.

**Platform replacement:** See Section 7 for building an SSE adapter.

---

## 7. Event System

### Event Sequence

Every assessment run emits events in this order:

1. `AssessmentStarted` -- always first
2. `NodeCompleted` -- one per pipeline node (e.g., `pre_compute`, `identity`, `scoring`, `narrative`)
3. `RunCompleted` -- always last on success

On failure: `RunFailed` replaces `RunCompleted`. On cancellation: `RunCancelled` is emitted best-effort before re-raising `CancelledError`.

Tool-level and LLM-level events (`ToolCalled`, `ToolCompleted`, `ToolFailed`, `LlmCompleted`) are emitted during node execution. `NodeStarted` and `RunWarning` may be emitted at any point during the run.

### Event Types

All events inherit from `AssessmentEvent` (defined in `srmf.events`). Every event has `run_id`, `event_type`, `timestamp` (Unix epoch, auto-set), and `schema_version`.

| Event Class | `event_type` | Additional Fields |
|---|---|---|
| `AssessmentStarted` | `assessment_started` | `supplier_name`, `country_code` |
| `NodeStarted` | `node_started` | `node_name` |
| `NodeCompleted` | `node_completed` | `node_name`, `duration_seconds` |
| `ToolCalled` | `tool_called` | `tool_name`, `node_name`, `args` |
| `ToolCompleted` | `tool_completed` | `tool_name`, `node_name`, `result_preview` |
| `ToolFailed` | `tool_failed` | `tool_name`, `node_name`, `error` |
| `LlmCompleted` | `llm_completed` | `node_name`, `input_tokens`, `output_tokens`, `elapsed_seconds`, `model`, `content`, `tool_calls` |
| `RunWarning` | `run_warning` | `message`, `context` (dict) |
| `RunCompleted` | `run_completed` | `duration_seconds`, `findings_count` |
| `RunFailed` | `run_failed` | `error_type`, `error_message` |
| `RunCancelled` | `run_cancelled` | `reason` |

### Serialization

Every event supports `to_dict()` which returns a JSON-serializable dict via `dataclasses.asdict()`.

### SSE Adapter Example

```python
import json
from srmf.events import AssessmentEvent
from srmf.interfaces import EventSink


class SseEventSink:
    """Bridges SRMF events to Server-Sent Events."""

    def __init__(self, send_sse):
        self._send_sse = send_sse  # async callable: (event_type, data_json) -> None

    async def emit(self, event: AssessmentEvent) -> None:
        await self._send_sse(
            event.event_type,
            json.dumps(event.to_dict()),
        )
```

---

## 8. Error Handling

All SRMF errors inherit from `SrmfError` (defined in `srmf.errors`).

| Exception | When | Retriable | Platform Action |
|---|---|---|---|
| `ConfigurationError` | Invalid config, missing required fields, unknown scoring types | No | Fix config and re-run |
| `ExternalServiceError` | HTTP timeout, connection failure, external API error | Check `.retriable` | Retry with backoff if `retriable=True` |
| `AssessmentExecutionError` | Unexpected pipeline error (wraps original as `__cause__`) | Maybe | Log, alert, manual review |

### ExternalServiceError Metadata

```python
try:
    result = await service.run_assessment(request)
except ExternalServiceError as e:
    print(e.service)      # "http", or None
    print(e.status_code)  # HTTP status code, or None
    print(e.retriable)    # True if safe to retry
```

### CancelledError

When a run is cancelled (e.g., ARQ job cancellation):

1. SRMF emits `RunCancelled` via EventSink (best-effort -- may fail if the event loop is shutting down)
2. Partial findings and scores already written to `AssessmentStore` are retained for debugging
3. `CancelledError` is always re-raised -- SRMF never swallows it

### Non-Fatal Degradations

Non-fatal issues (e.g., a reference data source unavailable, a web scrape failing) are captured in `result.warnings` as strings. The assessment completes with reduced evidence rather than failing.

---

## 9. Concurrency

Each `SrmfService` + `AssessmentStore` pair is isolated by `run_id`. Run concurrent assessments by giving each run its own store instance and `SrmfService`.

Stateless providers (`ConfigProvider`, `PromptProvider`, `ReferenceDataProvider`, `LlmProvider`) and `httpx.AsyncClient` are safe to share across concurrent runs. The `AssessmentStore` must be per-run.

```python
# Shared providers constructed once
# Per-run: store = FileAssessmentStore(data_dir, run_id=generate_run_id())
# Per-run: service = SrmfService(settings, store, config_prov, prompt_prov, ref_prov, ...)
# Then: results = await asyncio.gather(svc_a.run_assessment(req_a), svc_b.run_assessment(req_b))
```

See `tests/test_integration_platform.py::TestMockPlatformIntegration::test_concurrent_isolation` for a full working example.

---

## 10. External Dependencies

### Required Services

| Service | Purpose | Env Var | Default |
|---|---|---|---|
| **OpenRouter** | LLM inference (all models) | `OPENROUTER_API_KEY` | None (required) |
| **OpenSanctions / Yente** | Entity matching and sanctions screening | `OPENSANCTIONS_BASE_URL` | `http://192.168.144.47:8002` |

### Optional Services

| Service | Purpose | Env Var | Default |
|---|---|---|---|
| **BrightData MCP** | Web search and scraping | `BRIGHTDATA_MCP_URL` | `""` (disabled) |
| **Companies House** | UK corporate registry | `COMPANIES_HOUSE_API_KEY` | `""` (disabled) |

### Free Public APIs (No Config Required)

- **GLEIF** -- LEI lookups
- **OpenCorporates** -- corporate registry lookups (scraped listing page)
- **Transparency International CPI API** -- corruption perception index
- **World Bank API** -- WGI governance indicators, ESG data

---

## 11. Settings

`SrmfSettings` is a frozen dataclass tree defined in `srmf.settings`. Two construction paths:

1. **`SrmfSettings.from_env()`** -- reads `os.environ` + `.env` file. Used by CLI bootstrap.
2. **Explicit construction** -- used by platform DI and tests. Import sub-trees from `srmf.settings`: `LlmSettings`, `AgentSettings`, `BrightDataSettings`, `HttpSettings`, `PathSettings`, `ServiceUrls`.

```python
settings = SrmfSettings(
    llm=LlmSettings(openrouter_api_key="sk-or-...", model="minimax/minimax-m2.7"),
    agents=AgentSettings(identity_llm_model="anthropic/claude-sonnet-4", identity_external_budget=15),
    services=ServiceUrls(opensanctions_base_url="http://yente.internal:8002"),
    brightdata=BrightDataSettings(mcp_url="http://brightdata.internal:3000"),
)
```

### Settings Sub-Trees

| Sub-Tree | Key Fields |
|---|---|
| `LlmSettings` | `openrouter_api_key`, `model`, `fallback_model`, `reasoning_effort`, `summarize_model`, `embedding_model` |
| `AgentSettings` | Per-agent `*_llm_model` overrides, `*_max_steps` limits, `*_external_budget` caps, `graph_max_iterations`, `context_window_tokens` |
| `HttpSettings` | `max_connections`, `connect_timeout`, `read_timeout` |
| `BrightDataSettings` | `mcp_url`, `max_connect_failures` |
| `PathSettings` | `config_dir`, `data_dir` |
| `ServiceUrls` | `opensanctions_base_url` |

### Per-Agent Overrides

Each pipeline agent can use a different LLM model (falls back to `LlmSettings.model` when empty) and has a capped external call budget (BrightData scrapes/searches).

| Agent | Model Setting / Env Var | Budget Setting / Env Var | Default Budget |
|---|---|---|---|
| identity | `identity_llm_model` / `IDENTITY_LLM_MODEL` | `identity_external_budget` / `IDENTITY_EXTERNAL_BUDGET` | 12 |
| adverse_media | `adverse_media_llm_model` / `ADVERSE_MEDIA_LLM_MODEL` | `adverse_media_external_budget` / `ADVERSE_MEDIA_EXTERNAL_BUDGET` | 10 |
| disclosure | `disclosure_llm_model` / `DISCLOSURE_LLM_MODEL` | `disclosure_external_budget` / `DISCLOSURE_EXTERNAL_BUDGET` | 8 |
| gap_filler | `gap_filler_llm_model` / `GAP_FILLER_LLM_MODEL` | `gap_filler_external_budget` / `GAP_FILLER_EXTERNAL_BUDGET` | 5 |
| scoring | `scoring_llm_model` / `SCORING_LLM_MODEL` | -- | -- |
| narrative | `narrative_llm_model` / `NARRATIVE_LLM_MODEL` | -- | -- |

### Context Window Management

SRMF automatically manages LLM context windows to prevent overflow errors. A `@before_model` middleware runs before each LLM call, monitors token count, and trims old messages when approaching the limit.

**How it works:**
1. Context window size is auto-detected from OpenRouter's `/api/v1/models` endpoint (cached per process)
2. When token count exceeds 80% of the context window, old messages are compressed:
   - AIMessage `content` (reasoning) is stripped; `tool_calls` metadata (name, args, id) is preserved
   - ToolMessage `content` (full results) is replaced with a compact summary and stashed in-memory
3. Agents can call `recall_tool_result(tool_call_id=...)` to retrieve stashed data on demand

**Override:** Set `CONTEXT_TRIM_THRESHOLD` to a positive integer to control when old messages are compressed. When accumulated history exceeds 80% of this value, old tool responses and AI reasoning are replaced with compact summaries. Set to `0` (default) for auto-detect from model metadata. Set to `20000`-`30000` for cost-aware trimming.

### Run Directory Structure

Each assessment writes all artifacts into an isolated run directory at `{data_dir}/assessments/{run_id}/`:

| File | Written By | Contents |
|---|---|---|
| `pipeline_input.json` | Store | Input parameters |
| `entity_profile.json` | Store | Resolved entity identity |
| `scoring_outcome.json` | Store | Full scoring result |
| `report.json` | Store | Structured report data |
| `{supplier}_{date}.md` | CLI | Markdown report |
| `*_eval.json` | CLI (with `--capture-eval`) | Evaluation fixtures |
