# Phase 8: CLI & Integration - Research

**Researched:** 2026-03-19
**Domain:** CLI entry point, Rich progress display, end-to-end pipeline integration
**Confidence:** HIGH

## Summary

Phase 8 wires the fully-built pipeline (Phases 1-7) into a user-facing CLI. All infrastructure is ready: `build_graph()` accepts DI-injected dependencies, `set_store()`/`get_store()` manage process-global store, agent wrappers emit StreamWriter events via `get_stream_writer()`, and `initial_state()` creates the starting PipelineState. The CLI needs to: (1) parse arguments with Click, validate country codes with pycountry, (2) set up DI (store, HTTP client, LLM factory, toolsets), (3) run the pipeline via `graph.astream()` with `stream_mode=["updates", "custom"]`, (4) consume stream events to drive a Rich Live progress panel, and (5) write both markdown and JSON reports to disk with collision-safe filenames.

All required libraries are already installed: Click 8.3.1, Rich 14.3.3, pycountry 26.2.16. No new dependencies needed. The astream API was verified -- using `stream_mode=["updates", "custom"]` returns tuples of `(mode_name, data)` where `"updates"` carries node transition dicts and `"custom"` carries StreamWriter events from agent wrappers. Agent wrappers already emit events with the format `{"agent": str, "step": str, "ts": float, ...}` -- the CLI just needs to consume them.

**Primary recommendation:** Use `graph.astream()` with dual stream mode to get both node transitions (for progress panel stage tracking) and custom events (for dynamic activity hints). The CLI should be the thin orchestration layer -- no business logic, just DI setup, streaming consumption, progress rendering, and file output.

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions
- **Stacked Rich table (panel)** as default progress output showing all pipeline nodes: completed (with timing + summary), active (with spinner + dynamic activity hint), and upcoming
- **Dynamic activity hints** on the active node from StreamWriter custom events (e.g., "GLEIF lookup...", "Screening sanctions...", "3 sources found")
- **Feedback loop visualization**: when confidence C triggers a retry, Research row updates inline to "Research (pass 2)" with fresh timer
- **`--verbose` mode**: progress panel stays **pinned at top**, agent reasoning + tool calls scroll below it in a formatted log
- **Verbose log format**: shows LLM reasoning text plus tool call names and summarized results. Timestamped entries, formatted for readability
- **Without `--verbose`**: only the stacked table with dynamic hints. No scrolling log
- **Completion summary** to stdout: structured block with supplier name, score/100, traffic-light band, confidence grade, red flag count + types, and file paths for both reports
- **Always save both** markdown (.md) and JSON (.json) reports to `data/assessments/` on every successful run
- **File naming**: `{supplier-slug}_{YYYY-MM-DD}.md` and `.json`. Supplier name slugified (lowercase, hyphens, strip non-alphanumeric)
- **Collision handling**: append counter suffix when file exists. `acme-corp_2026-03-19.md` -> `acme-corp_2026-03-19_2.md`, `_3.md`, etc.
- **`--output` flag**: overrides the markdown file path. JSON saved as sibling with same base name + `.json` extension
- **Investigation Notes section**: add a structured appendix to the report with research process notes -- formatted data, NOT LLM-generated narrative
- **Structured error block** on pipeline failure: node that failed, error type, retry count, elapsed duration per completed node, partial data status, re-run command hint
- **Partial data preserved**: on failure, findings and any completed assessment data stay in the store. No cleanup. No partial report file written
- **Preflight validation** before starting the pipeline: check OPENROUTER_API_KEY, ping Yente, verify BRIGHTDATA_MCP_URL if configured. ~1 second overhead
- **Exit codes**: 0 = success, 1 = any failure
- **Stack traces**: hidden by default. `--debug` flag enables full Python tracebacks + DEBUG logging
- **Required flags**: `--supplier-name` / `-n`, `--country` / `-c`, `--sector` / `-s`
- **Optional flags**: `--output` / `-o`, `--verbose` / `-v`, `--debug`
- **Country validation**: Click callback validates `--country` against pycountry at parse time with suggestions
- **Entry point**: `srmf assess` as Click command. `python -m srmf` invocation via `__main__.py`
- **`asyncio.run()` only in CLI** -- all library code stays pure async

### Claude's Discretion
- Exact Rich Layout/Live implementation for pinned panel + scrolling log in verbose mode
- StreamWriter event names and mapping to hint strings
- Investigation notes data structure in the store
- Exact preflight check implementation (httpx ping vs socket check for Yente)
- Slugification logic details for supplier name in filenames
- How to handle `--debug` interaction with `--verbose` (likely additive)

### Deferred Ideas (OUT OF SCOPE)
- `--mode orchestrator|agent` flag -- config file toggle sufficient for v1
- `--timeout N` global pipeline timeout
- `--no-web` flag to skip BrightData enrichment
- `--format json` stdout output mode -- ENHX-05 in v2
- `--print` / `--stdout` flag to dump full report to terminal
- PDF report generation -- ENHX-01 in v2
- Batch assessment mode -- ENHX-02 in v2
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| CLIF-01 | `srmf assess --supplier-name X --country Y --sector Z` entry point | Click command with required options, pycountry validation callback, `asyncio.run()` wrapping `graph.astream()`. All DI infrastructure exists (`build_graph`, `build_toolsets`, `set_store`, `initial_state`). |
| CLIF-02 | `--output` flag for writing report to file | Click `--output` / `-o` option. Override markdown path; JSON written as sibling. Collision-safe naming with counter suffix. Both files always written (default to `data/assessments/`). |
| CLIF-03 | Rich progress output during pipeline execution | Rich `Live` with `Table`-in-`Panel`. `astream(stream_mode=["updates","custom"])` provides node transitions and custom events. Agent wrappers already emit `{"agent","step","ts"}` dicts via `get_stream_writer()`. |
</phase_requirements>

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| click | 8.3.1 | CLI framework with typed options, callbacks, help generation | Already in requirements.txt and installed. Industry standard for Python CLIs. |
| rich | 14.3.3 | Terminal progress display (Live, Table, Panel, Spinner) | Already in requirements.txt and installed. Best Python terminal rendering library. |
| pycountry | 26.2.16 | Country code validation at parse time | Already used throughout codebase (Phase 1 entity.py). |
| asyncio | stdlib | `asyncio.run()` in CLI entry point | Only sync-to-async bridge, used nowhere else in codebase. |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| httpx | (installed) | Preflight check: ping Yente server | Quick async GET to verify Yente is reachable before starting pipeline. |
| langgraph | (installed) | `graph.astream()` with dual stream mode | Already the pipeline execution engine. CLI uses streaming mode for progress. |
| re | stdlib | Supplier name slugification for filenames | Simple regex: `re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')` |
| logging | stdlib | Python logger configuration for `--debug` mode | Set root logger to DEBUG when `--debug` flag present. |
| time | stdlib | Elapsed duration tracking per pipeline node | `time.monotonic()` for node timing in progress display. |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| click | typer | Typer adds a dependency and is built on Click anyway. Click is already installed. |
| rich.live | rich.progress | Progress is simpler but less flexible for custom table layouts with dynamic hints. |
| re-based slugify | python-slugify | Extra dependency for a 2-line regex. Not warranted. |

**Installation:**
```bash
# No new packages needed -- all already in requirements.txt
```

## Architecture Patterns

### Recommended Project Structure
```
srmf/
  cli.py            # Click command, DI setup, astream consumer, progress rendering
  __main__.py        # Minimal: imports cli.main(), enables `python -m srmf`
```

### Pattern 1: CLI as Thin Orchestrator
**What:** The CLI module handles ONLY: argument parsing, DI wiring, pipeline invocation via astream, stream event consumption for progress display, report file writing, and completion/error output. Zero business logic.
**When to use:** Always. This is the only pattern.
**Example:**
```python
# DI wiring pattern (verified against existing codebase)
from srmf.store import FileDataStore, set_store
from srmf.tools.deps import ToolDeps
from srmf.tools.registry import build_toolsets
from srmf.agents.graph import build_graph
from srmf.agents.state import initial_state
from srmf.http import get_http_client
from srmf.llm import get_llm
from srmf.config import CONFIG_DIR, DATA_DIR

store = FileDataStore(config_dir=CONFIG_DIR, data_dir=DATA_DIR)
set_store(store)
http_client = get_http_client()
deps = ToolDeps(store=store, http_client=http_client)
toolsets = build_toolsets(deps)

def llm_factory(agent_name: str):
    from srmf import config
    model_map = {
        "research": config.RESEARCH_LLM_MODEL,
        "scoring": config.SCORING_LLM_MODEL,
        "narrative": config.NARRATIVE_LLM_MODEL,
    }
    return get_llm(model_map.get(agent_name, config.LLM_MODEL))

graph = build_graph(toolsets=toolsets, store=store, llm_factory=llm_factory, http_client=http_client)
state = initial_state(name=supplier_name, country=country, sector=sector)
```

### Pattern 2: Dual Stream Mode Consumption
**What:** Use `astream(stream_mode=["updates", "custom"])` to receive both node transitions and custom StreamWriter events as typed tuples.
**When to use:** When running the pipeline with progress display.
**Example:**
```python
# Verified via spike: returns tuples of (mode_name, data)
async for chunk in graph.astream(state, stream_mode=["updates", "custom"]):
    mode, data = chunk
    if mode == "updates":
        # data is dict like {"research": {...partial_state...}}
        node_name = list(data.keys())[0]
        # Mark node as completed in progress table
    elif mode == "custom":
        # data is dict like {"agent": "research", "step": "tool_start", "tool": "gleif_lookup", "ts": ...}
        # Update dynamic activity hint on active node
```

### Pattern 3: Rich Live Progress Panel
**What:** A `Rich.Live` context wrapping a `Table`-in-`Panel` that updates as stream events arrive. Each pipeline node is a row with status icon, name, elapsed time, and activity hint.
**When to use:** Default mode (non-verbose) and pinned top section in verbose mode.
**Example:**
```python
from rich.live import Live
from rich.table import Table
from rich.panel import Panel
from rich.text import Text
from rich.spinner import Spinner

# Build progress table with 4 columns
table = Table(show_header=False, expand=True, box=None, padding=(0, 1))
table.add_column("Status", width=3)
table.add_column("Stage", width=20)
table.add_column("Time", width=8, justify="right")
table.add_column("Info", ratio=1)

# Row states:
# Completed: green checkmark, node name, elapsed time, summary
# Active: yellow spinner text, node name, running timer, dynamic hint
# Pending: dim dash, node name, dash, "Pending"
```

### Pattern 4: Verbose Mode with Layout Split
**What:** Rich `Layout` splits terminal into pinned progress panel (top) and scrolling log (bottom). Progress panel stays fixed; log entries append below.
**When to use:** Only when `--verbose` flag is active.
**Example:**
```python
from rich.layout import Layout
from rich.console import Console

layout = Layout()
layout.split(
    Layout(name="progress", ratio=1, minimum_size=8),
    Layout(name="log", ratio=3),
)
# Update progress panel: layout["progress"].update(panel)
# Append to log: layout["log"].update(log_renderable)
```

### Anti-Patterns to Avoid
- **Business logic in CLI:** CLI must not contain scoring, report generation, or data processing logic. It only wires and renders.
- **`ainvoke()` instead of `astream()`:** Using ainvoke blocks until completion with no progress feedback. Must use astream for streaming.
- **Hardcoded paths:** Use `srmf.config.DATA_DIR` for assessment output directory. Never hardcode `data/assessments/`.
- **Multiple `asyncio.run()` calls:** Only ONE `asyncio.run()` at the top level. Everything inside is pure async.
- **Catching broad exceptions in main loop:** The astream consumption loop should not catch exceptions -- let them propagate to the outer error handler for the structured error block.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Country validation | Custom ISO-2 lookup | `pycountry.countries.get(alpha_2=)` + `search_fuzzy()` for suggestions | Already used in codebase, handles edge cases, provides fuzzy suggestions |
| Terminal progress display | Print statements or custom ANSI | `rich.live.Live` with `Table` + `Panel` | Handles terminal resize, cursor management, thread safety |
| CLI argument parsing | `argparse` or manual sys.argv | `click.command()` with `@click.option()` | Type coercion, help generation, callback validation |
| File collision detection | Manual stat + loop | Simple while loop with `Path.exists()` | Only 5 lines of code, no library needed |
| Slugification | Custom character-by-character | `re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')` | One-liner, no dependency needed |

**Key insight:** This phase is pure integration -- every complex component (graph, agents, tools, store, report rendering) is already built. The CLI is glue code that should be as thin as possible.

## Common Pitfalls

### Pitfall 1: asyncio.run() Inside Click Command
**What goes wrong:** Click commands are synchronous. You need `asyncio.run()` to bridge to the async pipeline.
**Why it happens:** Forgetting that Click expects a sync function.
**How to avoid:** Define the Click command as sync, have it call `asyncio.run(async_main(...))` where `async_main` does all the async work.
**Warning signs:** `RuntimeError: This event loop is already running` if you nest event loops.

### Pitfall 2: Rich Live Not Refreshing on Custom Events
**What goes wrong:** The progress panel doesn't update when StreamWriter events arrive because `Live.refresh()` isn't called.
**Why it happens:** `Live` auto-refresh runs on a timer (default 4 times/sec), but custom events may arrive between refreshes.
**How to avoid:** Either rely on auto-refresh (acceptable for 4Hz) or call `live.refresh()` after updating the renderable. The default 4Hz refresh rate should be sufficient since events don't arrive faster than that during LLM calls.
**Warning signs:** Progress panel appears frozen between node transitions.

### Pitfall 3: File Write Before Pipeline Completes
**What goes wrong:** Writing report files before checking pipeline success leads to partial/empty files on failure.
**Why it happens:** Eager file writing in the stream consumption loop.
**How to avoid:** Only write files after the astream loop completes successfully. Read report content from the store (or from final state). On failure, preserve store data but don't write report files.
**Warning signs:** Empty `.md` or `.json` files in `data/assessments/`.

### Pitfall 4: Missing LLM Factory Pattern
**What goes wrong:** The `llm_factory` parameter to `build_graph` is a callable that takes an agent name string and returns a ChatOpenAI instance. Passing a bare LLM instance fails.
**Why it happens:** Misunderstanding the DI contract.
**How to avoid:** Use the per-agent model mapping pattern verified in Phase 7. The factory reads `config.RESEARCH_LLM_MODEL`, `config.SCORING_LLM_MODEL`, `config.NARRATIVE_LLM_MODEL` and returns `get_llm(model)`.
**Warning signs:** `TypeError` about missing agent name parameter.

### Pitfall 5: Stale Store State on Collision
**What goes wrong:** FileDataStore writes to `data/assessments/scoring_outcome.json`, `report.json`, etc. -- these are fixed paths that get overwritten. The collision-safe naming only applies to the FINAL user-facing report files (.md and .json), not internal store files.
**Why it happens:** Confusing internal store persistence paths with user-facing output paths.
**How to avoid:** Store internals use fixed paths (managed by FileDataStore). CLI adds a separate step to copy/write the final reports to slugified, collision-safe paths.
**Warning signs:** Previous assessment's internal store data getting overwritten (expected and acceptable -- store is ephemeral per run).

### Pitfall 6: Click Callback Validation and Case Sensitivity
**What goes wrong:** User passes lowercase country code "us" and pycountry doesn't find it.
**Why it happens:** pycountry `get(alpha_2=)` is actually case-insensitive in current version (26.2.16), but best practice is to uppercase.
**How to avoid:** Always `.upper()` the country code in the Click callback before validation and before passing to the pipeline.
**Warning signs:** Valid country codes rejected.

### Pitfall 7: HTTP Client Lifecycle
**What goes wrong:** The httpx.AsyncClient from `get_http_client()` is a singleton. If CLI creates its own client for preflight, that's a separate connection pool.
**Why it happens:** Creating a new client for preflight instead of reusing the singleton.
**How to avoid:** Use `get_http_client()` for preflight checks too. The singleton is created lazily on first call and persists for the process lifetime.
**Warning signs:** Connection pool exhaustion or dangling connections.

## Code Examples

### CLI Entry Point Structure (Click + asyncio.run bridge)
```python
# Source: Verified against Click 8.3.1 docs, CONTEXT.md decisions
import click
import pycountry

def validate_country(ctx, param, value):
    code = value.strip().upper()
    country = pycountry.countries.get(alpha_2=code)
    if country is None:
        try:
            fuzzy = pycountry.countries.search_fuzzy(value)
            suggestions = [c.alpha_2 for c in fuzzy[:3]]
            raise click.BadParameter(
                f"Invalid country code: {value}. Did you mean: {', '.join(suggestions)}?"
            )
        except LookupError:
            raise click.BadParameter(f"Invalid country code: {value}")
    return code

@click.command("assess")
@click.option("--supplier-name", "-n", required=True, help="Supplier name")
@click.option("--country", "-c", required=True, callback=validate_country, help="ISO-2 country code")
@click.option("--sector", "-s", required=True, help="Industry sector")
@click.option("--output", "-o", default=None, type=click.Path(), help="Output report file path")
@click.option("--verbose", "-v", is_flag=True, help="Show agent reasoning and tool calls")
@click.option("--debug", is_flag=True, help="Enable tracebacks and DEBUG logging")
def assess(supplier_name, country, sector, output, verbose, debug):
    """Run a supplier risk assessment."""
    import asyncio
    try:
        asyncio.run(_run_assessment(supplier_name, country, sector, output, verbose, debug))
    except Exception as exc:
        # Structured error output with Rich
        ...
        raise SystemExit(1)
```

### astream Consumption Loop
```python
# Source: Verified via spike -- astream with dual stream mode
async for chunk in graph.astream(state, stream_mode=["updates", "custom"]):
    mode, data = chunk
    if mode == "updates":
        # Node completed: data = {"node_name": {partial_state_update}}
        node_name = list(data.keys())[0]
        progress.mark_completed(node_name)
    elif mode == "custom":
        # StreamWriter event: data = {"agent": "research", "step": "tool_start", "tool": "gleif_lookup", ...}
        step = data.get("step", "")
        if step == "tool_start":
            progress.update_hint(data["agent"], f"{data.get('tool', '?')}...")
        elif step == "tool_end":
            progress.update_hint(data["agent"], data.get("preview", "")[:60])
        elif step == "agent_invoke_start":
            progress.mark_active(data["agent"])
        elif step == "agent_invoke_done":
            pass  # Handled by updates mode
```

### StreamWriter Event Reference (from agent wrappers)
```python
# Events emitted by research_agent.py:
{"agent": "research", "step": "pre_resolution_start", "ts": float}
{"agent": "research", "step": "pre_resolution_done", "ts": float, "depth": str, "lei": str, "failed": list}
{"agent": "research", "step": "pre_persist_done", "ts": float}
{"agent": "research", "step": "agent_created", "ts": float, "loop": int}
{"agent": "research", "step": "agent_invoke_start", "ts": float}
{"agent": "research", "step": "tool_start", "ts": float, "tool": str}
{"agent": "research", "step": "tool_end", "ts": float, "preview": str}
{"agent": "research", "step": "agent_invoke_done", "ts": float}
{"agent": "research", "step": "model_fallback", "ts": float, "error": str, "fallback": str}
{"agent": "research", "step": "agent_provider_error", "ts": float, "error": str}

# Events emitted by scoring_agent.py:
{"agent": "scoring", "step": "agent_invoke_start", "ts": float}
{"agent": "scoring", "step": "tool_start", "ts": float, "tool": str}
{"agent": "scoring", "step": "tool_end", "ts": float, "preview": str}
{"agent": "scoring", "step": "agent_invoke_done", "ts": float}
{"agent": "scoring", "step": "store_read_done", "ts": float, "grade": str, "score": float}

# Events emitted by narrative_agent.py:
{"agent": "narrative", "step": "agent_invoke_start", "ts": float}
{"agent": "narrative", "step": "tool_start", "ts": float, "tool": str}
{"agent": "narrative", "step": "tool_end", "ts": float, "preview": str}
{"agent": "narrative", "step": "agent_invoke_done", "ts": float}
```

### Slugification + Collision-Safe File Naming
```python
import re
from pathlib import Path
from datetime import date

def slugify(name: str) -> str:
    slug = name.lower().strip()
    slug = re.sub(r"[^a-z0-9]+", "-", slug)
    return slug.strip("-")

def report_paths(supplier_name: str, output_dir: Path, output_override: Path | None = None) -> tuple[Path, Path]:
    """Return (md_path, json_path) with collision-safe naming."""
    today = date.today().isoformat()
    slug = slugify(supplier_name)

    if output_override:
        md_path = Path(output_override)
        json_path = md_path.with_suffix(".json")
        return md_path, json_path

    base = output_dir / f"{slug}_{today}"
    md_path = base.with_suffix(".md")
    json_path = base.with_suffix(".json")

    counter = 1
    while md_path.exists() or json_path.exists():
        counter += 1
        md_path = output_dir / f"{slug}_{today}_{counter}.md"
        json_path = output_dir / f"{slug}_{today}_{counter}.json"

    return md_path, json_path
```

### Preflight Validation
```python
# Source: Verified against CONTEXT.md decisions, httpx 0.27 API
import httpx
from srmf import config

async def preflight_checks() -> list[str]:
    """Run preflight checks. Return list of error messages (empty = all OK)."""
    errors = []

    if not config.OPENROUTER_API_KEY:
        errors.append("OPENROUTER_API_KEY is not set in environment")

    # Ping Yente
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            resp = await client.get(config.YENTE_BASE_URL)
            if resp.status_code != 200:
                errors.append(f"Yente server returned {resp.status_code} at {config.YENTE_BASE_URL}")
    except (httpx.ConnectError, httpx.TimeoutException) as exc:
        errors.append(f"Yente server unreachable at {config.YENTE_BASE_URL}: {exc}")

    # BrightData (optional)
    if config.BRIGHTDATA_MCP_URL:
        # Just verify URL is set; actual MCP connection happens during pipeline
        pass
    # Note: not checking BrightData connectivity -- MCP connection is heavyweight

    return errors
```

### Completion Summary
```python
# Source: CONTEXT.md completion summary decision
from rich.panel import Panel
from rich.table import Table
from rich.console import Console

def print_completion_summary(
    console: Console,
    supplier_name: str,
    score: float,
    traffic_light: str,
    confidence: str,
    red_flags: list[dict],
    md_path: Path,
    json_path: Path,
) -> None:
    table = Table(show_header=False, box=None, padding=(0, 1))
    table.add_column("Label", style="bold")
    table.add_column("Value")
    table.add_row("Supplier", supplier_name)
    table.add_row("Score", f"{score}/100")
    table.add_row("Risk Band", traffic_light.upper())
    table.add_row("Confidence", confidence)
    table.add_row("Red Flags", f"{len(red_flags)} flagged" if red_flags else "None")
    if red_flags:
        for rf in red_flags:
            table.add_row("", f"  #{rf.get('id')}: {rf.get('trigger', '')}")
    table.add_row("Report (MD)", str(md_path))
    table.add_row("Report (JSON)", str(json_path))
    console.print(Panel(table, title="Assessment Complete", border_style="green"))
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| `graph.ainvoke()` (blocking) | `graph.astream(stream_mode=["updates","custom"])` | LangGraph 0.2+ | Enables real-time progress feedback during 3-5 min pipeline execution |
| Print statements for progress | `rich.live.Live` with dynamic table | Rich 13+ (stable) | Proper terminal rendering with spinners, auto-refresh, resize handling |
| `argparse` for CLI | `click` with callbacks | Industry standard | Type validation, help generation, callback-based validation at parse time |

**Deprecated/outdated:**
- `rich.__version__` attribute -- removed in recent Rich; use `importlib.metadata.version("rich")` instead
- `click.__version__` attribute -- deprecated in Click 8.3, will be removed in 9.1

## Open Questions

1. **Verbose mode scrolling log below pinned panel**
   - What we know: Rich `Layout` can split into fixed + flexible sections. `Live` can render a Layout. The progress panel goes in the top section, log entries in the bottom.
   - What's unclear: Whether Rich Live + Layout handles the scrolling log region cleanly when log exceeds terminal height (it should -- Layout handles overflow).
   - Recommendation: Implement with Layout split. If scrolling is problematic, fall back to printing log lines below the Live context (simpler but loses the pinned panel).

2. **Investigation Notes appendix in report**
   - What we know: CONTEXT.md says "formatted data, NOT LLM-generated narrative" -- sources attempted, fallbacks used, negative results.
   - What's unclear: How to collect this data during pipeline execution. Agent wrappers emit StreamWriter events but these are transient (not persisted to store).
   - Recommendation: The CLI can collect investigation log entries from custom stream events and pass them back to the report. OR add a simple list to the store that agents append to. The store approach is cleaner since it survives pipeline failures. CONTEXT.md says "Research wrapper persists investigation log entries to the store during execution" -- this means a new store collection (e.g., `investigation_log`).

3. **Debug + Verbose interaction**
   - What we know: CONTEXT.md says "likely additive" -- debug adds tracebacks and DEBUG logging on top of verbose output.
   - What's unclear: Exact behavior when both flags present.
   - Recommendation: `--debug` implies `--verbose` (additive). When only `--debug` without `--verbose`, still show verbose output plus tracebacks. Debug is a strict superset.

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 8.x + pytest-asyncio 0.23+ |
| Config file | pytest.ini (asyncio_mode = auto) |
| Quick run command | `.venv/bin/python -m pytest tests/test_cli.py -x --tb=short` |
| Full suite command | `.venv/bin/python -m pytest tests/ -x --tb=short` |

### Phase Requirements -> Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| CLIF-01 | CLI entry point with required flags | unit | `.venv/bin/python -m pytest tests/test_cli.py::test_cli_help -x` | Wave 0 |
| CLIF-01 | Country validation rejects invalid codes | unit | `.venv/bin/python -m pytest tests/test_cli.py::test_country_validation -x` | Wave 0 |
| CLIF-01 | Preflight validation catches missing env | unit | `.venv/bin/python -m pytest tests/test_cli.py::test_preflight_checks -x` | Wave 0 |
| CLIF-02 | Output flag writes to specified path | unit | `.venv/bin/python -m pytest tests/test_cli.py::test_output_flag -x` | Wave 0 |
| CLIF-02 | Collision-safe file naming | unit | `.venv/bin/python -m pytest tests/test_cli.py::test_collision_naming -x` | Wave 0 |
| CLIF-02 | Both MD and JSON always saved | unit | `.venv/bin/python -m pytest tests/test_cli.py::test_dual_report_save -x` | Wave 0 |
| CLIF-03 | Progress events consumed from astream | unit | `.venv/bin/python -m pytest tests/test_cli.py::test_progress_events -x` | Wave 0 |
| CLIF-01 | E2E smoke test with real LLM | integration | `.venv/bin/python -m pytest tests/test_cli_e2e.py -x --show-output -m integration` | Wave 0 |

### Sampling Rate
- **Per task commit:** `.venv/bin/python -m pytest tests/test_cli.py -x --tb=short`
- **Per wave merge:** `.venv/bin/python -m pytest tests/ -x --tb=short`
- **Phase gate:** Full suite green before `/gsd:verify-work`

### Wave 0 Gaps
- [ ] `tests/test_cli.py` -- covers CLIF-01, CLIF-02, CLIF-03 (mocked pipeline)
- [ ] `tests/test_cli_e2e.py` -- covers end-to-end smoke test with real LLM (integration marker)

## Sources

### Primary (HIGH confidence)
- Click 8.3.1 -- installed and verified in venv, callback validation pattern tested
- Rich 14.3.3 -- installed and verified, Live/Table/Panel/Layout imports confirmed
- pycountry 26.2.16 -- installed and verified, `get(alpha_2=)` + `search_fuzzy()` tested
- LangGraph `astream()` -- verified via spike: `stream_mode=["updates", "custom"]` returns tuples, custom events from `get_stream_writer()` arrive as `("custom", dict)`
- Existing agent wrappers -- read `research_agent.py`, `scoring_agent.py`, `narrative_agent.py` for complete StreamWriter event catalog
- Existing DI infrastructure -- read `graph.py`, `registry.py`, `deps.py`, `store/__init__.py`, `config.py`, `llm.py`, `http.py`

### Secondary (MEDIUM confidence)
- Rich Layout for verbose mode split view -- tested `Layout.split()` import and construction but not full Live+Layout rendering under heavy update load

### Tertiary (LOW confidence)
- None -- all findings verified against installed packages and codebase

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH - all packages installed and verified, no new dependencies
- Architecture: HIGH - all DI infrastructure exists and was read, astream behavior verified via spike
- Pitfalls: HIGH - based on direct codebase analysis and library testing
- Progress display: MEDIUM - Rich Live pattern verified but complex verbose Layout not fully spike-tested

**Research date:** 2026-03-19
**Valid until:** 2026-04-19 (stable domain, no fast-moving APIs)
