# SRMF Integration Readiness Plan

## Goal

Make SRMF installable as a Python package with injectable dependencies, so the SME Platform imports it and provides its own store, config, reference data, and event sink. SRMF replaces the platform's `backend/app/agents/` directory entirely.

## Current State

SRMF is a standalone CLI tool with:
- File-based JSON storage (`srmf/store/file_store.py`)
- Static config from JSON files (`srmf/conf/risk_framework.json`, `source_catalog.json`, `prompts.json`)
- Global LLM/embeddings singletons created from env vars (`srmf/llm.py`)
- Global BrightData MCP singleton with process-wide circuit breaker (`srmf/tools/brightdata_mcp.py`)
- Global HTTP client (`srmf/http.py`)
- Import-time `.env` loading and hardcoded paths (`srmf/config.py`)
- CLI-coupled orchestration (`srmf/cli.py`)
- Implicit event model via observability callbacks (`srmf/observability.py`)
- Singleton assessment files in `data/assessments/` (no run isolation)

## Target State

SRMF as an importable async Python package with:
- One public entry point: `SrmfService.run_assessment(request, event_sink) -> AssessmentResult`
- All dependencies injected via `RuntimeServices`
- Config and reference data frozen per-run via snapshots
- Typed event stream for platform SSE bridging
- Explicit error taxonomy
- Run-scoped persistence keyed by `run_id`
- CLI preserved as a thin adapter over the same service API

---

## Architecture: Three Integration Interfaces

Three interfaces reflect three distinct data lifecycles:

| Interface | Content | Lifecycle | Snapshot strategy |
|---|---|---|---|
| `ConfigProvider` | Risk framework, source catalog, entity resolution config | Admin edits via dashboard | Frozen **by value** per run |
| `PromptProvider` | Agent system prompts (7 agents) | Admin edits / A/B testing | Frozen **by value** per run |
| `ReferenceDataProvider` | CPI, ILAB, TIP, UFLPA, WGI, EPI, GSI, ITUC, child labor, sanctions XML, UK modern slavery | Automated refresh jobs | Frozen **by versioned manifest** per run |
| `AssessmentStore` | Findings, scores, report, entity profile, pipeline input | Per-run, mutable | Keyed by `run_id` |

### ConfigProvider

Produces an immutable `AssessmentConfigSnapshot` at assessment start:

```python
class ConfigProvider(Protocol):
    async def create_snapshot(self) -> AssessmentConfigSnapshot: ...

@dataclass(frozen=True)
class AssessmentConfigSnapshot:
    risk_framework: RiskFramework
    source_catalog: SourceTrustCatalog
    entity_resolution_config: EntityResolutionConfig
    snapshot_id: str                           # hash for auditability
    framework_version: str
```

**Validation at snapshot creation**: structural compatibility check rejects unsupported indicator types, missing required fields, or unknown scoring modes with `ConfigurationError`. Additive-safe changes (weight tweaks, band adjustments, new trust tiers) pass silently.

**Default implementation**: `FileConfigProvider` loads from JSON files (current behavior for CLI).

**Platform implementation**: `PlatformConfigProvider` reads from PostgreSQL admin-managed tables.

### PromptProvider

Separate from ConfigProvider because prompts have a different operational lifecycle — they're more likely to be A/B tested, tenant-customized, or edited independently from framework/catalog settings.

```python
class PromptProvider(Protocol):
    async def create_snapshot(self) -> PromptSnapshot: ...

@dataclass(frozen=True)
class PromptSnapshot:
    prompts: dict[str, str]                    # agent_name -> prompt text
    prompt_hashes: dict[str, str]              # per-agent hash for auditability
    snapshot_id: str
```

**Default implementation**: `FilePromptProvider` loads from `prompts.json` (current behavior).

**Platform implementation**: `PlatformPromptProvider` reads from admin-managed DB tables, supports per-tenant overrides and A/B testing.

### ReferenceDataProvider

Resolves a versioned manifest at assessment start, then serves data from those frozen paths:

```python
class ReferenceDataProvider(Protocol):
    async def resolve_snapshot(self) -> ReferenceDataSnapshot: ...
    async def cpi_data(self, snapshot: ReferenceDataSnapshot) -> CpiData: ...
    async def ilab_data(self, snapshot: ReferenceDataSnapshot) -> IlabData: ...
    async def tip_data(self, snapshot: ReferenceDataSnapshot) -> TipIndex: ...
    async def uflpa_data(self, snapshot: ReferenceDataSnapshot) -> UflpaData: ...
    async def wgi_data(self, snapshot: ReferenceDataSnapshot) -> WgiIndex: ...
    async def epi_data(self, snapshot: ReferenceDataSnapshot) -> EpiIndex: ...
    async def gsi_data(self, snapshot: ReferenceDataSnapshot) -> GsiIndex: ...
    async def ituc_data(self, snapshot: ReferenceDataSnapshot) -> ItucIndex: ...
    async def child_labor_data(self, snapshot: ReferenceDataSnapshot) -> ChildLaborIndex: ...
    async def sanctions_path(self, snapshot: ReferenceDataSnapshot, list_name: str) -> Path: ...
    async def modern_slavery_statements(self, snapshot: ReferenceDataSnapshot, org_name: str) -> list[dict]: ...

@dataclass(frozen=True)
class ReferenceDataSnapshot:
    curated_version: str                       # e.g., "2026-03-24"
    sanctions_bundle_version: str              # e.g., "2026-03-24T020000Z"
    modern_slavery_version: str                # e.g., "2025"
    resolved_paths: dict[str, Path]            # category -> resolved directory
```

**Default implementation**: `FileReferenceDataProvider` reads from `data/curated/`, `data/cache/`, `data/uk_modern_slavery/` (current behavior).

**Platform implementation**: `MountedReferenceDataProvider` reads from `/opt/srmf-data/` volume with versioned directories and `active` symlinks.

### AssessmentStore

Per-run mutable storage for assessment artifacts:

```python
class AssessmentStore(Protocol):
    # Generic collection-based persistence (findings, identified_persons, page_cache)
    async def persist(self, run_id: str, collection: str, key: str, data: dict) -> None: ...
    async def fetch(self, run_id: str, collection: str, key: str) -> dict | None: ...
    async def fetch_all(self, run_id: str, collection: str) -> list[dict]: ...

    # Typed artifact methods (run-scoped, mutable)
    async def save_entity_profile(self, run_id: str, profile: dict) -> None: ...
    async def get_entity_profile(self, run_id: str) -> dict | None: ...
    async def save_scoring_outcome(self, run_id: str, outcome: dict) -> None: ...
    async def get_scoring_outcome(self, run_id: str) -> dict | None: ...
    async def save_report(self, run_id: str, report: dict) -> None: ...
    async def get_report(self, run_id: str) -> dict | None: ...
    async def save_pipeline_input(self, run_id: str, inp: dict) -> None: ...
    async def get_pipeline_input(self, run_id: str) -> dict | None: ...
```

Note: `risk_framework()` and `source_trust_catalog()` are **not** on `AssessmentStore`. They belong to `ConfigProvider` and are accessed via the frozen `AssessmentConfigSnapshot`. This separation is critical — config is read-only and snapshotted per run; assessment artifacts are mutable and keyed by `run_id`.

**Documented collections SRMF expects**: `findings`, `identified_persons`, `page_cache`.

**Default implementation**: `FileAssessmentStore` writes to `data/assessments/{run_id}/` (replaces current flat-file singleton).

**Platform implementation**: `PostgresAssessmentStore` decomposes blobs into normalized 3NF tables (findings, finding_themes, theme_scores, red_flags, red_flag_themes, entity_profiles, identified_persons, reports).

---

## Public API Surface

### Entry point: `srmf/service.py`

```python
class SrmfService:
    def __init__(
        self,
        settings: SrmfSettings,
        assessment_store: AssessmentStore,
        config_provider: ConfigProvider,
        prompt_provider: PromptProvider,
        reference_data_provider: ReferenceDataProvider,
        llm_provider: LlmProvider,
        http_client: httpx.AsyncClient,
        brightdata_client: BrightDataClient | None = None,
    ) -> None: ...

    async def run_assessment(
        self,
        request: AssessmentRequest,
        event_sink: EventSink | None = None,
    ) -> AssessmentResult: ...
```

### Request / Response models

```python
@dataclass
class AssessmentRequest:
    supplier_name: str
    country_code: str
    run_id: str
    sector: str | None = None
    options: AssessmentOptions | None = None

@dataclass
class AssessmentOptions:
    include_findings: bool = False         # attach full findings list to result
    max_tool_budget: int | None = None
    recursion_limit: int | None = None

@dataclass(frozen=True)
class AssessmentResult:
    run_id: str
    schema_version: str = "1"
    report_markdown: str = ""
    report_json: dict = field(default_factory=dict)
    scoring_outcome: ScoringOutcome | None = None
    entity_profile: dict = field(default_factory=dict)
    findings_count: int = 0
    findings: list[dict] = field(default_factory=list)   # populated only if include_findings=True
    warnings: list[str] = field(default_factory=list)     # non-fatal degradations
    run_metadata: RunMetadata | None = None
    config_snapshot_id: str = ""                          # for audit trail
    reference_data_versions: dict[str, str] = field(default_factory=dict)

@dataclass(frozen=True)
class ScoringOutcome:
    composite_score: float
    traffic_light: str                     # GREEN | AMBER | RED
    confidence_grade: str                  # A | B | C | D
    theme_scores: dict[str, ThemeScore]
    red_flags: list[RedFlag]
    research_gaps: list[str] = field(default_factory=list)

@dataclass(frozen=True)
class RunMetadata:
    duration_seconds: float
    token_usage: dict[str, float]           # prompt_tokens, completion_tokens, total_cost
    tool_call_counts: dict[str, int]       # tool_name -> call count
    nodes_executed: list[str]
    failed_sources: list[str] = field(default_factory=list)
```

### LlmProvider

```python
class LlmProvider(Protocol):
    def get_llm(self, model: str | None = None, **kwargs) -> BaseChatModel: ...
    def get_embeddings(self) -> Embeddings | None: ...
```

**Default implementation**: wraps current `srmf/llm.py` functions.

**Platform implementation**: provides platform-configured LLM clients (potentially with tenant-specific API keys, rate limits, model routing).

### BrightDataClient

```python
class BrightDataClient(Protocol):
    async def scrape(self, url: str) -> str: ...
    async def scrape_batch(self, urls: list[str]) -> str: ...
    async def search(self, query: str) -> str: ...
    async def search_batch(self, queries: list[str]) -> str: ...
```

**Default implementation**: wraps current `srmf/tools/brightdata_mcp.py` global functions.

**Platform implementation**: can inject platform-managed MCP connection, or disable web scraping entirely for certain tenants.

---

## Event System

### EventSink protocol

```python
class EventSink(Protocol):
    async def emit(self, event: AssessmentEvent) -> None: ...
```

### Typed events

```python
@dataclass
class AssessmentEvent:
    run_id: str
    event_type: str = ""
    timestamp: float = 0.0                     # Unix epoch via time.time(), auto-set in __post_init__
    schema_version: str = "1"                  # bump on breaking event contract changes
    def to_dict(self) -> dict: ...             # dataclasses.asdict() for JSON serialization

@dataclass
class AssessmentStarted(AssessmentEvent):
    event_type: str = "assessment_started"
    supplier_name: str = ""
    country_code: str = ""

@dataclass
class NodeStarted(AssessmentEvent):
    event_type: str = "node_started"
    node_name: str = ""

@dataclass
class NodeCompleted(AssessmentEvent):
    event_type: str = "node_completed"
    node_name: str = ""
    duration_seconds: float = 0.0

@dataclass
class ToolCalled(AssessmentEvent):
    event_type: str = "tool_called"
    tool_name: str = ""
    node_name: str = ""
    args: str = ""                             # stringified tool arguments

@dataclass
class ToolCompleted(AssessmentEvent):
    event_type: str = "tool_completed"
    tool_name: str = ""
    node_name: str = ""
    result_preview: str = ""                   # truncated string preview of tool output

@dataclass
class ToolFailed(AssessmentEvent):
    event_type: str = "tool_failed"
    tool_name: str = ""
    node_name: str = ""
    error: str = ""

@dataclass
class LlmCompleted(AssessmentEvent):
    event_type: str = "llm_completed"
    node_name: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    elapsed_seconds: float = 0.0
    model: str = ""
    content: str = ""                          # LLM response text (reasoning + reply)
    tool_calls: list[dict] = field(default_factory=list)

@dataclass
class RunWarning(AssessmentEvent):
    event_type: str = "run_warning"
    message: str = ""
    context: dict = field(default_factory=dict) # structured metadata (e.g., fallback info)

@dataclass
class RunCompleted(AssessmentEvent):
    event_type: str = "run_completed"
    duration_seconds: float = 0.0
    findings_count: int = 0                    # scoring outcome available via AssessmentResult

@dataclass
class RunFailed(AssessmentEvent):
    event_type: str = "run_failed"
    error_type: str = ""                       # exception class name
    error_message: str = ""

@dataclass
class RunCancelled(AssessmentEvent):
    event_type: str = "run_cancelled"
    reason: str = "unknown"                    # platform determines specific reason externally
```

CLI adapts these events to Rich rendering. Platform adapts to SSE/DB persistence.

---

## Error Taxonomy

```python
class SrmfError(Exception):
    """Base SRMF error."""

class ConfigurationError(SrmfError):
    """Invalid or incompatible configuration (framework, prompts, settings)."""

class ExternalServiceError(SrmfError):
    """External API/service failure (BrightData, OpenSanctions, LLM provider)."""

class AssessmentExecutionError(SrmfError):
    """Fatal error during graph execution."""
```

**Failure semantics:**

| Error type | Fatal? | Retriable? | Platform action |
|---|---|---|---|
| `ConfigurationError` | Yes | No | Fix config, re-run |
| `ExternalServiceError` | Depends | Usually yes | ARQ retry with backoff |
| `AssessmentExecutionError` | Yes | Maybe | Log, alert, manual review |
| Non-fatal degradation | No | N/A | Captured in `result.warnings` |

Currently swallowed exceptions in `pre_compute.py` and broad `ValueError` catches in `runner.py` must be converted to explicit error types or structured warnings.

### Cancellation Semantics

v1 provides basic cancellation support for ARQ job cancellation:

- **Do not swallow `CancelledError`** — let it propagate through the graph
- **Emit a `RunCancelled` event** via `EventSink` if possible before exiting
- **Run status is platform-owned** — SRMF does not manage run lifecycle status (started/completed/failed/cancelled). The platform's ARQ task wrapper reads the event or caught exception and updates the `assessment_runs` row accordingly. `AssessmentStore` only stores assessment artifacts, not job status.
- **Partial state retained** — partial findings/scores written before cancellation remain in `AssessmentStore` for debugging

v2 (deferred): cooperative cancellation token checked between graph nodes for platform-driven stop semantics.

---

## Settings

### `SrmfSettings`

Replaces **all 40+ import-time env var reads** in `config.py`. Currently `import srmf.config` triggers `load_dotenv()` and reads `os.environ` for every setting — this clobbers the platform's environment.

```python
@dataclass
class SrmfSettings:
    # LLM
    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    llm_model: str = "minimax/minimax-m2.7"
    llm_reasoning_effort: str = ""
    llm_fallback_model: str = ""

    # Per-agent LLM models (default to llm_model)
    identity_llm_model: str = ""
    adverse_media_llm_model: str = ""
    disclosure_llm_model: str = ""
    gap_filler_llm_model: str = ""
    scoring_llm_model: str = ""
    narrative_llm_model: str = ""
    summarize_model: str = ""
    summarize_base_url: str = ""
    summarize_api_key: str = ""
    summarize_reasoning_effort: str = ""

    # Embeddings
    embedding_base_url: str = ""
    embedding_api_key: str = ""
    embedding_model: str = "qwen/qwen3-embedding-8b"

    # External services
    opensanctions_base_url: str = "http://192.168.144.47:8002"
    brightdata_mcp_url: str = ""
    companies_house_api_key: str = ""

    # Per-agent step limits
    identity_max_steps: int = 80
    adverse_media_max_steps: int = 60
    disclosure_max_steps: int = 50
    gap_filler_max_steps: int = 30
    scoring_max_steps: int = 20
    narrative_max_steps: int = 15

    # Per-agent external call budgets
    identity_external_budget: int = 12
    adverse_media_external_budget: int = 10
    disclosure_external_budget: int = 8
    gap_filler_external_budget: int = 5

    # Data paths
    data_dir: Path = Path("data")                  # CLI default: repo-local
    config_dir: Path = Path("srmf/conf")           # CLI default: package-local
    curated_data_dir: Path | None = None           # None = use package default

    # Graph execution
    graph_max_iterations: int = 2
    pre_compute_timeout: float = 30.0

    # HTTP client
    httpx_max_connections: int = 10
    httpx_connect_timeout: float = 5.0
    httpx_read_timeout: float = 15.0

    # BrightData circuit breaker
    brightdata_max_connect_failures: int = 3

    # Scrape fallback
    scrape_fallback_timeout: float = 10.0
    scrape_fallback_max_content_length: int = 50000

    # Logging
    log_level: str = "INFO"
    log_dir: Path | None = None

    @classmethod
    def from_env(cls) -> "SrmfSettings":
        """Build from os.environ. Called by CLI bootstrap only — never by library consumers."""
        return cls(
            openrouter_api_key=os.environ.get("OPENROUTER_API_KEY", ""),
            llm_model=os.environ.get("LLM_MODEL", "minimax/minimax-m2.7"),
            # ... all env vars mapped here (same defaults as current config.py)
        )
```

**Key rules:**
- `import srmf.settings` has **zero side effects** — no `load_dotenv()`, no `os.environ` reads
- `SrmfSettings.from_env()` is a convenience for CLI only
- Platform constructs `SrmfSettings(...)` directly from its own config system
- `config.py` is deleted or reduced to pure constants (URLs, file paths) with no env reads
- Every module that currently does `from srmf.config import LLM_MODEL` switches to reading from the `SrmfSettings` instance passed through `RuntimeServices` / `ToolDeps`

---

## Data Architecture

### Four data categories, three deployment strategies

| Category | Size | Update cadence | Deployment | Refresh mechanism |
|---|---|---|---|---|
| `data/curated/` | 1.4MB | Annual | MinIO -> shared volume (same as sanctions/modern slavery) | ARQ periodic job or manual refresh |
| `data/cache/` (sanctions XML) | 170MB | Daily-weekly | MinIO -> shared volume | ARQ periodic job + atomic symlink swap |
| `data/uk_modern_slavery/` | 87MB | Annual | MinIO -> shared volume | ARQ periodic job + atomic symlink swap |
| `data/sources/` | 21MB | Never at runtime | MinIO archive only | Not mounted into workers |

### Platform data layout

```
MinIO (source of truth)                    Worker volume (/opt/srmf-data/)
───────────────────────                    ────────────────────────────────

srmf-reference/                            /opt/srmf-data/           (mounted volume)
  curated/                                     curated/
    2026-03-24/                                  versions/
      cpi_data.json                                2026-03-24/
      ilab_goods.json                                cpi_data.json
      ...                                           ilab_goods.json
  sanctions/                                         ...
    2026-03-23T020000Z/                          active -> versions/2026-03-24/
      sdn_advanced.xml                         sanctions/
      manifest.json                            versions/
    2026-03-24T020000Z/                          2026-03-24T020000Z/
      ...                                          sdn_advanced.xml
  uk_modern_slavery/                               eu_sanctions.xml
    2025/                                          uk_sanctions.xml
      StatementSummaries2020.csv                   manifest.json
      ...                                      active -> versions/2026-03-24T020000Z/
    2026/                                    uk_modern_slavery/
      ...                                      versions/
                                                   2025/
                                                     StatementSummaries2020.csv
                                                     ...
                                               active -> versions/2025/
```

### docker-compose wiring

```yaml
services:
  worker:
    volumes:
      - srmf-data:/opt/srmf-data    # all reference data: curated, sanctions, modern slavery
    environment:
      - SRMF_DATA_DIR=/opt/srmf-data

  data-refresh:
    volumes:
      - srmf-data:/opt/srmf-data
    # Periodic: downloads from sources, uploads to MinIO, syncs to volume, swaps symlinks

volumes:
  srmf-data:
    # Contains: curated/active, sanctions/active, uk_modern_slavery/active
    # Each with versions/ subdirectory and atomic symlink swap
```

### Refresh flow (atomic, no downtime)

1. ARQ periodic job triggers (e.g., daily 2am for sanctions)
2. Downloads new files from source URLs (OFAC, EU, UK)
3. Validates (file sizes, well-formed XML/CSV)
4. Uploads versioned bundle to MinIO: `srmf-reference/sanctions/2026-03-25T020000Z/`
5. Syncs from MinIO to `/opt/srmf-data/sanctions/versions/2026-03-25T020000Z/`
6. Atomically swaps symlink: `ln -sfn .../2026-03-25T020000Z active`
7. Running assessments continue reading previously resolved version
8. Next assessment resolves new `active` version at start

### Auditability

Each `assessment_runs` row stores:
- `config_snapshot_id` — hash of framework + catalog + prompts
- `framework_version`
- `prompt_hashes` — per-agent
- `curated_data_version`
- `sanctions_bundle_version`
- `modern_slavery_version`
- `srmf_package_version`

---

## Packaging

### `pyproject.toml`

```toml
[project]
name = "srmf"
version = "1.0.0"
description = "Supplier Risk Management Framework"
requires-python = ">=3.11"
dependencies = [
    "langgraph>=0.2",
    "langchain-openai>=0.3",
    "langchain-core>=0.3",
    "pydantic>=2.0",
    "httpx>=0.27",
    "thefuzz>=0.22",
    "rich>=13.0",
    # ... remaining deps from requirements.txt
]

[project.optional-dependencies]
cli = ["rich>=13.0", "click>=8.0"]
dev = ["pytest>=8.0", "pytest-asyncio>=0.24"]

[project.scripts]
srmf = "srmf.cli:cli"

[tool.setuptools.package-data]
srmf = ["conf/*.json"]

# Curated data (data/curated/) is NOT packaged — it lives on the mounted
# volume in platform deployments and at data/curated/ for standalone CLI.
# SrmfSettings.data_dir resolves the path at runtime.
```

### Install methods

```bash
# Platform: git dependency
pip install "srmf @ git+ssh://git@github.com/rwadud/srmf.git@v1.0.0"

# Local development: editable install
pip install -e /path/to/srmf

# Standalone CLI
pip install -e ".[cli,dev]"
```

---

## Files to Change

### New files

| File | Purpose |
|---|---|
| `pyproject.toml` | Package definition |
| `srmf/service.py` | Public API: `SrmfService.run_assessment()` |
| `srmf/settings.py` | `SrmfSettings` dataclass |
| `srmf/interfaces.py` | Protocol definitions: `ConfigProvider`, `PromptProvider`, `ReferenceDataProvider`, `AssessmentStore`, `LlmProvider`, `BrightDataClient`, `EventSink` |
| `srmf/events.py` | Typed event models |
| `srmf/exceptions.py` | Error taxonomy |
| `srmf/store/file_assessment_store.py` | Run-scoped file store (replaces singleton paths) |
| `srmf/providers/file_config.py` | `FileConfigProvider` (loads from JSON) |
| `srmf/providers/file_prompts.py` | `FilePromptProvider` (loads from prompts.json) |
| `srmf/providers/file_reference.py` | `FileReferenceDataProvider` (loads from data dirs) |
| `srmf/run_context.py` | `RunContext` — carries run_id, config/prompt/reference snapshots through graph into ToolDeps |
| `srmf/providers/default_llm.py` | `DefaultLlmProvider` (wraps current `llm.py`) |
| `srmf/providers/default_brightdata.py` | `DefaultBrightDataClient` (wraps current `brightdata_mcp.py`) |

### Modified files

| File | Changes |
|---|---|
| `srmf/config.py` | Remove `load_dotenv()`, remove global constants, delegate to `SrmfSettings` |
| `srmf/cli.py` | Thin adapter: construct default providers, call `SrmfService`, render events via Rich |
| `srmf/llm.py` | Keep functions but remove global caches; functions become methods on `DefaultLlmProvider` |
| `srmf/http.py` | Remove global singleton; HTTP client injected via `RuntimeServices` |
| `srmf/store/base.py` | Split into `ConfigProvider` + `ReferenceDataProvider` + `AssessmentStore` protocols |
| `srmf/store/file_store.py` | Refactor into `FileAssessmentStore` with run-scoped directories |
| `srmf/store/__init__.py` | Remove global store export |
| `srmf/tools/deps.py` | `ToolDeps` receives providers instead of raw objects; add `run_id` and `settings` |
| `srmf/tools/brightdata_mcp.py` | Wrap globals behind `DefaultBrightDataClient` |
| `srmf/agents/runner.py` | Use injected `LlmProvider` instead of `get_llm()` |
| `srmf/agents/identity_agent.py` | Remove direct `get_llm()` fallback call; use injected provider |
| `srmf/agents/scoring_agent.py` | Same: remove direct `get_llm()` fallback |
| `srmf/agents/narrative_agent.py` | Same: remove direct `get_llm()` fallback |
| `srmf/agents/prompts.py` | Load prompts via `ConfigSnapshot` instead of direct file read |
| `srmf/agents/graph.py` | Accept `RuntimeServices` instead of constructing deps internally |
| `srmf/agents/state.py` | Add `run_id` to graph state metadata |
| `srmf/agents/pre_compute.py` | Use `ReferenceDataProvider` instead of direct store methods |
| `srmf/observability.py` | Emit typed events via `EventSink` instead of ad-hoc dicts |

### Tool dependency rewiring

Tools that currently read config or reference data via `DataStore` will need their dependency injection updated to use the new providers via `ToolDeps`. Business logic stays the same, but the data access path changes:

| Tool | Current access | New access |
|---|---|---|
| `srmf/tools/scoring.py` | `store.risk_framework()` | `config_snapshot.risk_framework` via `ToolDeps` |
| `srmf/tools/source_catalog.py` | `store.source_trust_catalog()` | `config_snapshot.source_catalog` via `ToolDeps` |
| `srmf/tools/findings.py` | `store.risk_framework()` for validation | `config_snapshot.risk_framework` via `ToolDeps` |
| `srmf/tools/country_indices.py` | `store.cpi_data()`, etc. | `reference_data_provider` via `ToolDeps` |
| `srmf/tools/cpi.py` | `store.cpi_raw_data()` | `reference_data_provider` via `ToolDeps` |
| `srmf/tools/forced_labor.py` | `store.ilab_data()`, `store.uflpa_data()` | `reference_data_provider` via `ToolDeps` |
| `srmf/tools/modern_slavery.py` | Direct CSV file reads | `reference_data_provider` via `ToolDeps` |
| `srmf/tools/sanctions_files.py` | `store` for XML paths | `reference_data_provider` via `ToolDeps` |
| `srmf/tools/screening.py` | `store` for UFLPA fallback | `reference_data_provider` via `ToolDeps` |
| `srmf/tools/summarize.py` | `store` for page cache | `assessment_store` (page_cache is per-run) |

This is a wide but mechanical change — each tool swaps its data source from `store.xxx()` to the appropriate provider, with no business logic changes.

### Truly unchanged files

- `srmf/conf/*.json` — static defaults remain for CLI/standalone mode
- `data/curated/*.json` — remain as default data source
- `srmf/agents/graph.py` topology — node structure, edges, parallelism stay the same
- `srmf/tools/base.py` — `ToolResult` envelope unchanged
- `srmf/tools/brightdata.py` — search/scrape tool business logic unchanged
- `srmf/tools/opencorporates.py` — OC tool business logic unchanged
- `srmf/tools/opensanctions.py` — OpenSanctions tool business logic unchanged
- `srmf/tools/gleif.py` — GLEIF tool business logic unchanged
- `srmf/tools/report.py` — report rendering logic unchanged
- `srmf/tools/entity_resolver.py` — entity resolution logic unchanged

---

## Execution Order

### Phase 1: Packaging & Settings (no behavior change)

1. Add `pyproject.toml`
2. Create `srmf/settings.py` with `SrmfSettings`
3. Move `load_dotenv()` from `config.py` to CLI bootstrap
4. Replace `config.py` constants with `SrmfSettings` defaults
5. Verify: `pip install -e .` works, `python -m srmf` still works, all tests pass

### Phase 2: Injectable Providers (internal refactor)

6. Create `srmf/interfaces.py` with all Protocol definitions
7. Create default provider implementations in `srmf/providers/`
8. Wrap `llm.py` functions into `DefaultLlmProvider`
9. Wrap `brightdata_mcp.py` globals into `DefaultBrightDataClient`
10. Remove global HTTP client singleton
11. Fix 3 agent files that call `get_llm()` directly
12. Update `ToolDeps` to receive providers
13. Verify: all tests pass, CLI behavior unchanged

### Phase 3a: Introduce Snapshots & Adapter Shims (bridge)

14. Define `ConfigProvider`, `PromptProvider`, `ReferenceDataProvider`, `AssessmentStore` protocols in `srmf/interfaces.py`
15. Implement `FileConfigProvider`, `FilePromptProvider`, `FileReferenceDataProvider`, `FileAssessmentStore`
16. Create `LegacyDataStoreAdapter` — wraps new providers behind the old `DataStore` interface so existing tool call sites keep working during transition
17. `FileAssessmentStore` writes to `data/assessments/{run_id}/` instead of flat files
18. Remove `clear_run_state()` global wipe; replace with run-scoped cleanup
19. Add snapshot creation (by-value for config/prompts, by-manifest for reference data)
20. Add snapshot validation (reject incompatible framework changes)
21. Verify: all tests pass via legacy adapter, CLI behavior unchanged

### Phase 3b: Migrate Tool & Agent Call Sites

22. Introduce `RunContext` — carries `run_id`, `config_snapshot`, `prompt_snapshot`, `reference_snapshot` through the graph into `ToolDeps`
23. Update `ToolDeps` to carry `RunContext` instead of raw store for config/reference access
24. Migrate tools that read config/reference data off `DataStore` onto providers (see "Tool dependency rewiring" table above)
25. Update `pre_compute.py` to use `ReferenceDataProvider`
26. Update `agents/prompts.py` to load from `PromptSnapshot`
27. Verify: all tests pass using new providers directly

### Phase 3c: Remove Legacy DataStore

28. Remove `LegacyDataStoreAdapter`
29. Remove old `DataStore` abstract class from `store/base.py`
30. Remove `store/file_store.py` (replaced by `FileAssessmentStore` + `FileConfigProvider` + `FileReferenceDataProvider`)
31. Remove `store/__init__.py` global export
32. Verify: all tests pass, no references to old `DataStore` remain

### Phase 4: Public API (service extraction)

33. Create `srmf/service.py` with `SrmfService`
34. Define `AssessmentRequest`, `AssessmentResult`, `RunMetadata`
35. Move graph orchestration from `cli.py` into `SrmfService.run_assessment()`
36. Thin `cli.py` to: parse args -> construct defaults -> call service -> render output
37. Add `schema_version` to result
38. Verify: `srmf assess "Dangote Cement" --country ng` produces identical output

### Phase 5: Events & Errors (observability)

39. Create `srmf/events.py` with typed event models (including `schema_version` on base event)
40. Create `srmf/exceptions.py` with error hierarchy
41. Replace ad-hoc event dicts in `observability.py` with typed events
42. Adapt CLI to consume typed events for Rich rendering
43. Convert swallowed exceptions to structured warnings or explicit errors
44. Add basic cancellation support (propagate `CancelledError`, emit `RunCancelled`, mark run cancelled)
45. Verify: CLI displays same progress output, events are well-typed

### Phase 6: Testing, Compatibility & Documentation

46. **Per-phase regression tests** — each phase must leave existing tests passing before proceeding
47. **Provider unit tests** — test each default provider implementation independently
48. **Snapshot tests** — verify config snapshot creation, validation, and rejection of incompatible changes
49. **Integration test** — mock platform adapter imports SRMF, constructs providers, runs assessment end-to-end
50. **Migration test** — verify existing `data/assessments/` flat files can be read by new run-scoped store (or document that old format is abandoned)
51. **CLI parity test** — `srmf assess` produces identical output to pre-refactor baseline
52. Document: public API, provider interfaces, event schema, error types, data directory contract
53. Tag `v1.0.0`

---

## Phase Dependencies

```
Phase 1 (packaging)
  |
Phase 2 (providers)
  |
Phase 3a (snapshots + adapter shims)
  |
Phase 3b (migrate call sites)
  |
Phase 3c (remove legacy DataStore)
  |
Phase 4 (service API)
  |
Phase 5 (events/errors)  -- can partially overlap with Phase 4
  |
Phase 6 (testing/compat/docs)
```

Phases 1-2 can partially overlap. Phase 3a-3c is sequential (each builds on prior). Phase 4 depends on Phase 3c. Phase 5 can run in parallel with Phase 4. Phase 6 is last. Tests run after every phase — not just at the end.

---

## Platform-Side Work (out of scope for SRMF, documented for reference)

After SRMF reaches v1.0.0, the platform team builds:

1. `PlatformConfigProvider` — reads admin-managed config from PostgreSQL
2. `MountedReferenceDataProvider` — reads from `/opt/srmf-data/` volume
3. `PostgresAssessmentStore` — decomposes SRMF blobs into 3NF tables
4. `PlatformEventSink` — bridges SRMF events to SSE channel
5. `PlatformLlmProvider` — platform-managed LLM routing
6. ARQ task wrapper — enqueues and manages assessment jobs
7. Data refresh jobs — sanctions daily, curated/modern slavery annually
8. docker-compose updates — srmf-data volume, worker env vars
9. DB migrations — assessment_runs, findings, theme_scores, red_flags, entity_profiles, reports
10. API endpoints — trigger assessment, stream progress, get results

### Platform 3NF schema (target)

```sql
assessment_runs (id, supplier_id, run_id, status, started_at, completed_at,
                 overall_score, risk_band, confidence_grade,
                 config_snapshot_id, framework_version, prompt_hashes,
                 curated_version, sanctions_version, modern_slavery_version,
                 srmf_version, duration_seconds, token_usage)

findings (id, run_id, source_document_id, claim, evidence_text,
          confidence, sentiment, created_at)

finding_themes (finding_id, theme_id)

theme_scores (id, run_id, theme_id, raw_score, weighted_score,
              data_quality, justification)

red_flags (id, run_id, trigger, evidence, severity)

red_flag_themes (red_flag_id, theme_id)

entity_profiles (id, run_id, supplier_id, registered_name, jurisdiction,
                 company_number, incorporation_date, status)

identified_persons (id, entity_profile_id, name, role, source)

source_documents (id, run_id, source_id, url, content_hash, fetched_at)

reports (id, run_id, markdown_text, json_data, sanctions_alert,
         edd_required, generated_at)

-- Reference tables (admin-managed)
themes (id, name, weight, description)
data_sources (id, name, tier, trust_score, url_pattern)
```

---

## Change Propagation: SRMF -> Platform

```
SRMF change type         Platform impact              Action required
─────────────────        ─────────────────            ─────────────────
Internal only            None                         Bump pip pin, rebuild
(bug fix, tool tweak)

Adapter-affecting        Update adapter code          Bump pin + PR to update
(store method added,                                  adapter/sink/provider
new event type)

Contract-breaking        Update adapter + API +       Bump pin + migration +
(result schema change,   possibly frontend            coordinated release
new required config)
```

### Development workflow

1. SRMF dev merges change, tags release (e.g., `v1.1.0`)
2. Platform dev updates dependency pin in `requirements.txt`
3. CI: `docker compose build backend worker` (pip installs new SRMF)
4. CI: integration tests verify adapter compatibility
5. Deploy: `docker compose up -d` — new workers use updated SRMF

### Local development

```bash
# In platform repo, use editable install for rapid iteration
pip install -e /path/to/srmf
# Changes to SRMF code reflected immediately, no rebuild needed
```

---

## Risks & Mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Import-time `.env` in config.py pollutes host app | Platform env vars overwritten | Move `load_dotenv()` to CLI-only bootstrap (Phase 1) |
| `clear_run_state()` wipes concurrent run data | Data loss | Replace with run-scoped directories (Phase 3) |
| Agent files bypass injection (`get_llm()` direct calls) | Platform can't control LLM routing | Fix 3 files: identity, scoring, narrative agents (Phase 2) |
| `persist/fetch/all` too generic for SQL | Platform adapter guesswork | Document expected collections and key patterns (Phase 3) |
| Mid-refresh file overwrite corrupts running assessment | Corrupt results | Versioned directories + atomic symlink swap |
| Process-wide BrightData circuit breaker | One bad run degrades others | Acceptable for single-worker ARQ; encapsulate for future (Phase 2) |
| Breaking SRMF changes without platform coordination | Runtime failures | Semver + schema_version + integration tests in platform CI |
| Large reference data (170MB+ sanctions) in package | Bloated installs | Keep out of package; mounted volume in platform |

---

## What Does NOT Change

- `python -m srmf` / `srmf assess` CLI works standalone
- File-backed local mode for developers
- Graph topology in `agents/graph.py` (node structure, edges, parallelism)
- Tool result envelope (`ToolResult` from `tools/base.py`)
- Agent prompt content (only how prompts are loaded)
- Curated data JSON files (remain as default source of truth)
- Tool business logic (scoring algorithms, search parsing, entity resolution, report rendering) — only data access paths change
