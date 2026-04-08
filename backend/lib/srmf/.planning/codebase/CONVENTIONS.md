# Coding Conventions

**Analysis Date:** 2026-03-14

## Naming Patterns

**Files:**
- Python source files use lowercase with underscores: `config.py`, `file_store.py`, `gleif.py`
- Tool implementation files are named after the tool or source they access: `gleif.py`, `yente.py`, `scoring.py`, `cpi.py`
- Package directories use lowercase: `srmf/`, `tools/`, `store/`, `conf/`

**Functions:**
- All async functions use `async def` prefix: `async def run(self, inp: I) -> ToolResult[O]`
- Private methods prefixed with single underscore: `_load_json()`, `_cache()`, `_acached()`, `_build_indicator_index()`
- Snake_case for all function names: `get_scoring_rules`, `calculate_theme_score`, `assess_confidence`
- Tool entry point always named `run()`: `async def run(self, inp: InputType) -> ToolResult[OutputType]`

**Variables:**
- Snake_case for all variables and parameters: `config_dir`, `source_id`, `theme_id`, `finding_id`
- Private instance variables use leading underscore: `self._store`, `self._client`, `self._cache`
- Type hints are always present for function parameters and returns
- Single underscore for temporary/throwaway variables in loops

**Types:**
- PascalCase for class names: `ToolBase`, `FileDataStore`, `GleifLookupTool`, `RiskFramework`
- Type variables use uppercase: `O`, `I`, `T`
- Model classes inherit from `pydantic.BaseModel`: all input/output models in `srmf/tools/models.py`

## Code Style

**Formatting:**
- No explicit formatter configured (black/ruff not in requirements.txt)
- Follow PEP 8 conventions: 4-space indentation, max 100-120 char lines (inferred from codebase)
- Blank lines: 2 between top-level definitions, 1 between methods

**Linting:**
- No explicit linter configured (eslint/flake8 not present)
- Run pytest for validation during development: `.venv/bin/python -m pytest tests/ -x --tb=short`

**Imports:**
- Use `from __future__ import annotations` at top of every file for forward references and type hint strings
- Organize imports:
  1. Future imports: `from __future__ import annotations`
  2. Standard library: `import os`, `import json`, `import asyncio`
  3. Third-party: `import httpx`, `from pydantic import BaseModel`
  4. Local/relative: `from srmf.config import ...`, `from srmf.tools.models import ...`
- Blank line between each group
- Multi-line imports use parentheses, one per line when multiple:
  ```python
  from srmf.tools.models import (
      GleifLookupData,
      GleifLookupInput,
  )
  ```

## Error Handling

**Pattern:**
- Tools return `ToolResult[O]` envelope which is generic and typed: `ToolResult[OutputModel]`
- `ToolResult` always includes: `ok: bool`, `source_id: str`, `data: O | None = None`, `error: str | None = None`
- Use `self.success(data)` and `self.failure(error)` helper methods from `ToolBase`
- Example:
  ```python
  async def run(self, inp: GleifLookupInput) -> ToolResult[GleifLookupData]:
      try:
          # ... lookup logic
          return self.success(GleifLookupData(...))
      except Exception as e:
          return self.failure(f"GLEIF lookup failed: {str(e)}")
  ```
- Store methods may raise exceptions directly (no wrapping required) — callers handle via ToolResult

**Validation:**
- Use Pydantic `ConfigDict(extra="forbid")` on all models to reject unexpected fields
- Input validation happens via Pydantic on model instantiation — no manual checks needed
- Model fields use union types and None defaults: `score: float | None = None`

## Logging

**Framework:** None explicitly configured; `print()` and `rich` library (in requirements.txt) used informally

**Patterns:**
- Rich library available for pretty-printing if debug output needed: `from rich import print`
- Console output for debugging only; structured logging not implemented
- Tool results include error strings in `ToolResult.error` field — lean on this for error context

## Comments

**When to Comment:**
- Docstrings on class and public method level only
- Inline comments for non-obvious logic (e.g., why a workaround exists)
- Tool class docstrings: inherit from parent, no need to repeat

**JSDoc/Docstring Pattern:**
- Class docstrings: single-line description after `class` declaration if helpful
- No extensive docstring blocks; rely on code clarity
- Tool descriptions provided via `description` ClassVar, not docstrings:
  ```python
  class GleifLookupTool(ToolBase[GleifLookupInput, GleifLookupData]):
      description = "Look up a legal entity in the GLEIF LEI registry by name and country."
  ```

## Function Design

**Size:** Target 20-50 lines; split large functions into helpers

**Parameters:**
- Use single input model (Pydantic BaseModel) per tool `run()` method
- Constructor parameters for dependencies: `client: httpx.AsyncClient`, `store: DataStore` (note: not all tools follow this pattern -- `BrightdataSearchTool` and some others have no constructor parameters)
- Avoid *args/**kwargs; prefer explicit named parameters

**Return Values:**
- All tools return `ToolResult[OutputModel]`
- Store accessors (in `srmf/store/base.py`) return raw types or typed wrapper classes (RiskFramework, CpiData, etc.)
- Async functions always use proper `async def` and `await`

## Module Design

**Exports:**
- Each tool module exports exactly one or two tool classes
- Registry imports all tools: `from srmf.tools.gleif import GleifLookupTool`
- `srmf/tools/__init__.py` is empty (no star imports)

**Barrel Files:**
- Used in `srmf/tools/registry.py` only: imports multiple classes from `srmf.tools.*`
- Not used elsewhere; prefer explicit imports

**Organization by Responsibility:**
- `srmf/tools/base.py` — ToolBase ABC, ToolResult envelope, make_tool factory
- `srmf/tools/models.py` — All input/output Pydantic models (570+ lines, centralized)
- `srmf/tools/registry.py` — DI wiring, build_toolsets factory (see Dependency Injection below)
- `srmf/tools/{domain}.py` — Tool implementations grouped by domain (gleif.py, yente.py, scoring.py, etc.)
- `srmf/store/base.py` — DataStore ABC and accessor classes (RiskFramework, CpiData, SourceTrustCatalog, etc.)
- `srmf/store/file_store.py` — FileDataStore implementation, file I/O, caching logic
- `srmf/config.py` — All paths, API URLs, env vars, HTTP timeouts, LangGraph settings

## Dependency Injection

**ToolDeps and Toolsets:**
- Tools receive dependencies via `ToolDeps` frozen dataclass (`store: DataStore`, `http_client: httpx.AsyncClient`). `build_toolsets(deps: ToolDeps)` in `srmf/tools/registry.py` instantiates all tools and returns a `Toolsets` dataclass with `research`, `scoring`, `narrative` lists.
- The `make_tool()` factory serializes tool output via `model_dump(mode='json')` for LangGraph compatibility.

**PipelineState:**
- `PipelineState` is a TypedDict (not Pydantic BaseModel) -- required by LangGraph StateGraph.

## Project Rules

**Runtime data policy:**
- Never download data at runtime -- use files already on disk. Data refresh is a separate command, not part of the assessment pipeline.

**LangGraph state lists:**
- `operator.add` is forbidden on LangGraph state lists -- causes 4x duplication at subgraph boundaries. Use `overwrite` semantics.

**File encoding:**
- Always use Unix line endings (`\n`) -- never `\r\n`.

## Type Hints

**Pattern:**
- Always present on function signatures and class attributes
- Use union syntax: `str | None` not `Optional[str]`
- Generic types explicit: `ToolBase[InputType, OutputType]`, `ToolResult[OutputModel]`
- Type variables: `O = TypeVar("O", bound=BaseModel)`, `I = TypeVar("I", bound=BaseModel)`
- ClassVar for non-instance attributes: `source_id: ClassVar[str]`, `input_model: ClassVar[type[BaseModel]]`

## Async/Await Patterns

**Usage:**
- All tool `run()` methods are async: `async def run(self, inp: I) -> ToolResult[O]`
- Thread-based I/O wrapped in `asyncio.to_thread()`: `await asyncio.to_thread(path.read_text)`
- HTTP calls use async `httpx.AsyncClient`: `self._client.get(...)`
- JSON parsing done in main thread; file reads offloaded to thread pool

**DataStore:**
- All accessor methods are async: `async def risk_framework(self) -> RiskFramework`
- Caching via `_acached()` method (async cache with factory function)
- Sync methods (persist/fetch) for in-memory object store, no async needed

---

*Convention analysis: 2026-03-14*
