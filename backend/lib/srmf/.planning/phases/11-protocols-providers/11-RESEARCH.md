# Phase 11: Protocols & Providers - Research

**Researched:** 2026-03-25
**Domain:** Dependency injection via Python typing.Protocol, provider pattern, singleton elimination
**Confidence:** HIGH

## Summary

Phase 11 introduces 7 typed Protocol interfaces in `srmf/interfaces.py` and their default implementations in `srmf/providers/`, wraps existing singleton code (LLM, HTTP, BrightData) behind those interfaces, eliminates all module-level global state, and fixes the 7 agent DI bypasses where `_build_fallback` directly imports `get_llm`. The entire phase is an internal refactor -- no business logic changes, no external dependencies, no new third-party libraries.

The codebase is well-positioned for this work. Phase 10 already delivered `SrmfSettings` (frozen dataclass tree), `ToolDeps` (frozen DI container for tools), and eliminated import-time side effects. The existing patterns -- frozen dataclasses, function-based DI via `llm_factory`, `AgentContext` carrying shared state -- provide clear extension points. The `DataStore` ABC and `FileDataStore` serve as the source of truth for what the new providers need to replicate.

**Primary recommendation:** Build protocols bottom-up (interfaces.py first, then implementations, then wiring), test each protocol with `isinstance` checks, and fix agent DI bypasses last since they depend on having `LlmProvider` wired through `AgentContext`.

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions
- **D-01:** All 7 Protocols in `srmf/interfaces.py` per PROV-01
- **D-02:** All 6 default implementations in a `srmf/providers/` sub-package: `providers/__init__.py`, `providers/config.py`, `providers/prompts.py`, `providers/reference_data.py`, `providers/store.py`, `providers/llm.py`, `providers/brightdata.py`
- **D-03:** Kill all module-level caches entirely -- no `_llm_cache`, no `_summarize_instance`, no `_embeddings_instance`, no `_client` singleton, no BrightData module globals. Provider instance IS the cache boundary. Fresh instances per provider construction.
- **D-04:** Cache within DefaultLlmProvider by full client config (model + api_key + base_url), not just model name. Fixes Codex review finding that caches ignore settings identity.
- **D-05:** Phase 11 defines EventSink Protocol in interfaces.py AND builds a NullEventSink default (silently discards all events). Wire NullEventSink through DI so no Optional[EventSink] checks needed. Phase 15 adds typed event dataclasses and real CliEventSink.
- **D-06:** Phase 11 builds AssessmentStore Protocol + thin FileAssessmentStore wrapping current DataStore file I/O behavior (no run_id isolation yet). Phase 12 evolves it with run_id-keyed directories (DATA-03) and RunContext (DATA-04).
- **D-07:** 3-method LlmProvider Protocol: `get_llm(model=None) -> BaseChatModel`, `get_summarize_llm() -> BaseChatModel`, `get_embeddings() -> Embeddings | None`
- **D-08:** DefaultLlmProvider stores LlmSettings only (not AgentSettings). Creates ChatOpenAI instances using create_llm() helper from stripped llm.py.
- **D-09:** All 11 typed methods on ReferenceDataProvider (one per data source). FileReferenceDataProvider wraps current file-loading code. Phase 12 adds snapshot resolution logic only.
- **D-10:** AgentContext gets `llm_provider: LlmProvider` field. All 7 agent `_build_fallback` paths call `ctx.llm_provider.get_llm(fallback_model)` instead of `from srmf.llm import get_llm`.
- **D-11:** Factory function `build_default_services(settings: SrmfSettings) -> RuntimeServices` constructs all default providers from settings. CLI calls the factory, passes RuntimeServices to build_graph().
- **D-12:** BrightDataClient Protocol matches current public API: `scrape(url)`, `scrape_batch(urls)`, `search(query, engine, geo_location)`, `search_batch(queries)`. Internal details stay in DefaultBrightDataClient.
- **D-13:** ConfigProvider and PromptProvider kept as separate Protocols.
- **D-14:** `srmf/llm.py` -- remove singleton functions, keep `create_llm()`, `create_embeddings()`, `_reasoning_kwargs()` as helpers.
- **D-15:** `srmf/http.py` -- remove `get_http_client()` and `reset_http_client()` singletons. Keep client construction logic as helper. CLI constructs httpx.AsyncClient from settings.
- **D-16:** `srmf/tools/brightdata_mcp.py` -- strip module globals. Keep internal helpers.
- **D-17:** No HttpClient Protocol. Pass `httpx.AsyncClient` directly.
- **D-18:** `RuntimeServices` is a `@dataclass(frozen=True)` holding all 7 providers + httpx.AsyncClient + SrmfSettings.
- **D-19:** All 7 Protocols get `@runtime_checkable`. Tests verify isinstance for each default impl.
- **D-20:** DataStore coexists. Not modified or removed -- that is Phase 13.

### Claude's Discretion
- Plan sequencing and task breakdown
- Exact field names on RuntimeServices dataclass
- Whether cosine_similarity_top_k stays in llm.py or moves to a math utility
- Internal caching strategy within DefaultLlmProvider and DefaultBrightDataClient
- How ToolDeps evolves in Phase 11 vs later phases

### Deferred Ideas (OUT OF SCOPE)
- ExternalServiceError, AssessmentExecutionError -- Phase 14
- RunContext carrying run_id + snapshots through graph -- Phase 12
- LegacyDataStoreAdapter bridge -- Phase 12
- Tool migration from DataStore to providers -- Phase 13
- DataStore ABC removal -- Phase 13
- Typed event dataclasses (11 events) -- Phase 15
- CliEventSink with Rich rendering -- Phase 15
- Cooperative cancellation token -- deferred per REQUIREMENTS.md
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| PROV-01 | 7 Protocol definitions in srmf/interfaces.py: ConfigProvider, PromptProvider, ReferenceDataProvider, AssessmentStore, LlmProvider, BrightDataClient, EventSink | Protocol patterns documented below; method signatures derived from existing DataStore ABC + llm.py + brightdata_mcp.py public API |
| PROV-02 | Default file-based implementations: FileConfigProvider, FilePromptProvider, FileReferenceDataProvider, FileAssessmentStore | Implementation wraps existing FileDataStore methods; code examples below show delegation pattern |
| PROV-03 | Default wrapper implementations: DefaultLlmProvider (wraps llm.py), DefaultBrightDataClient (wraps brightdata_mcp.py) | Singleton elimination pattern documented; cache-by-config-key strategy for LlmProvider |
| PROV-04 | All global singletons replaced with injected provider instances; all 7 agent DI bypasses fixed | All 9 import sites mapped (7 agents + cli.py + tools/summarize.py); AgentContext extension pattern documented |
</phase_requirements>

## Project Constraints (from CLAUDE.md)

- **Spike before implement**: Verify unfamiliar APIs with throwaway test scripts before implementing
- **SOLID + DRY**: Single responsibility per module, dependency inversion via Protocol/dataclass, no `deps: Any` duck typing
- **Frozen dataclasses for DI containers**: ToolDeps, Toolsets, SrmfSettings all use `@dataclass(frozen=True)` -- RuntimeServices must follow
- **typing.Protocol for interfaces**: stdlib-only, no third-party deps for new abstractions (v2.0 constraint)
- **No runtime metaprogramming**: No `type()`, `setattr()` hacks
- **Intentional exception handling**: Catch narrowest exception
- **Tests must print actual results** when `--show-output` is passed
- **No Co-Authored-By lines in commits**: Hook strips them
- **External AI review expected**: Write clean code first time

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| typing.Protocol | stdlib (3.12) | Interface definitions | Project convention; zero-dep requirement for v2.0 abstractions |
| dataclasses | stdlib (3.12) | Frozen DI containers (RuntimeServices) | Project convention for ToolDeps, Toolsets, SrmfSettings |
| langchain-openai | 0.2+ (installed) | ChatOpenAI, OpenAIEmbeddings types | Already used by create_llm(), create_embeddings() |
| langchain-core | 0.3+ (installed) | BaseChatModel, Embeddings base types | Return types for LlmProvider methods |
| httpx | 0.27+ (installed) | HTTP client (passed directly, no Protocol) | D-17: httpx.AsyncClient is already an abstraction |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| langchain-mcp-adapters | 0.1+ (installed) | MCP client for BrightData | Used internally by DefaultBrightDataClient |
| pytest | 8.0+ (installed) | Test framework | Provider isinstance and behavior tests |
| pytest-asyncio | 0.23+ (installed) | Async test support | All provider methods are async |

No new packages needed. Phase 11 uses only stdlib + already-installed packages.

## Architecture Patterns

### Recommended Project Structure

```
srmf/
├── interfaces.py              # 7 @runtime_checkable Protocol classes (NEW)
├── providers/                 # Default implementations (NEW)
│   ├── __init__.py            # Re-exports all default providers + build_default_services()
│   ├── config.py              # FileConfigProvider
│   ├── prompts.py             # FilePromptProvider
│   ├── reference_data.py      # FileReferenceDataProvider
│   ├── store.py               # FileAssessmentStore
│   ├── llm.py                 # DefaultLlmProvider
│   └── brightdata.py          # DefaultBrightDataClient + NullBrightDataClient
├── llm.py                     # MODIFIED: remove singletons, keep create_llm/create_embeddings helpers
├── http.py                    # MODIFIED: remove singleton, keep fetch() and construction helper
├── tools/
│   └── brightdata_mcp.py      # MODIFIED: strip module globals, keep internal helpers
├── agents/
│   ├── runner.py              # MODIFIED: AgentContext gets llm_provider field
│   ├── graph.py               # MODIFIED: accept RuntimeServices
│   ├── identity_agent.py      # MODIFIED: fix _build_fallback DI bypass
│   ├── adverse_media_agent.py # MODIFIED: fix _build_fallback DI bypass
│   ├── disclosure_agent.py    # MODIFIED: fix _build_fallback DI bypass
│   ├── gap_filler_agent.py    # MODIFIED: fix _build_fallback DI bypass
│   ├── scoring_agent.py       # MODIFIED: fix _build_fallback DI bypass
│   ├── narrative_agent.py     # MODIFIED: fix _build_fallback DI bypass
│   └── research_agent.py      # MODIFIED: fix _build_fallback DI bypass
└── cli.py                     # MODIFIED: construct RuntimeServices, pass to build_graph
```

### Pattern 1: Protocol + runtime_checkable

**What:** Define interfaces as `typing.Protocol` classes with `@runtime_checkable` decorator. Default implementations are plain classes that satisfy the structural subtyping contract without explicit inheritance.

**When to use:** Every provider interface in this phase.

**Example:**
```python
# srmf/interfaces.py
from __future__ import annotations
from typing import Protocol, runtime_checkable
from langchain_core.language_models import BaseChatModel
from langchain_core.embeddings import Embeddings

@runtime_checkable
class LlmProvider(Protocol):
    def get_llm(self, model: str | None = None) -> BaseChatModel: ...
    def get_summarize_llm(self) -> BaseChatModel: ...
    def get_embeddings(self) -> Embeddings | None: ...
```

**Verified behavior (Python 3.12):** `isinstance(DefaultLlmProvider(...), LlmProvider)` returns True via structural subtyping. `@runtime_checkable` only checks method names exist at isinstance time -- it does not check argument types or return types. This is sufficient for the tests D-19 requires.

**Important caveat:** `@runtime_checkable` isinstance checks only verify that the required method names exist as attributes. They do NOT check signatures or return types. For thorough validation, pair isinstance tests with behavioral tests that call the methods.

### Pattern 2: Frozen Dataclass DI Container

**What:** `RuntimeServices` as a `@dataclass(frozen=True)` holding all providers, consistent with existing `ToolDeps`, `Toolsets`, and `SrmfSettings`.

**Example:**
```python
# srmf/providers/__init__.py
from dataclasses import dataclass
import httpx
from srmf.interfaces import (
    ConfigProvider, PromptProvider, ReferenceDataProvider,
    AssessmentStore, LlmProvider, BrightDataClient, EventSink,
)
from srmf.settings import SrmfSettings

@dataclass(frozen=True)
class RuntimeServices:
    config_provider: ConfigProvider
    prompt_provider: PromptProvider
    reference_data_provider: ReferenceDataProvider
    assessment_store: AssessmentStore
    llm_provider: LlmProvider
    brightdata_client: BrightDataClient
    event_sink: EventSink
    http_client: httpx.AsyncClient
    settings: SrmfSettings
```

### Pattern 3: Provider Wraps Existing Logic (Delegation)

**What:** Default providers delegate to existing helper functions rather than duplicating logic. `DefaultLlmProvider` calls `create_llm()` from `srmf/llm.py`. `DefaultBrightDataClient` moves the module-global state into instance attributes.

**When to use:** All wrapper implementations (PROV-03).

**Example:**
```python
# srmf/providers/llm.py
from srmf.llm import create_llm, create_embeddings, _reasoning_kwargs
from srmf.settings import LlmSettings

class DefaultLlmProvider:
    def __init__(self, settings: LlmSettings) -> None:
        self._settings = settings
        self._cache: dict[tuple[str, str, str], ChatOpenAI] = {}  # (model, key, base_url)

    def get_llm(self, model: str | None = None) -> ChatOpenAI:
        s = self._settings
        model = model or s.model
        cache_key = (model, s.openrouter_api_key, s.openrouter_base_url)
        if cache_key not in self._cache:
            self._cache[cache_key] = create_llm(
                LlmSettings(
                    openrouter_api_key=s.openrouter_api_key,
                    openrouter_base_url=s.openrouter_base_url,
                    model=model,
                    reasoning_effort=s.reasoning_effort,
                )
            )
        return self._cache[cache_key]
```

### Pattern 4: Agent DI Bypass Fix

**What:** Replace `from srmf.llm import get_llm` in `_build_fallback` closures with `ctx.llm_provider.get_llm(fallback_model)`.

**Current pattern (all 7 agents):**
```python
async def _build_fallback(ctx: AgentContext, failed_inv: Invocation, exc: Exception) -> Invocation:
    # ...
    from srmf.llm import get_llm  # <-- DI bypass
    llm = get_llm(settings.llm, settings.llm.fallback_model)
    # ...
```

**Target pattern:**
```python
async def _build_fallback(ctx: AgentContext, failed_inv: Invocation, exc: Exception) -> Invocation:
    # ...
    llm = ctx.llm_provider.get_llm(settings.llm.fallback_model)
    # ...
```

**Requires:** AgentContext to gain an `llm_provider` field. All 7 agent wrappers already construct AgentContext -- just add the field.

### Anti-Patterns to Avoid

- **Inheriting from Protocol:** Default implementations must NOT inherit from the Protocol class. Use structural subtyping only. Inheriting from Protocol makes the class abstract and unusable.
- **Optional providers:** Do NOT use `Optional[EventSink]` and add None-checks everywhere. Instead, always wire a NullEventSink (D-05). Same for BrightDataClient when disabled -- use a NullBrightDataClient that raises BrightDataError.
- **Circular imports from interfaces.py:** The interfaces module will import types from langchain_core (BaseChatModel, Embeddings) and from srmf/store/base.py (accessor classes). Use `from __future__ import annotations` and TYPE_CHECKING guards if needed.
- **Over-abstracting DataStore:** Phase 11 does NOT modify or replace DataStore (D-20). The new providers coexist alongside it. Do not try to bridge them yet -- that is Phase 12-13 work.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Interface definitions | ABC classes | typing.Protocol | Project convention; structural subtyping avoids inheritance hierarchy; stdlib-only |
| DI container | Service locator / registry | Frozen dataclass (RuntimeServices) | Project convention; immutable, typed, no dynamic lookup |
| LLM client caching | Custom cache manager | Dict keyed by (model, api_key, base_url) tuple | Simple, covers the Codex finding about settings identity |
| Null implementations | Optional + None checks | NullEventSink / NullBrightDataClient | Null object pattern eliminates conditional branches |
| HTTP client abstraction | HttpClient Protocol | Pass httpx.AsyncClient directly (D-17) | httpx is already an abstraction; wrapping adds nothing |

## Common Pitfalls

### Pitfall 1: Protocol Import Cycles
**What goes wrong:** `interfaces.py` imports types from `srmf/store/base.py` (RiskFramework, SourceTrustCatalog, etc.) and `langchain_core` (BaseChatModel, Embeddings). Provider files import from `interfaces.py`. Circular import if not careful.
**Why it happens:** Protocol definitions need return type annotations; implementations need the protocols.
**How to avoid:** Use `from __future__ import annotations` in all files. Put type-only imports under `TYPE_CHECKING` guard. interfaces.py should import as few srmf modules as possible -- accessor types from store/base.py are fine since that module has no srmf imports beyond pydantic.
**Warning signs:** ImportError at module load time.

### Pitfall 2: runtime_checkable Limitations
**What goes wrong:** `isinstance(impl, Protocol)` returns True even if method signatures are wrong (wrong arg count, wrong return type). Test passes but runtime breaks.
**Why it happens:** `@runtime_checkable` only checks method name existence, not signatures.
**How to avoid:** Pair isinstance tests with behavioral tests that actually call each method. Don't rely solely on isinstance for correctness verification.
**Warning signs:** isinstance passes but actual usage fails with TypeError.

### Pitfall 3: LLM Cache Key Collision
**What goes wrong:** Two different LLM configurations (same model name, different API key) share a cached instance.
**Why it happens:** Cache keyed only by model name (the current bug per Codex review).
**How to avoid:** Cache key must be the full tuple: (model, api_key, base_url). D-04 mandates this.
**Warning signs:** Tests with different API keys returning the same instance.

### Pitfall 4: BrightData asyncio.Lock Lifecycle
**What goes wrong:** Moving module-level `asyncio.Lock` into a class instance creates a new lock per instance. If multiple DefaultBrightDataClient instances exist, the double-checked locking pattern breaks.
**Why it happens:** Lock is per-instance instead of per-connection-target.
**How to avoid:** In practice only one DefaultBrightDataClient instance should exist (held by RuntimeServices). Document this. The lock protects the MCP client connection within the single instance.
**Warning signs:** Multiple concurrent MCP connections opening.

### Pitfall 5: Forgetting Non-Agent get_llm Consumers
**What goes wrong:** Agent DI bypasses are fixed but cli.py and tools/summarize.py still import from srmf.llm.
**Why it happens:** Focus on the 7 agent files in _build_fallback, missing the other import sites.
**How to avoid:** Full grep audit (done below). cli.py switches to using RuntimeServices. tools/summarize.py imports `cosine_similarity_top_k` which is a pure function (no singleton) -- this import is fine to keep.
**Warning signs:** Module-level `from srmf.llm import get_llm` still present after phase completion.

### Pitfall 6: Breaking Existing Tests
**What goes wrong:** 614 existing tests break because they depend on module-level singleton functions.
**Why it happens:** Tests call `get_llm()`, `get_http_client()`, `reset_llm()` etc. directly.
**How to avoid:** Keep the helper functions in llm.py/http.py temporarily with deprecation comments, OR update test fixtures to construct providers. Check which tests import singleton functions before removing them.
**Warning signs:** Mass test failures after removing singleton functions.

## Code Examples

### Full Protocol Set (interfaces.py skeleton)

```python
# srmf/interfaces.py
from __future__ import annotations

from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel

from srmf.store.base import (
    ChildLaborIndex, CpiData, EpiIndex, GsiIndex, IlabData,
    ItucIndex, ModernSlaveryUkData, RiskFramework,
    SourceTrustCatalog, TipIndex, UflpaData, WgiIndex,
    PipelineInput, ScoringOutcome,
)


@runtime_checkable
class ConfigProvider(Protocol):
    async def risk_framework(self) -> RiskFramework: ...
    async def source_trust_catalog(self) -> SourceTrustCatalog: ...
    async def entity_resolution_config(self) -> dict: ...


@runtime_checkable
class PromptProvider(Protocol):
    async def load_prompts(self) -> dict[str, str]: ...


@runtime_checkable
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


@runtime_checkable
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
    async def clear_run_state(self) -> None: ...


@runtime_checkable
class LlmProvider(Protocol):
    def get_llm(self, model: str | None = None) -> BaseChatModel: ...
    def get_summarize_llm(self) -> BaseChatModel: ...
    def get_embeddings(self) -> Embeddings | None: ...


@runtime_checkable
class BrightDataClient(Protocol):
    async def scrape(self, url: str) -> str: ...
    async def scrape_batch(self, urls: list[str]) -> str: ...
    async def search(
        self, query: str, engine: str = "google",
        geo_location: str | None = None,
    ) -> dict: ...
    async def search_batch(self, queries: list[dict]) -> str: ...


@runtime_checkable
class EventSink(Protocol):
    async def emit(self, event: dict) -> None: ...
```

### NullEventSink (providers/__init__.py or separate file)

```python
class NullEventSink:
    """Silently discards all events. Default for CLI and tests."""
    async def emit(self, event: dict) -> None:
        pass
```

### AgentContext Extension

```python
# srmf/agents/runner.py -- modified AgentContext
@dataclass
class AgentContext:
    state: dict
    toolsets: Any
    store: Any
    llm_factory: Any
    emit: Any
    tracker: UsageTracker | None
    llm_provider: Any = None  # LlmProvider -- Any to avoid import cycle
```

### CLI Wiring with RuntimeServices

```python
# In cli.py _run_assessment():
from srmf.providers import build_default_services, RuntimeServices

settings = SrmfSettings.from_env()
services = build_default_services(settings)
graph = build_graph(services=services)
```

## Singleton Elimination Map

Complete inventory of all module-level mutable state to eliminate:

| File | Global Variable | Elimination Strategy |
|------|----------------|---------------------|
| `srmf/llm.py` | `_llm_cache: dict` | Move to DefaultLlmProvider instance cache |
| `srmf/llm.py` | `_summarize_instance: ChatOpenAI \| None` | Move to DefaultLlmProvider instance |
| `srmf/llm.py` | `_embeddings_instance: OpenAIEmbeddings \| None` | Move to DefaultLlmProvider instance |
| `srmf/http.py` | `_client: httpx.AsyncClient \| None` | CLI constructs client from HttpSettings directly |
| `srmf/tools/brightdata_mcp.py` | `_mcp_client: MultiServerMCPClient \| None` | Move to DefaultBrightDataClient instance |
| `srmf/tools/brightdata_mcp.py` | `_tool_map: dict \| None` | Move to DefaultBrightDataClient instance |
| `srmf/tools/brightdata_mcp.py` | `_init_lock: asyncio.Lock \| None` | Move to DefaultBrightDataClient instance |
| `srmf/tools/brightdata_mcp.py` | `_connect_failures: int` | Move to DefaultBrightDataClient instance |
| `srmf/tools/brightdata_mcp.py` | `_bd_settings: BrightDataSettings` | Move to DefaultBrightDataClient constructor param |
| `srmf/store/__init__.py` | `_store: DataStore \| None` | Remove singleton; pass store explicitly (coexists per D-20) |

## Import Site Map (all get_llm / singleton consumers)

### Agent _build_fallback bypasses (7 files -- all identical pattern):
1. `srmf/agents/identity_agent.py:107` -- `from srmf.llm import get_llm`
2. `srmf/agents/adverse_media_agent.py:97` -- `from srmf.llm import get_llm`
3. `srmf/agents/disclosure_agent.py:97` -- `from srmf.llm import get_llm`
4. `srmf/agents/gap_filler_agent.py:137` -- `from srmf.llm import get_llm`
5. `srmf/agents/scoring_agent.py:77` -- `from srmf.llm import get_llm`
6. `srmf/agents/narrative_agent.py:114` -- `from srmf.llm import get_llm`
7. `srmf/agents/research_agent.py:154` -- `from srmf.llm import get_llm`

### CLI singleton consumers:
8. `srmf/cli.py:33` -- `from srmf.llm import get_embeddings, get_llm, get_summarize_llm`
9. `srmf/cli.py:32` -- `from srmf.http import get_http_client`

### Non-singleton imports (KEEP -- pure functions):
- `srmf/tools/summarize.py:13` -- `from srmf.llm import cosine_similarity_top_k` (pure math, no state)
- `srmf/tools/opensanctions.py:5` -- `from srmf.http import fetch` (utility function, no singleton)
- `srmf/tools/gleif.py:10` -- `from srmf.http import fetch` (utility function, no singleton)

### BrightData consumers (currently call module functions directly):
- `srmf/tools/brightdata.py:10` -- imports brightdata_scrape, brightdata_search, etc.
- `srmf/tools/modern_slavery.py:8` -- imports BrightDataError, brightdata_scrape
- `srmf/tools/opencorporates.py:21` -- imports BrightDataError, brightdata_scrape
- `srmf/tools/scrape.py:13` -- imports brightdata_scrape, BrightDataError, etc.

**Note on BrightData tool consumers:** These tools currently call module-level functions from brightdata_mcp.py. In Phase 11, the DefaultBrightDataClient wraps these functions behind the Protocol. However, the tool call sites themselves (brightdata.py, scrape.py, etc.) are NOT migrated in Phase 11 -- they continue calling the module functions which now delegate to the DefaultBrightDataClient instance configured at startup. The full tool migration to providers is Phase 13 work (D-20).

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| ABC with explicit inheritance | typing.Protocol structural subtyping | Python 3.8+ | No inheritance needed; isinstance works via @runtime_checkable |
| Module-level singletons | Instance-scoped providers in frozen dataclass | This phase | Testable, no global state, concurrent-safe |
| Direct import for fallback LLM | DI via AgentContext.llm_provider | This phase | All 7 agents use injected provider |

## Open Questions

1. **cosine_similarity_top_k location**
   - What we know: Pure function in `srmf/llm.py` using numpy. No state, no singletons.
   - What's unclear: Whether to keep in llm.py or move to a math utility module.
   - Recommendation: Keep in llm.py for now -- it is imported only by summarize.py and moving it adds churn with no benefit. Can move later if llm.py scope feels wrong.

2. **ToolDeps evolution in Phase 11**
   - What we know: Integration plan step 12 says "Update ToolDeps to receive providers" in Phase 2 scope. CONTEXT.md (D-20) says DataStore coexists.
   - What's unclear: How much ToolDeps changes in Phase 11 vs Phase 12-13.
   - Recommendation: Do NOT add provider fields to ToolDeps in Phase 11. ToolDeps continues receiving concrete LLM/embeddings instances (created by the provider). The provider injection point is at the CLI/graph level. ToolDeps migration is Phase 12-13 work aligned with RunContext.

3. **brightdata_mcp.py module functions**
   - What we know: Tools import module-level functions (brightdata_scrape, etc.). DefaultBrightDataClient wraps these.
   - What's unclear: Whether module functions should delegate to a global DefaultBrightDataClient or be replaced entirely.
   - Recommendation: Strip module globals, keep internal helpers (_normalize_tool_output, _is_captcha_page, etc.). Module functions become thin wrappers that tools still call. The registry's `configure()` call switches from setting module globals to setting up the DefaultBrightDataClient instance. Full migration of tool call sites to use the BrightDataClient Protocol directly is Phase 13.

4. **Store singleton in store/__init__.py**
   - What we know: `_store` global + `get_store()`/`set_store()` functions exist.
   - What's unclear: Whether to remove in Phase 11 or keep until Phase 13.
   - Recommendation: Keep `set_store()`/`get_store()` in Phase 11 since DataStore coexists (D-20). CLI still constructs FileDataStore and passes it through. The singleton pattern is less harmful here since it is explicitly set, not lazily created.

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 8.0+ with pytest-asyncio 0.23+ |
| Config file | pyproject.toml [tool.pytest.ini_options] |
| Quick run command | `.venv/bin/python -m pytest tests/ -q -x` |
| Full suite command | `.venv/bin/python -m pytest tests/ -q` |

### Phase Requirements -> Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| PROV-01 | 7 Protocols importable with no side effects | unit | `.venv/bin/python -m pytest tests/test_interfaces.py -q -x` | Wave 0 |
| PROV-01 | All 7 Protocols are @runtime_checkable | unit | `.venv/bin/python -m pytest tests/test_interfaces.py -q -x` | Wave 0 |
| PROV-02 | FileConfigProvider isinstance(ConfigProvider) | unit | `.venv/bin/python -m pytest tests/test_providers.py -q -x` | Wave 0 |
| PROV-02 | FilePromptProvider isinstance(PromptProvider) | unit | `.venv/bin/python -m pytest tests/test_providers.py -q -x` | Wave 0 |
| PROV-02 | FileReferenceDataProvider isinstance(ReferenceDataProvider) | unit | `.venv/bin/python -m pytest tests/test_providers.py -q -x` | Wave 0 |
| PROV-02 | FileAssessmentStore isinstance(AssessmentStore) | unit | `.venv/bin/python -m pytest tests/test_providers.py -q -x` | Wave 0 |
| PROV-02 | FileConfigProvider loads risk_framework.json correctly | unit | `.venv/bin/python -m pytest tests/test_providers.py -q -x` | Wave 0 |
| PROV-03 | DefaultLlmProvider isinstance(LlmProvider) | unit | `.venv/bin/python -m pytest tests/test_providers.py -q -x` | Wave 0 |
| PROV-03 | DefaultBrightDataClient isinstance(BrightDataClient) | unit | `.venv/bin/python -m pytest tests/test_providers.py -q -x` | Wave 0 |
| PROV-03 | DefaultLlmProvider caches by (model, api_key, base_url) | unit | `.venv/bin/python -m pytest tests/test_providers.py::test_llm_cache_by_config -q -x` | Wave 0 |
| PROV-04 | grep for `get_llm` in srmf/agents/ returns 0 hits | smoke | `grep -r "get_llm" srmf/agents/ \|\| true` | Manual check |
| PROV-04 | No module-level singletons in llm.py, http.py, brightdata_mcp.py | smoke | `grep -n "^_.*=" srmf/llm.py srmf/http.py srmf/tools/brightdata_mcp.py` | Manual check |
| PROV-04 | All 614 existing tests still pass | regression | `.venv/bin/python -m pytest tests/ -q` | Existing |

### Sampling Rate
- **Per task commit:** `.venv/bin/python -m pytest tests/ -q -x`
- **Per wave merge:** `.venv/bin/python -m pytest tests/ -q`
- **Phase gate:** Full suite green before `/gsd:verify-work`

### Wave 0 Gaps
- [ ] `tests/test_interfaces.py` -- covers PROV-01 (Protocol importability, runtime_checkable checks)
- [ ] `tests/test_providers.py` -- covers PROV-02, PROV-03 (isinstance checks, behavioral tests for each default provider)

## Sources

### Primary (HIGH confidence)
- **Python 3.12 stdlib** -- typing.Protocol, @runtime_checkable behavior verified via live spike on Python 3.12.3
- **Existing codebase** -- all patterns, import sites, singleton locations verified via direct code reading

### Secondary (MEDIUM confidence)
- **docs/INTEGRATION_PLAN.md** -- target architecture for protocol definitions, provider layout, execution order
- **Phase 10 CONTEXT.md** -- SrmfSettings structure confirmed delivered

### Tertiary (LOW confidence)
- None -- all findings verified against codebase

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH -- all stdlib + already-installed packages, verified on target Python 3.12.3
- Architecture: HIGH -- extends established project patterns (frozen dataclasses, Protocol, AgentContext)
- Pitfalls: HIGH -- derived from direct code reading and import site analysis
- Import site map: HIGH -- grep-verified against current codebase

**Research date:** 2026-03-25
**Valid until:** 2026-04-25 (stable; no external dependency changes expected)
