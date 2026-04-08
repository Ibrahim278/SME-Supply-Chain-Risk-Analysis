# Stack Research

**Domain:** Python package integration readiness (injectable DI, typed events, public service API)
**Researched:** 2026-03-24
**Confidence:** HIGH -- all versions verified against installed packages; patterns confirmed with official docs

## Scope

This research covers ONLY stack additions/changes needed for the v2.0 Integration Readiness milestone. The existing validated stack (LangGraph 1.1.2, LangChain 1.2.x, langchain-openai 1.1.11, httpx 0.28.1, Pydantic 2.12.5, Click 8.3.1, Rich 14.3.3) is locked and NOT re-researched.

Focus areas:
1. Python packaging (`pyproject.toml`, editable installs, package data)
2. Protocol-based dependency injection
3. Typed event system
4. Configuration snapshot/freezing patterns
5. Settings management (replacing import-time env reads)
6. Run-scoped persistence

---

## Recommended Stack Additions

### Packaging

| Technology | Version | Purpose | Why Recommended |
|------------|---------|---------|-----------------|
| setuptools | >=68.0 | Build backend | Already available in Python 3.12 stdlib toolchain. The project needs `package-data` for JSON config files (`srmf/conf/*.json`) and a `[project.scripts]` entry point -- both are first-class in setuptools. No plugins, hooks, or advanced features needed. Hatchling is modern but adds a build dependency for zero benefit here. |
| importlib.resources | stdlib | Package data access | Python 3.12 stdlib. `files("srmf.conf").joinpath("risk_framework.json")` gives a `Traversable` that works whether installed as editable, wheel, or zip. Replaces `Path(__file__).parent / "conf"` which breaks in non-editable installs. |

**Why setuptools over hatchling:** This project has no C extensions, no build hooks, no version derivation from VCS, and no need for plugins. setuptools handles `[tool.setuptools.package-data]` with zero configuration. Adding hatchling means adding a build dependency that every installer must download. setuptools is already in pip's bootstrap -- zero marginal cost.

**Why NOT flit or poetry-core:** flit does not support `package-data` configuration. poetry-core uses a different metadata format that would require maintaining a poetry.lock alongside requirements.txt. Neither adds value for this use case.

### Settings Management

| Technology | Version | Purpose | Why Recommended |
|------------|---------|---------|-----------------|
| `dataclasses` (stdlib) | stdlib | `SrmfSettings` container | Already used for `ToolDeps`. A plain `@dataclass` with a `@classmethod from_env()` is the right pattern: zero validation overhead, explicit construction, no import-time side effects. The integration plan already specifies this exact approach. |

**Why NOT pydantic-settings:** `pydantic-settings` 2.13.1 IS installed (transitive via `mcp`), but using `BaseSettings` would auto-read environment variables on construction -- the exact behavior we are eliminating. `SrmfSettings` must NOT read env vars unless `from_env()` is explicitly called. A plain dataclass with explicit `@classmethod from_env(cls) -> SrmfSettings` is safer and more intentional. Platform callers construct `SrmfSettings(openrouter_api_key=..., ...)` directly from their own config system.

**Why NOT attrs:** The project uses stdlib dataclasses everywhere (`ToolDeps`, `UsageTracker`). Adding attrs for one class is gratuitous. attrs' `frozen=True` and `validators` offer nothing beyond what stdlib `dataclass(frozen=False)` + explicit validation provides.

### Protocol-Based DI

| Technology | Version | Purpose | Why Recommended |
|------------|---------|---------|-----------------|
| `typing.Protocol` | stdlib (Python 3.12) | Interface definitions for all providers | Structural subtyping (duck typing with static checking). Platform implementations do NOT need to inherit from SRMF base classes -- they just need to implement the right method signatures. This is the standard Python pattern for cross-package DI boundaries. |

**Why Protocol over ABC:** The existing codebase uses ABC for `DataStore` and `ToolBase`. ABCs are correct for `ToolBase` (internal hierarchy with shared helper methods like `success()`/`failure()`). But for cross-package provider interfaces (`ConfigProvider`, `AssessmentStore`, `EventSink`), Protocol is better because:
- Platform implementations do NOT import from SRMF's class hierarchy
- No registration/metaclass overhead
- mypy validates structural conformance without runtime `isinstance()` checks
- Standard Python pattern for library-to-consumer contracts

**Implementation detail:** Use `@runtime_checkable` on Protocols IF runtime `isinstance()` checks are needed (e.g., validating that a platform-provided store satisfies the contract at startup). Otherwise, leave them as static-only Protocols for zero overhead.

### Typed Event System

| Technology | Version | Purpose | Why Recommended |
|------------|---------|---------|-----------------|
| `dataclasses` (stdlib) | stdlib | Event models (`AssessmentStarted`, `NodeCompleted`, etc.) | Frozen dataclasses with `event_type` discriminator field. Simple, serializable, no validation overhead on the hot path. Events are emitted dozens of times per assessment -- Pydantic model overhead is unnecessary for internal-only data structures. |
| `typing.Protocol` | stdlib | `EventSink` interface | Single-method protocol: `async def emit(self, event: AssessmentEvent) -> None`. Platform provides SSE adapter; CLI provides Rich rendering adapter. |

**Why NOT Pydantic models for events:** Events are created internally, never deserialized from external input. Pydantic's runtime validation (type coercion, field validation) adds latency on the hot path for zero benefit. A frozen dataclass with `__post_init__` for timestamp defaulting is sufficient.

**Why NOT a third-party event library (e.g., blinker, pypubsub):** These add pub/sub routing, signal registration, and subscriber management. SRMF needs one thing: push events to a single sink. A Protocol with one method is simpler and has zero dependencies.

### Configuration Snapshots

| Technology | Version | Purpose | Why Recommended |
|------------|---------|---------|-----------------|
| `dataclasses` (stdlib) | stdlib | `AssessmentConfigSnapshot`, `PromptSnapshot`, `ReferenceDataSnapshot` as `@dataclass(frozen=True)` | Immutable by construction. `hashlib.sha256` on serialized content produces `snapshot_id` for audit trail. No library needed. |

**Why `dataclass(frozen=True)` over `pydantic.BaseModel(frozen=True)`:** Snapshot objects carry already-validated domain objects (`RiskFramework`, `SourceTrustCatalog`). Validation happened during snapshot creation. The frozen container just needs immutability, not re-validation. Pydantic's `model_config = ConfigDict(frozen=True)` works but adds serialization overhead on objects that are never sent over the wire.

**Caveat:** `frozen=True` does NOT make nested mutable objects immutable. A frozen dataclass containing a `dict` can still have that dict mutated. Prevention is by convention + snapshot creation that deep-copies mutable state. This is documented in PITFALLS.md.

### Run-Scoped Persistence

| Technology | Version | Purpose | Why Recommended |
|------------|---------|---------|-----------------|
| stdlib `pathlib` + `json` | stdlib | `FileAssessmentStore` writes to `data/assessments/{run_id}/` | Current `FileDataStore` already uses `pathlib` + `json` + `asyncio.to_thread()`. The new `FileAssessmentStore` just adds a `run_id` directory segment. No new dependencies. |
| `uuid` | stdlib | `run_id` generation (CLI default) | `uuid.uuid4().hex` for CLI-generated run IDs. Platform provides its own `run_id` from its job system. |

---

## Supporting Libraries (already installed, newly leveraged)

| Library | Installed Version | New Purpose | Notes |
|---------|-------------------|-------------|-------|
| `hashlib` (stdlib) | stdlib | Snapshot ID generation | `sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()[:16]` for audit trail |
| `importlib.resources` (stdlib) | stdlib | Package-internal config file access | `files("srmf").joinpath("conf", "risk_framework.json")` replaces `Path(__file__).parent / "conf"` |
| `copy` (stdlib) | stdlib | Deep-copy mutable data for snapshots | `copy.deepcopy()` on config dicts before freezing into snapshots |
| `datetime` (stdlib) | stdlib | Event timestamps | `datetime.now(timezone.utc)` on every event |

---

## Development Tools (no changes)

| Tool | Purpose | Notes |
|------|---------|-------|
| pytest 8.x | Testing | Already installed. No new test deps needed. |
| pytest-asyncio 0.23.x | Async test support | Already installed. All new providers are async. |
| respx 0.21.x | HTTP mocking | Already installed. Useful for provider tests that mock external calls. |

---

## Installation

### pyproject.toml (new file)

```toml
[build-system]
requires = ["setuptools>=68.0"]
build-backend = "setuptools.build_meta"

[project]
name = "srmf"
version = "2.0.0"
description = "Supplier Risk Management Framework"
requires-python = ">=3.11"
dependencies = [
    "langchain-core>=1.2",
    "langchain-openai>=1.1",
    "langgraph>=1.1",
    "langgraph-prebuilt>=1.0",
    "langchain-mcp-adapters>=0.2",
    "mcp>=1.0",
    "pydantic>=2.0",
    "httpx>=0.27",
    "aiolimiter>=1.1",
    "thefuzz[speedup]>=0.20",
    "pycountry>=24.6",
    "python-dotenv>=1.0",
    "html2text>=2024.2",
    "pyyaml>=6.0",
    "numpy>=1.24",
    "pypdf>=4.0",
    "openpyxl>=3.1",
    "rich>=13.0",
    "click>=8.1",
]

[project.optional-dependencies]
dev = ["pytest>=8.0", "pytest-asyncio>=0.23", "respx>=0.21"]

[project.scripts]
srmf = "srmf.cli:cli"

[tool.setuptools.package-data]
srmf = ["conf/*.json"]

[tool.setuptools.packages.find]
include = ["srmf*"]
```

### Editable install

```bash
# Development (what we use)
pip install -e ".[dev]"

# Platform integration (git reference)
pip install "srmf @ git+ssh://git@github.com/rwadud/srmf.git@v2.0.0"

# Platform local dev (editable against SRMF checkout)
pip install -e /path/to/srmf
```

No new `pip install` commands needed for new libraries -- everything is stdlib.

---

## Alternatives Considered

| Recommended | Alternative | When to Use Alternative |
|-------------|-------------|-------------------------|
| setuptools (build backend) | hatchling | If project needed VCS-derived versioning (`hatch-vcs`), build hooks, or custom file selection plugins. Not needed here. |
| setuptools (build backend) | flit_core | If the project had no package-data needs and wanted minimal config. flit cannot configure `package-data` natively. |
| stdlib `dataclass` (for Settings) | pydantic-settings `BaseSettings` | If you WANT auto-env-var reading and `.env` loading on construction. We explicitly do NOT want that -- it causes the import-time side effects we are removing. |
| stdlib `dataclass` (for events) | Pydantic `BaseModel` | If events were deserialized from external sources and needed validation. Events are created internally -- validation is wasted cycles. |
| stdlib `dataclass(frozen=True)` (for snapshots) | `attrs` frozen classes | If you need validators on frozen attrs or `__slots__` for memory efficiency. Not worth adding a dependency for 3 snapshot classes. |
| `typing.Protocol` (for interfaces) | `abc.ABC` | For internal class hierarchies with shared implementation (like `ToolBase`). ABCs are wrong for cross-package contracts -- they create import coupling. |
| Manual constructor injection | `dependency-injector` framework | If the DI graph had 50+ components with complex scoping (request/session/singleton). SRMF has 7 injectable providers -- manual construction in 2 places (CLI bootstrap + platform bootstrap) is simpler than a framework. |

---

## What NOT to Use

| Avoid | Why | Use Instead |
|-------|-----|-------------|
| pydantic-settings `BaseSettings` for `SrmfSettings` | Reads env vars on construction by default. The entire point of this refactor is eliminating import-time env reads. Using `BaseSettings` re-introduces the problem in a different form. | Plain `@dataclass` with explicit `@classmethod from_env()` |
| `dependency-injector` or `inject` framework | Over-engineering for 7 providers. Adds decorator magic, container registration, and a learning curve. Manual constructor injection is transparent and debuggable. | Constructor injection in `SrmfService.__init__()` |
| `blinker` or `pypubsub` for events | Pub/sub routing and subscriber management are unnecessary. SRMF pushes events to exactly one sink. | `EventSink` Protocol with single `emit()` method |
| `pydantic.BaseModel` for events | Runtime validation overhead on hot path (dozens of events per assessment). Events are internally constructed, never from external input. | `@dataclass` with `__post_init__` for timestamp defaults |
| `attrs` for any new models | Not in the existing stack. Adding attrs alongside dataclasses and Pydantic models creates three competing patterns. | `@dataclass` for internal DTOs, `pydantic.BaseModel` at external boundaries (already the project pattern) |
| `typing_extensions` Protocol backport | Python 3.12 has `typing.Protocol` natively. The backport is only needed for Python 3.7 compatibility. `requires-python = ">=3.11"` means stdlib is sufficient. | `from typing import Protocol, runtime_checkable` |
| `frozendict` or `immutabledict` packages | Snapshot immutability is enforced by `dataclass(frozen=True)` + deep-copy on creation. Adding a frozen dict library for nested immutability is over-engineering -- convention + code review is sufficient. | `copy.deepcopy()` on mutable state before freezing into snapshot |
| `setuptools-scm` for versioning | Project uses explicit version strings (`"2.0.0"`) and git tags. Deriving version from VCS adds a build-time dependency and complexity. | Static `version = "2.0.0"` in `pyproject.toml` |

---

## Stack Patterns by Context

**For provider interfaces (ConfigProvider, AssessmentStore, EventSink, etc.):**
- Use `typing.Protocol` (not ABC)
- Add `@runtime_checkable` only if startup validation is needed
- All methods are `async def` (consistent with existing tool pattern)

**For snapshot containers (AssessmentConfigSnapshot, PromptSnapshot, ReferenceDataSnapshot):**
- Use `@dataclass(frozen=True)`
- Generate `snapshot_id` via `hashlib.sha256` at creation time
- Deep-copy mutable inputs before freezing

**For event models (AssessmentStarted, NodeCompleted, etc.):**
- Use `@dataclass` (NOT frozen -- `event_type` has class-level default, `timestamp` set in `__post_init__`)
- Base class `AssessmentEvent` with `run_id`, `timestamp`, `event_type`, `schema_version`
- Subclasses override `event_type` as class variable

**For settings (SrmfSettings):**
- Use `@dataclass` (NOT frozen -- platform may construct in stages)
- `@classmethod from_env()` reads `os.environ` -- called ONLY by CLI bootstrap
- Platform constructs directly: `SrmfSettings(openrouter_api_key=secrets["key"], ...)`

**For the public API (SrmfService):**
- Constructor injection: all providers passed to `__init__`
- Single public method: `async def run_assessment(request, event_sink) -> AssessmentResult`
- Request/result are `@dataclass` (result is `frozen=True`)

---

## Version Compatibility

| Package | Compatible With | Notes |
|---------|-----------------|-------|
| setuptools >=68.0 | Python >=3.11 | PEP 621 `[project]` table support. Available in system Python 3.12. |
| `typing.Protocol` | Python >=3.8 | But `@runtime_checkable` with all features stable from 3.12+. We target 3.11+. |
| `importlib.resources.files()` | Python >=3.9 | Stable in 3.12. The `files()` API replaces deprecated `open_binary()`/`read_text()`. |
| `dataclasses` | Python >=3.7 | `frozen=True`, `field(default_factory=...)` all stable. `slots=True` available from 3.10+. |
| LangGraph 1.1.2 | langchain-core >=1.2 | Already pinned and working. No changes needed. |
| Pydantic 2.12.5 | pydantic-settings 2.13.1 | Already installed as transitive dep. We do NOT use it directly. |

---

## Key Integration Points

### How `SrmfSettings` replaces `config.py`

Current `config.py` does `load_dotenv()` and 40+ `os.environ.get()` calls at import time. After refactor:
- `config.py` retains ONLY pure constants (API URL templates, HTTP defaults) -- zero env reads
- `SrmfSettings` is a dataclass with all configurable values as fields
- CLI calls `SrmfSettings.from_env()` at bootstrap
- Platform constructs `SrmfSettings(...)` directly
- All downstream code reads from the settings instance, not module-level constants

### How Protocols replace `DataStore` ABC

Current `DataStore` ABC mixes three concerns: config access, reference data access, and per-run artifact storage. After refactor:
- `ConfigProvider` Protocol: `create_snapshot() -> AssessmentConfigSnapshot`
- `PromptProvider` Protocol: `create_snapshot() -> PromptSnapshot`
- `ReferenceDataProvider` Protocol: `resolve_snapshot() -> ReferenceDataSnapshot` + data accessors
- `AssessmentStore` Protocol: `persist()`, `fetch()`, `fetch_all()` + typed artifact methods
- Default implementations (`File*`) wrap current `FileDataStore` logic
- Platform provides its own implementations (`Postgres*`, `Mounted*`, `Platform*`)

### How `EventSink` bridges to platform SSE

```python
# In srmf/interfaces.py
class EventSink(Protocol):
    async def emit(self, event: AssessmentEvent) -> None: ...

# CLI adapter (in srmf/cli.py)
class RichEventSink:
    async def emit(self, event: AssessmentEvent) -> None:
        # Render to Rich console (replaces current observability callbacks)

# Platform adapter (in platform code, NOT in SRMF)
class SseEventSink:
    async def emit(self, event: AssessmentEvent) -> None:
        # Push to SSE channel for frontend
```

---

## Sources

- [Python Packaging User Guide -- Writing pyproject.toml](https://packaging.python.org/en/latest/guides/writing-pyproject-toml/) -- pyproject.toml structure, `[project]` table, dependency specification
- [setuptools Data Files Support](https://setuptools.pypa.io/en/latest/userguide/datafiles.html) -- `[tool.setuptools.package-data]` configuration for JSON files
- [PEP 544 -- Protocols: Structural subtyping](https://peps.python.org/pep-0544/) -- Protocol design rationale, `@runtime_checkable`, when to use vs ABC
- [typing.python.org -- Protocols specification](https://typing.python.org/en/latest/spec/protocol.html) -- Current Protocol spec, implementation rules
- [importlib.resources (Python 3.12 stdlib docs)](https://docs.python.org/3/library/importlib.resources.html) -- `files()` API for package data access
- [Pydantic Settings Management](https://docs.pydantic.dev/latest/concepts/pydantic_settings/) -- Confirmed auto-env-read behavior that makes `BaseSettings` unsuitable for our use case
- [Dependency Injection: a Python Way](https://www.glukhov.org/post/2025/12/dependency-injection-in-python/) -- Constructor injection pattern confirmation, Protocol-based DI best practices
- Installed package versions verified via `pip show` (langgraph 1.1.2, langchain-core 1.2.19, pydantic 2.12.5, pydantic-settings 2.13.1, httpx 0.28.1, click 8.3.1, rich 14.3.3)

---
*Stack research for: SRMF v2.0 Integration Readiness*
*Researched: 2026-03-24*
