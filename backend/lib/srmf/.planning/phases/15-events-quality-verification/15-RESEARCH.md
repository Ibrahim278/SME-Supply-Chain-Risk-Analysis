# Phase 15: Events, Quality & Verification - Research

**Researched:** 2026-03-25
**Domain:** Typed event system, CLI event bridge, cancellation semantics, integration/parity testing, package install verification
**Confidence:** HIGH

## Summary

Phase 15 replaces the existing untyped dict-based observability pattern (create_emit/get_stream_writer/on_stream_chunk) with a typed event system based on the EventSink Protocol. The work spans three distinct domains: (1) creating 11 typed event dataclasses and wiring emission points throughout the service and AgentCallback, (2) replacing the CLI's on_stream_chunk callback with a CliEventSink that drives Rich rendering from typed events, and (3) writing end-to-end verification tests proving platform integration, CLI parity, and clean package installation.

The codebase is well-prepared for this change. The EventSink Protocol and NullEventSink already exist in interfaces.py (currently accepting `dict`). The service.py already has explicit CancelledError handling. AgentCallback already captures tool/LLM lifecycle events via the `_emit` function pattern. The primary work is: define typed event classes, change the emission mechanism from `create_emit()`/`get_stream_writer()` to EventSink.emit(), rewire AgentContext to carry event_sink instead of raw emit function, and build the CliEventSink adapter.

**Primary recommendation:** Build the events.py module first (pure dataclasses, no dependencies on existing code), then rewire emission points inside-out (AgentCallback -> agent wrappers -> service -> CLI), and finally write verification tests that exercise the complete chain.

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions
- D-01: Integration plan's 11 events are the canonical taxonomy (NOT the ROADMAP's domain-oriented list). Events: AssessmentStarted, NodeStarted, NodeCompleted, ToolCalled, ToolCompleted, ToolFailed, LlmCompleted, RunWarning, RunCompleted, RunFailed, RunCancelled. ROADMAP event names to be updated to match.
- D-02: EventSink Protocol evolves from `emit(event: dict)` to `emit(event: AssessmentEvent)` -- typed base class. NullEventSink updated to match. Import via `from __future__ import annotations` string annotation in interfaces.py to avoid import cycle with events.py.
- D-03: Events are plain `@dataclass` (not frozen, not Pydantic). `event_type` has class-level default, `timestamp` set in `__post_init__`. AssessmentEvent base class with `run_id`, `timestamp`, `event_type`, `schema_version`.
- D-04: `to_dict()` method on AssessmentEvent base class using `dataclasses.asdict()`. Platform SSE adapter calls `event.to_dict()` for JSON serialization.
- D-05: Service awaits each `sink.emit(event)` call -- ordered, predictable, no fire-and-forget. NullEventSink.emit() is a no-op so zero overhead.
- D-06: Service emits lifecycle events (AssessmentStarted, RunCompleted, RunFailed, RunCancelled). AgentCallback emits tool/LLM events (ToolCalled, ToolCompleted, ToolFailed, LlmCompleted). Service emits NodeStarted/NodeCompleted by observing update chunks from graph.astream.
- D-07: EventSink added to AgentContext dataclass (replacing the current raw `emit` field). AgentCallback receives event_sink in constructor, constructs typed events and awaits `sink.emit(event)`. Same DI pattern as llm_provider.
- D-08: `create_emit()` / `get_stream_writer()` mechanism in observability.py is removed (dead code after typed events). AgentCallback emits typed events via EventSink instead of raw stream writer dicts.
- D-09: graph.astream stays with `stream_mode=['updates']` only (drop 'custom'). Service observes update chunks for NodeStarted/NodeCompleted events.
- D-10: Full replacement -- CliEventSink receives typed events and drives Rich rendering. `on_stream_chunk` callback removed from `run_assessment()` signature. Matches integration plan's intended API: `run_assessment(request, event_sink) -> AssessmentResult`.
- D-11: CliEventSink lives in `srmf/cli.py` -- Rich rendering is CLI-specific. Platform never imports cli.py.
- D-12: CancelledError handling in service: emit RunCancelled event (best-effort, wrapped in try/except), persist partial execution trace to AssessmentStore, then re-raise. Partial findings already in store from tools that completed before cancel.
- D-13: Re-raise only -- no partial AssessmentResult returned on cancel. Platform determines run status from caught CancelledError. Aligns with integration plan: "run status is platform-owned."
- D-14: Light audit of `except BaseException` and explicit `except (Exception, CancelledError)` patterns. Standard `except Exception` is safe on Python 3.9+ (CancelledError is BaseException). Verify Python >= 3.9 in pyproject.toml.
- D-15: RunCancelled event includes `reason: str = 'unknown'` field. Service emits with default; platform can determine specific reason externally.
- D-16: UsageTracker kept alongside events. Events are for external consumers (platform SSE, CLI rendering). Tracker is for internal metrics (RunMetadata). Different purposes, no coupling between them.
- D-17: Integration test (QUAL-01): Realistic mock platform -- in-memory mock providers simulating real platform behavior (provider latency, concurrent calls, error scenarios). Includes concurrency test: two SrmfService instances running in parallel with different run_ids, verifying results don't cross-contaminate (proves DATA-03 run_id isolation end-to-end).
- D-18: Integration test also verifies typed events: mock EventSink (CollectorEventSink) collects all emitted events, test asserts AssessmentStarted first, NodeStarted/NodeCompleted pairs, RunCompleted last.
- D-19: CLI parity test (QUAL-02): Structural parity -- compare ScoringOutcome fields (composite score, per-theme scores, traffic light, confidence grade, red flags) and report section presence. Not byte-for-byte (LLM narrative varies between runs). Mocked LLM for CI, live LLM optional (@pytest.mark.live).
- D-20: Package install test (SC5): Automated pytest -- builds wheel via pip install into temp venv, imports srmf.service.SrmfService, verifies package data accessible.
- D-21: CollectorEventSink test utility -- implements EventSink, appends all events to a list. Tests pass it to service/AgentCallback, assert on collected events. Lives in tests/conftest.py or tests/helpers/.

### Claude's Discretion
- Plan sequencing and task breakdown
- Exact CliEventSink implementation (which Rich components map to which events)
- CollectorEventSink implementation details
- How RunWarning events are triggered (BrightData unavailable, fallback model used, etc.)
- Mock provider implementations for integration test (latency simulation, error injection)
- Whether `create_emit` removal also removes `get_stream_writer` import from observability.py entirely

### Deferred Ideas (OUT OF SCOPE)
- Cooperative cancellation token -- deferred per REQUIREMENTS.md
- Domain-specific events (FindingRecorded, ScoreCalculated, RedFlagTriggered, NarrativeGenerated) -- can be added incrementally if platform needs them
- Event batching/buffering for high-throughput platform scenarios -- not needed for v2.0
- Event persistence (writing events to AssessmentStore) -- platform concern, not SRMF library
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| OBSV-01 | 11 typed event dataclasses with EventSink protocol replacing ad-hoc observability dicts; schema_version on base event | Events module design (dataclass pattern, to_dict(), __post_init__), EventSink signature change, AgentCallback rewiring, create_emit removal |
| OBSV-03 | CancelledError propagates through graph; RunCancelled event emitted; partial state preserved in AssessmentStore | CancelledError audit findings, service.py error handler modification pattern, best-effort emit approach |
| QUAL-01 | Integration test: mock platform adapter imports SRMF, constructs providers, runs assessment end-to-end | CollectorEventSink pattern, mock provider patterns from existing test_service.py, concurrency isolation test approach |
| QUAL-02 | CLI parity test: srmf assess produces identical output to pre-refactor baseline | Structural comparison strategy (ScoringOutcome fields), mocked LLM for CI determinism, report section presence checks |
</phase_requirements>

## Project Constraints (from CLAUDE.md)

- **Spike before implement**: Verify unfamiliar API behavior with throwaway scripts
- **Pydantic for tool I/O, dataclasses for internal DTOs**: Events are internal DTOs -> @dataclass (aligns with D-03)
- **SOLID/DRY**: Event emission through single EventSink protocol (DIP), AgentCallback single responsibility
- **Intentional exception handling**: CancelledError handling must be narrow and explicit
- **No runtime metaprogramming workarounds**: isinstance dispatch in CliEventSink is fine (standard pattern)
- **Tests must print actual results** when --show-output is passed
- **No Co-Authored-By** in commits (hook strips them)
- **External AI reviewers** will scrutinize code -- write clean the first time

## Standard Stack

### Core (Already in Project)
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| dataclasses (stdlib) | stdlib | Event models (AssessmentEvent + 11 subclasses) | Project pattern for internal DTOs; non-frozen, __post_init__ for timestamp |
| typing.Protocol (stdlib) | stdlib | EventSink interface evolution | Already used for all 7 provider protocols |
| asyncio (stdlib) | stdlib | CancelledError handling, async emit | Core async infrastructure |
| rich | 14.3.3 (installed) | CliEventSink rendering | Already drives CLI progress display |

### Supporting (Already in Project)
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| pytest | 8.x (installed) | Integration, parity, package install tests | All verification tests |
| pytest-asyncio | 0.23+ (installed) | Async test support | All async tests (asyncio_mode = "auto") |
| unittest.mock | stdlib | Mock providers, AsyncMock | Integration and service tests |
| subprocess | stdlib | Package install test (pip install in temp venv) | SC5 package verification |
| venv | stdlib | Temp venv for package install test | SC5 package verification |
| tempfile | stdlib | Temp directory for venv creation | SC5 package verification |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| @dataclass events | Pydantic BaseModel | Runtime validation overhead on hot path (dozens of events/run), not needed for internally-constructed data |
| isinstance dispatch in CliEventSink | Visitor pattern | Over-engineering for 11 event types; isinstance + match/if-elif is idiomatic Python |
| blinker/pypubsub | EventSink Protocol | Pub/sub routing unnecessary; SRMF pushes to exactly one sink |

**No new installations required.** All dependencies are already in the project.

## Architecture Patterns

### New File: srmf/events.py
```
srmf/events.py              # AssessmentEvent base + 11 typed subclasses + to_dict()
```

### Files Modified
```
srmf/interfaces.py          # EventSink.emit(dict) -> emit(AssessmentEvent), NullEventSink signature
srmf/observability.py       # AgentCallback takes event_sink, emits typed events; create_emit() removed
srmf/agents/runner.py       # AgentContext.emit -> AgentContext.event_sink
srmf/agents/graph.py        # Pass event_sink through to agent wrappers via partial()
srmf/agents/*_agent.py      # Replace create_emit() with event_sink from parameters (7 files)
srmf/agents/pre_compute.py  # Replace create_emit() with event_sink from parameters
srmf/service.py             # Remove on_stream_chunk, emit lifecycle events, drop 'custom' stream_mode
srmf/cli.py                 # Add CliEventSink, remove _handle_stream_chunk, pass CliEventSink to service
```

### New Test Files
```
tests/test_events.py              # Event dataclass shapes, to_dict(), taxonomy completeness
tests/test_integration_platform.py # QUAL-01: mock platform integration + event sequence + concurrency
tests/test_cli_parity.py          # QUAL-02: structural parity of scoring/report output
tests/test_package_install.py     # SC5: pip install wheel + import verification
```

### Pattern 1: Event Dataclass with Base Class
**What:** AssessmentEvent base class with common fields; subclasses add event-specific data
**When to use:** All 11 event types
**Example:**
```python
# srmf/events.py
from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field

@dataclass
class AssessmentEvent:
    """Base class for all typed pipeline events."""
    run_id: str
    event_type: str = ""          # Overridden by subclass class-level default
    timestamp: float = 0.0        # Set in __post_init__
    schema_version: str = "1"

    def __post_init__(self) -> None:
        if self.timestamp == 0.0:
            self.timestamp = time.monotonic()

    def to_dict(self) -> dict:
        return asdict(self)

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
```
**Note on timestamp:** The integration plan shows `datetime` timestamps. D-03 says `__post_init__`. Using `time.monotonic()` for internal performance tracking (consistent with UsageTracker). Platform SSE adapters can convert to wall-clock time if needed. Alternatively, `time.time()` provides Unix epoch seconds suitable for JSON serialization. The planner should decide: `time.time()` is better for cross-process serialization (platform SSE), `time.monotonic()` is better for internal duration calculation. Recommendation: use `time.time()` since events are designed for external consumers.

### Pattern 2: EventSink Signature Evolution
**What:** Change EventSink.emit() parameter from `dict` to `AssessmentEvent`
**When to use:** interfaces.py modification
**Example:**
```python
# srmf/interfaces.py (uses from __future__ import annotations -- already present)
@runtime_checkable
class EventSink(Protocol):
    """Pipeline event emission interface."""
    async def emit(self, event: AssessmentEvent) -> None: ...

class NullEventSink:
    """Silently discards all events."""
    async def emit(self, event: AssessmentEvent) -> None:
        pass
```
**Import cycle avoidance:** `from __future__ import annotations` is already active in interfaces.py. The string annotation `AssessmentEvent` does not require importing events.py at module load time. Runtime isinstance checks would need a deferred import, but NullEventSink doesn't need one.

### Pattern 3: AgentCallback Event Emission
**What:** AgentCallback receives event_sink + run_id, constructs typed events, awaits emit
**When to use:** Tool/LLM lifecycle events (ToolCalled, ToolCompleted, ToolFailed, LlmCompleted)
**Key challenge:** AgentCallback methods are `async` but the existing `_emit` function is synchronous (it calls `writer()` which is sync). The new `sink.emit()` is async. This is naturally compatible since the callback methods are already async.
**Example:**
```python
class AgentCallback(AsyncCallbackHandler):
    def __init__(
        self,
        agent_name: str,
        *,
        event_sink: EventSink | None = None,
        run_id: str = "",
        tracker: UsageTracker | None = None,
    ) -> None:
        self._agent = agent_name
        self._sink = event_sink
        self._run_id = run_id
        self._tracker = tracker
        self._llm_start_time: float | None = None
        self.tools_called: set[str] = set()

    async def on_tool_start(self, serialized: dict, input_str: str, **kwargs) -> None:
        name = serialized.get("name", "?")
        self.tools_called.add(name)
        if self._sink:
            await self._sink.emit(ToolCalled(
                run_id=self._run_id,
                tool_name=name,
                node_name=self._agent,
            ))
        if self._tracker:
            self._tracker.record_tool(self._agent)
```

### Pattern 4: Service Lifecycle Event Emission
**What:** Service emits AssessmentStarted, NodeStarted/NodeCompleted (from astream), RunCompleted/RunFailed/RunCancelled
**When to use:** service.py run_assessment() method
**Key insight:** With `stream_mode=['updates']` only, each chunk is `('updates', {node_name: state_update})`. The service knows a node completed when it receives the update chunk. For NodeStarted, the service emits when it detects a new node name that wasn't previously seen as completed.
**Example approach:**
```python
# In service.py run_assessment()
node_start_times: dict[str, float] = {}

await sink.emit(AssessmentStarted(
    run_id=request.run_id,
    supplier_name=request.supplier_name,
    country_code=request.country_code,
))

async for chunk in graph.astream(state, stream_mode=["updates"]):
    mode, data = chunk
    if mode == "updates" and isinstance(data, dict):
        node_name = next(iter(data), None)
        if node_name and not node_name.startswith("__"):
            # Emit NodeCompleted for this node
            start = node_start_times.pop(node_name, t0)
            await sink.emit(NodeCompleted(
                run_id=request.run_id,
                node_name=node_name,
                duration_seconds=time.monotonic() - start,
            ))
            # Record in tracker
            tracker.record_node(
                node=node_name,
                start=start,
                end=time.monotonic(),
                status="completed",
            )
```
**NodeStarted timing:** The challenge is that with `stream_mode=['updates']` we only get a chunk AFTER a node completes. We don't get a "node starting" signal. Two approaches:
1. Emit NodeStarted immediately before we start waiting for the next chunk (i.e., after receiving the previous node's update) -- this is approximate since parallel nodes overlap.
2. Have agent wrappers emit NodeStarted at the top of their execution and NodeCompleted at the bottom, via event_sink passed through graph wiring.

Approach 2 is more accurate and aligns with D-06: "Service emits NodeStarted/NodeCompleted by observing update chunks." However, for parallel nodes (adverse_media, disclosure), the update chunk arrives after both complete. The service can track which nodes started based on the graph topology.

**Recommended approach:** Agent wrappers already call `_emit("agent_invoke_start")`. These convert to NodeStarted events emitted via event_sink inside the wrapper. The service still emits NodeCompleted when the update chunk arrives. This gives accurate start times even for parallel nodes.

### Pattern 5: CliEventSink (isinstance dispatch)
**What:** CLI-specific EventSink that renders Rich progress from typed events
**When to use:** cli.py replacing _handle_stream_chunk callback
**Example:**
```python
class CliEventSink:
    """EventSink that drives Rich console progress rendering."""

    def __init__(self, node_status: dict, node_start_times: dict, ...):
        self._node_status = node_status
        self._node_start_times = node_start_times
        # ... other rendering state

    async def emit(self, event: AssessmentEvent) -> None:
        if isinstance(event, NodeStarted):
            self._node_status[event.node_name] = "active"
            self._node_start_times[event.node_name] = time.monotonic()
        elif isinstance(event, NodeCompleted):
            self._node_status[event.node_name] = "completed"
            self._node_elapsed[event.node_name] = event.duration_seconds
        elif isinstance(event, ToolCalled):
            self._node_hints[event.node_name] = f"{event.tool_name}..."
        # ... etc
```

### Anti-Patterns to Avoid
- **Importing events.py in interfaces.py at module level:** Use `from __future__ import annotations` string annotations. The Protocol definition needs the type name as a string, not the actual class.
- **Synchronous emit in async code:** All `sink.emit()` calls must be awaited. NullEventSink.emit() is async no-op.
- **Fire-and-forget event emission:** Per D-05, service awaits each emit call. No `asyncio.create_task()` wrapping.
- **Coupling UsageTracker to events:** Per D-16, tracker stays as internal accumulator. Events are for external consumers. Don't pipe events through the tracker.
- **Breaking the on_stream_chunk consumer in Phase 14 tests:** Existing tests that mock `on_stream_chunk` need updating when the parameter is removed.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Event serialization | Custom dict builder per event type | `dataclasses.asdict()` in base `to_dict()` | Handles all field types, nested dataclasses; zero maintenance |
| Event timestamp | Per-subclass timestamp logic | `__post_init__` in base class | Single point of truth; subclasses inherit automatically |
| Test event collection | Manual list append in test code | CollectorEventSink class | Reusable across all tests; consistent assertion patterns |
| Temp venv for package test | Shell script venv creation | `venv.create()` + subprocess | Python stdlib, cross-platform, cleanup via tempfile |

## Common Pitfalls

### Pitfall 1: Import Cycle Between events.py and interfaces.py
**What goes wrong:** If interfaces.py imports AssessmentEvent directly from events.py, and events.py needs types from interfaces.py, circular import occurs.
**Why it happens:** Protocol definition references event types.
**How to avoid:** `from __future__ import annotations` is already in interfaces.py. Type annotation `AssessmentEvent` is a string at runtime, no import needed. Only add a TYPE_CHECKING import if needed for IDE support.
**Warning signs:** ImportError on `from srmf.interfaces import EventSink`.

### Pitfall 2: Agent Wrappers Still Using create_emit After Removal
**What goes wrong:** All 8 agent files (7 agents + pre_compute) call `create_emit()`. If observability.py removes it before all callers are updated, import errors.
**Why it happens:** Incomplete migration of all 8 agent files.
**How to avoid:** Update all 8 files in the same task. Use grep to verify zero remaining `create_emit` imports after migration.
**Warning signs:** `ImportError: cannot import name 'create_emit' from 'srmf.observability'`.

### Pitfall 3: Parallel Node Event Ordering
**What goes wrong:** adverse_media and disclosure run in parallel. Their events (ToolCalled, LlmCompleted, etc.) interleave non-deterministically. Tests that assert strict event ordering fail intermittently.
**Why it happens:** LangGraph runs parallel branches concurrently.
**How to avoid:** Test event sequences within a single node (e.g., ToolCalled before ToolCompleted for same tool). Don't assert global ordering between parallel nodes. Assert that NodeStarted/NodeCompleted pairs exist for each node.
**Warning signs:** Flaky tests that pass/fail depending on timing.

### Pitfall 4: CancelledError Best-Effort Emit Failure
**What goes wrong:** When emitting RunCancelled, the event_sink.emit() itself could raise (if the platform adapter's SSE channel is already closed). If not wrapped in try/except, the original CancelledError is masked.
**Why it happens:** Platform SSE adapter may fail during cancellation.
**How to avoid:** Per D-12, wrap RunCancelled emission in try/except. Log the failure, then re-raise the original CancelledError.
**Warning signs:** Test sees different exception type than CancelledError.

### Pitfall 5: stream_mode Change Breaking CLI Progress
**What goes wrong:** Current CLI reads both 'updates' and 'custom' chunks from graph.astream. Dropping 'custom' (D-09) means agent_invoke_start, tool_start, llm_end, etc. no longer arrive as custom chunks. If CliEventSink still expects these as raw dicts, nothing renders.
**Why it happens:** The switch from custom chunks to typed events must be complete -- no hybrid state.
**How to avoid:** The CliEventSink receives typed events (ToolCalled, LlmCompleted, etc.) from AgentCallback via EventSink, not from the stream. The stream only carries update chunks for NodeCompleted detection. Ensure CliEventSink handles all the event types that the old _handle_stream_chunk handled.
**Warning signs:** CLI shows no progress during agent execution.

### Pitfall 6: Package Install Test venv Isolation
**What goes wrong:** `pip install .` in a temp venv pulls dependencies from PyPI. If the test environment has no internet, or PyPI is slow, the test times out.
**Why it happens:** Non-editable install requires full dependency resolution.
**How to avoid:** Use `--no-deps` for the srmf wheel install, pre-install dependencies from the existing venv's requirements. Or mark the test as `@pytest.mark.slow` and skip in fast CI runs. Alternative: use `pip install --no-build-isolation .` to reuse build backend.
**Warning signs:** Test takes >60 seconds or fails on dependency resolution.

### Pitfall 7: AgentCallback Async emit in Sync-Looking LangChain Callbacks
**What goes wrong:** AgentCallback extends AsyncCallbackHandler, so methods are async. But if LangChain invokes them in a sync context (some edge cases), `await sink.emit()` fails.
**Why it happens:** LangChain callback dispatch may vary between sync and async agent invocation paths.
**How to avoid:** Agents are invoked via `agent.ainvoke()` which uses async callbacks. Verify this is the only invocation path (it is -- AgentRunner.run() always uses ainvoke).
**Warning signs:** RuntimeError about await being used outside async context.

## Code Examples

### Complete Event Taxonomy (from Integration Plan, verified)
```python
# 11 events per D-01:
CANONICAL_EVENTS = [
    "AssessmentStarted",    # Service emits at run start
    "NodeStarted",          # Agent wrapper emits at wrapper entry
    "NodeCompleted",        # Service emits on astream update chunk
    "ToolCalled",           # AgentCallback.on_tool_start
    "ToolCompleted",        # AgentCallback.on_tool_end
    "ToolFailed",           # AgentCallback.on_tool_error
    "LlmCompleted",        # AgentCallback.on_llm_end
    "RunWarning",           # Service/AgentCallback on degraded conditions
    "RunCompleted",         # Service on successful completion
    "RunFailed",            # Service on error
    "RunCancelled",         # Service on CancelledError
]
```

### Emission Point Map
```
Service.run_assessment()
  |-- emit AssessmentStarted
  |-- graph.astream loop:
  |     |-- (agent wrapper emits NodeStarted via event_sink)
  |     |     |-- AgentCallback emits ToolCalled, ToolCompleted, ToolFailed, LlmCompleted
  |     |-- on update chunk: emit NodeCompleted, record_node in tracker
  |-- emit RunCompleted (success path)
  |-- emit RunFailed (error path)
  |-- emit RunCancelled (CancelledError path, best-effort)
```

### CollectorEventSink Pattern
```python
# tests/conftest.py or tests/helpers/
from srmf.events import AssessmentEvent

class CollectorEventSink:
    """Test utility: collects all emitted events for assertion."""

    def __init__(self) -> None:
        self.events: list[AssessmentEvent] = []

    async def emit(self, event: AssessmentEvent) -> None:
        self.events.append(event)

    def of_type(self, event_cls: type) -> list[AssessmentEvent]:
        return [e for e in self.events if isinstance(e, event_cls)]
```

### CancelledError Handler Pattern
```python
# In service.py run_assessment()
except asyncio.CancelledError:
    # Best-effort: emit RunCancelled, persist trace, then re-raise
    try:
        await sink.emit(RunCancelled(
            run_id=request.run_id,
            reason="unknown",
            findings_count=len(await self._assessment_store.fetch_all("findings")),
        ))
    except Exception:
        logger.warning("Failed to emit RunCancelled event", exc_info=True)
    # Persist partial execution trace
    if tracker.execution_trace:
        try:
            await self._assessment_store.persist(
                "execution_trace", "pipeline",
                {"trace": tracker.execution_trace, "cancelled": True},
            )
        except Exception:
            logger.warning("Failed to persist execution trace on cancel", exc_info=True)
    raise  # Always re-raise CancelledError
```

### Agent Wrapper DI Migration Pattern
```python
# Before (current):
writer, _emit = create_emit("identity")
# ...
ctx = AgentContext(state=state, ..., emit=_emit, tracker=tracker)

# After (Phase 15):
# event_sink passed as parameter from graph.py partial()
ctx = AgentContext(state=state, ..., event_sink=event_sink, tracker=tracker)
# NodeStarted emitted at top of wrapper
if event_sink:
    await event_sink.emit(NodeStarted(run_id=run_id, node_name="identity"))
```

## Wiring Dependency Chain

Understanding the order in which changes must propagate:

```
1. srmf/events.py (NEW)         -- no dependencies on existing code
2. srmf/interfaces.py           -- EventSink signature change (dict -> AssessmentEvent)
3. srmf/observability.py        -- AgentCallback takes event_sink; create_emit removed
4. srmf/agents/runner.py        -- AgentContext.emit -> event_sink
5. srmf/agents/graph.py         -- Pass event_sink via partial() to all wrappers
6. srmf/agents/*_agent.py (8)   -- Replace create_emit with event_sink parameter
7. srmf/service.py              -- Emit lifecycle events; remove on_stream_chunk; drop 'custom' stream_mode
8. srmf/cli.py                  -- CliEventSink replaces _handle_stream_chunk
```

Steps 1-2 are independent foundations. Steps 3-6 form a connected chain (observability + runner + graph + agents). Steps 7-8 are consumer changes. This dependency order constrains plan task ordering.

## CancelledError Audit Results

**Python version:** 3.12.3 (requires-python >= 3.11)
**CancelledError is BaseException:** Confirmed. NOT a subclass of Exception.

**Existing CancelledError handling in srmf/:**
- `srmf/service.py:365`: `except asyncio.CancelledError: raise` -- correct, explicit re-raise

**No `except BaseException` patterns found** in srmf/ directory. All exception handlers use `except Exception` or specific types, which naturally skip CancelledError.

**Assessment:** The codebase is already clean. D-14 audit is trivially satisfied. The only change needed is adding RunCancelled event emission before the re-raise.

## NodeStarted/NodeCompleted Emission Strategy

**Problem:** `stream_mode=['updates']` only produces chunks AFTER a node completes. There's no "node starting" signal from the stream itself.

**Current behavior:** Agent wrappers emit `_emit("agent_invoke_start")` via the custom stream writer. The CLI reads this as a custom chunk to mark nodes as "active."

**Phase 15 solution:** Agent wrappers emit `NodeStarted` via event_sink at the top of their execution. The service emits `NodeCompleted` when the update chunk arrives (same timing as current). This is accurate because:
- Each agent wrapper function is the graph node
- The wrapper calls `await event_sink.emit(NodeStarted(...))` first thing
- The service receives the update chunk after the wrapper returns
- The service calculates duration from the NodeStarted timestamp to now

**Tracker integration:** The service also calls `tracker.record_node()` when emitting NodeCompleted, fixing the Codex review note about tracker.record_node() living in CLI code.

## CLI Event Mapping

Current `_handle_stream_chunk` events that must map to CliEventSink:

| Old Custom Chunk step | New Typed Event | CliEventSink Action |
|----------------------|-----------------|---------------------|
| agent_invoke_start | NodeStarted | Set node status to "active", record start time |
| tool_start | ToolCalled | Update node hint with tool name |
| tool_end | ToolCompleted | Log result in verbose mode |
| tool_error | ToolFailed | Log error in verbose mode |
| llm_end | LlmCompleted | Log token usage in verbose mode |
| llm_content | (not in 11 events) | Deferred -- verbose LLM content display via RunWarning or dropped |
| llm_tool_call | (not in 11 events) | Deferred -- part of LlmCompleted or dropped |
| pre_compute_done | RunWarning or custom | Country indicators summary, short-circuit flag |
| store_read_done | RunWarning or custom | Scoring grade/score summary |
| agent_created | (not in 11 events) | Loop count tracking -- can be NodeStarted metadata |
| (update chunk) | NodeCompleted | Set node status to "completed", record elapsed |

**Events not in the 11 taxonomy:** llm_content, llm_tool_call, agent_created, pre_compute_done, store_read_done. These are CLI-specific rendering cues, not platform events. Options:
1. Add them as fields on existing events (e.g., LlmCompleted.content, LlmCompleted.tool_calls)
2. Use RunWarning for informational updates
3. Keep them as internal AgentCallback -> CliEventSink state (not part of the 11 public events)

**Recommendation:** Add optional fields to existing event types where natural (LlmCompleted gains input_tokens/output_tokens/model fields; ToolCalled gains args field). For CLI-only rendering cues (llm_content, pre_compute_done details), either add as optional fields or accept that verbose mode loses some granularity temporarily. The 11-event taxonomy is for platform consumers; the CLI can inspect event fields more deeply.

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 8.x + pytest-asyncio 0.23+ |
| Config file | pyproject.toml [tool.pytest.ini_options] |
| Quick run command | `.venv/bin/python -m pytest tests/test_events.py tests/test_service.py -q` |
| Full suite command | `.venv/bin/python -m pytest tests/ -q` |

### Phase Requirements -> Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| OBSV-01 | 11 typed event dataclasses, to_dict(), taxonomy | unit | `.venv/bin/python -m pytest tests/test_events.py -x` | Wave 0 |
| OBSV-01 | EventSink signature accepts AssessmentEvent | unit | `.venv/bin/python -m pytest tests/test_interfaces.py -x` | Exists (needs update) |
| OBSV-01 | AgentCallback emits typed events via EventSink | unit | `.venv/bin/python -m pytest tests/test_observability.py -x` | Wave 0 |
| OBSV-03 | CancelledError -> RunCancelled event + re-raise | unit | `.venv/bin/python -m pytest tests/test_service.py::TestSrmfService -x` | Exists (needs update) |
| QUAL-01 | Mock platform integration end-to-end | integration | `.venv/bin/python -m pytest tests/test_integration_platform.py -x` | Wave 0 |
| QUAL-01 | Concurrent run_id isolation | integration | `.venv/bin/python -m pytest tests/test_integration_platform.py::test_concurrent_isolation -x` | Wave 0 |
| QUAL-01 | Event sequence (Started first, Completed last) | integration | `.venv/bin/python -m pytest tests/test_integration_platform.py::test_event_sequence -x` | Wave 0 |
| QUAL-02 | CLI structural parity | integration | `.venv/bin/python -m pytest tests/test_cli_parity.py -x` | Wave 0 |
| SC5 | Package install + import | integration | `.venv/bin/python -m pytest tests/test_package_install.py -x` | Wave 0 |

### Sampling Rate
- **Per task commit:** `.venv/bin/python -m pytest tests/test_events.py tests/test_service.py tests/test_interfaces.py -x -q`
- **Per wave merge:** `.venv/bin/python -m pytest tests/ -q`
- **Phase gate:** Full suite green (769+ tests, including new ones) before /gsd:verify-work

### Wave 0 Gaps
- [ ] `tests/test_events.py` -- covers OBSV-01 (event dataclass shapes, to_dict, taxonomy)
- [ ] `tests/test_integration_platform.py` -- covers QUAL-01 (mock platform, event sequence, concurrency)
- [ ] `tests/test_cli_parity.py` -- covers QUAL-02 (structural scoring parity)
- [ ] `tests/test_package_install.py` -- covers SC5 (wheel install + import)
- [ ] CollectorEventSink utility in tests/conftest.py or tests/helpers/

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| `create_emit()` + `get_stream_writer()` | EventSink.emit(AssessmentEvent) | Phase 15 | All 8 agent files + observability.py + service.py |
| `on_stream_chunk` callback on run_assessment | `event_sink` parameter | Phase 15 | service.py signature, cli.py consumer |
| `stream_mode=['updates', 'custom']` | `stream_mode=['updates']` | Phase 15 | service.py graph.astream call |
| Raw dict events `{"agent": "...", "step": "tool_start"}` | Typed AssessmentEvent subclasses | Phase 15 | Entire observability pipeline |
| AgentContext.emit (raw function) | AgentContext.event_sink (EventSink) | Phase 15 | runner.py, all agent wrappers |

**Deprecated/outdated after Phase 15:**
- `create_emit()` function -- removed entirely from observability.py
- `get_stream_writer` import in observability.py -- removed
- `on_stream_chunk` parameter on `run_assessment()` -- removed
- `_handle_stream_chunk` function in cli.py -- replaced by CliEventSink
- Custom stream chunks via `stream_mode=['custom']` -- no longer emitted

## Open Questions

1. **Verbose LLM content display in CLI**
   - What we know: Current CLI renders LLM reasoning (llm_content) and tool call decisions (llm_tool_call) in verbose mode. These are not in the 11-event taxonomy.
   - What's unclear: Should LlmCompleted carry content/tool_calls as optional fields? Or should verbose rendering be dropped/simplified?
   - Recommendation: Add `content: str = ""` and `tool_calls: list[dict] = field(default_factory=list)` to LlmCompleted. These are opt-in fields -- platform ignores them, CLI uses them for verbose mode. Zero overhead when empty.

2. **Pre-compute custom events (pre_compute_done, pre_resolution_start/done)**
   - What we know: These provide CLI-specific progress hints (country indicator count, entity resolution status, short-circuit flag).
   - What's unclear: How to surface these through the 11-event taxonomy.
   - Recommendation: Use RunWarning for significant status changes (short-circuit detection). Pre-compute progress details can be NodeCompleted metadata (extra fields on NodeCompleted, or accepted as lost for v2.0 since they're CLI convenience).

3. **NodeStarted for pre_compute**
   - What we know: Pre_compute is not called via AgentRunner -- it's a direct function, not an agent wrapper. It calls `_emit("agent_invoke_start")` directly.
   - What's unclear: Does pre_compute get event_sink injected the same way as agent wrappers?
   - Recommendation: Yes. graph.py passes event_sink to pre_compute via partial(), same as other wrappers. Pre_compute emits NodeStarted at the top.

## Sources

### Primary (HIGH confidence)
- `srmf/interfaces.py` -- Current EventSink Protocol and NullEventSink implementation, verified line-by-line
- `srmf/observability.py` -- Current AgentCallback, UsageTracker, create_emit, verified line-by-line
- `srmf/service.py` -- Current SrmfService.run_assessment with on_stream_chunk, CancelledError handler, stream_mode
- `srmf/agents/runner.py` -- AgentContext dataclass with emit field, AgentRunner.run() callback wiring
- `srmf/cli.py` -- Current _handle_stream_chunk with all custom chunk handling
- `srmf/agents/identity_agent.py` (representative) -- Agent wrapper DI pattern with create_emit
- `docs/INTEGRATION_PLAN.md` -- Canonical event taxonomy, EventSink protocol, cancellation semantics
- `.planning/research/STACK.md` -- Stack rationale for @dataclass events over Pydantic
- `tests/test_service.py` -- Existing mock provider patterns and service test infrastructure
- Python 3.12.3 runtime verification -- CancelledError is BaseException, not Exception

### Secondary (MEDIUM confidence)
- LangGraph 1.1.2 `astream` with `stream_mode=['updates']` -- verified via local spike (produces `('updates', {node: state_update})` tuples)

### Tertiary (LOW confidence)
- None -- all findings verified against actual codebase and runtime behavior

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH -- all libraries already in project, no new dependencies
- Architecture: HIGH -- all patterns verified against existing code and integration plan
- Pitfalls: HIGH -- based on actual code analysis and local spikes
- Event taxonomy: HIGH -- canonical list from integration plan, confirmed in D-01
- CancelledError handling: HIGH -- verified Python 3.12 behavior locally

**Research date:** 2026-03-25
**Valid until:** 2026-04-25 (stable domain -- stdlib dataclasses, established project patterns)
