# Phase 15: Events, Quality & Verification - Context

**Gathered:** 2026-03-25
**Status:** Ready for planning

<domain>
## Phase Boundary

The pipeline emits a typed event stream via the EventSink protocol (replacing the current untyped dict-based emit pattern and the transitional on_stream_chunk callback), CancelledError propagates cleanly with a RunCancelled event, and end-to-end tests confirm the entire v2.0 refactor composes correctly with both mock platform adapters and CLI mode.

</domain>

<decisions>
## Implementation Decisions

### Event taxonomy
- **D-01:** Integration plan's 11 events are the canonical taxonomy (NOT the ROADMAP's domain-oriented list). Events: AssessmentStarted, NodeStarted, NodeCompleted, ToolCalled, ToolCompleted, ToolFailed, LlmCompleted, RunWarning, RunCompleted, RunFailed, RunCancelled. ROADMAP event names to be updated to match.
- **D-02:** EventSink Protocol evolves from `emit(event: dict)` to `emit(event: AssessmentEvent)` — typed base class. NullEventSink updated to match. Import via `from __future__ import annotations` string annotation in interfaces.py to avoid import cycle with events.py.
- **D-03:** Events are plain `@dataclass` (not frozen, not Pydantic). `event_type` has class-level default, `timestamp` set in `__post_init__`. AssessmentEvent base class with `run_id`, `timestamp`, `event_type`, `schema_version`.
- **D-04:** `to_dict()` method on AssessmentEvent base class using `dataclasses.asdict()`. Platform SSE adapter calls `event.to_dict()` for JSON serialization.
- **D-05:** Service awaits each `sink.emit(event)` call — ordered, predictable, no fire-and-forget. NullEventSink.emit() is a no-op so zero overhead.

### Event emission wiring
- **D-06:** Service emits lifecycle events (AssessmentStarted, RunCompleted, RunFailed, RunCancelled). AgentCallback emits tool/LLM events (ToolCalled, ToolCompleted, ToolFailed, LlmCompleted). Service emits NodeStarted/NodeCompleted by observing update chunks from graph.astream.
- **D-07:** EventSink added to AgentContext dataclass (replacing the current raw `emit` field). AgentCallback receives event_sink in constructor, constructs typed events and awaits `sink.emit(event)`. Same DI pattern as llm_provider.
- **D-08:** `create_emit()` / `get_stream_writer()` mechanism in observability.py is removed (dead code after typed events). AgentCallback emits typed events via EventSink instead of raw stream writer dicts.
- **D-09:** graph.astream stays with `stream_mode=['updates']` only (drop 'custom'). Service observes update chunks for NodeStarted/NodeCompleted events.

### CLI progress bridge
- **D-10:** Full replacement — CliEventSink receives typed events and drives Rich rendering. `on_stream_chunk` callback removed from `run_assessment()` signature. Matches integration plan's intended API: `run_assessment(request, event_sink) -> AssessmentResult`.
- **D-11:** CliEventSink lives in `srmf/cli.py` — Rich rendering is CLI-specific. Platform never imports cli.py.

### Cancellation behavior
- **D-12:** CancelledError handling in service: emit RunCancelled event (best-effort, wrapped in try/except), persist partial execution trace to AssessmentStore, then re-raise. Partial findings already in store from tools that completed before cancel.
- **D-13:** Re-raise only — no partial AssessmentResult returned on cancel. Platform determines run status from caught CancelledError. Aligns with integration plan: "run status is platform-owned."
- **D-14:** Light audit of `except BaseException` and explicit `except (Exception, CancelledError)` patterns. Standard `except Exception` is safe on Python 3.9+ (CancelledError is BaseException). Verify Python >= 3.9 in pyproject.toml.
- **D-15:** RunCancelled event includes `reason: str = 'unknown'` field. Service emits with default; platform can determine specific reason externally.

### UsageTracker
- **D-16:** UsageTracker kept alongside events. Events are for external consumers (platform SSE, CLI rendering). Tracker is for internal metrics (RunMetadata). Different purposes, no coupling between them.

### Verification strategy
- **D-17:** Integration test (QUAL-01): Realistic mock platform — in-memory mock providers simulating real platform behavior (provider latency, concurrent calls, error scenarios). Includes concurrency test: two SrmfService instances running in parallel with different run_ids, verifying results don't cross-contaminate (proves DATA-03 run_id isolation end-to-end).
- **D-18:** Integration test also verifies typed events: mock EventSink (CollectorEventSink) collects all emitted events, test asserts AssessmentStarted first, NodeStarted/NodeCompleted pairs, RunCompleted last.
- **D-19:** CLI parity test (QUAL-02): Structural parity — compare ScoringOutcome fields (composite score, per-theme scores, traffic light, confidence grade, red flags) and report section presence. Not byte-for-byte (LLM narrative varies between runs). Mocked LLM for CI, live LLM optional (@pytest.mark.live).
- **D-20:** Package install test (SC5): Automated pytest — builds wheel via pip install into temp venv, imports srmf.service.SrmfService, verifies package data accessible.

### Event testing
- **D-21:** CollectorEventSink test utility — implements EventSink, appends all events to a list. Tests pass it to service/AgentCallback, assert on collected events. Lives in tests/conftest.py or tests/helpers/.

### Claude's Discretion
- Plan sequencing and task breakdown
- Exact CliEventSink implementation (which Rich components map to which events)
- CollectorEventSink implementation details
- How RunWarning events are triggered (BrightData unavailable, fallback model used, etc.)
- Mock provider implementations for integration test (latency simulation, error injection)
- Whether `create_emit` removal also removes `get_stream_writer` import from observability.py entirely

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Integration architecture
- `docs/INTEGRATION_PLAN.md` §Event System — Canonical event taxonomy: AssessmentEvent base + 11 typed subclasses. EventSink Protocol signature. Platform SSE bridging pattern.
- `docs/INTEGRATION_PLAN.md` §Cancellation Semantics — CancelledError propagation rules, RunCancelled event, partial state retention.
- `docs/INTEGRATION_PLAN.md` §Phase 5: Events & Errors — Steps 39-45: create events.py, replace ad-hoc dicts, adapt CLI to consume typed events, cancellation support.
- `docs/INTEGRATION_PLAN.md` §Files to Change — `srmf/events.py` (new), `srmf/observability.py` (emit typed events), `srmf/cli.py` (thin adapter, render events via Rich).

### Current event/observability code
- `srmf/interfaces.py` lines 164-174 — Current EventSink Protocol (`emit(dict)`) + NullEventSink. Must evolve to `emit(AssessmentEvent)`.
- `srmf/observability.py` — AgentCallback (tool/LLM lifecycle), UsageTracker (metrics accumulator), create_emit() (stream writer factory — to be removed).
- `srmf/service.py` — SrmfService.run_assessment() with current on_stream_chunk callback (to be removed) and graph.astream stream_mode.

### Agent DI path
- `srmf/agents/runner.py` lines 35-45 — AgentContext dataclass with current `emit` field (to become `event_sink`). AgentRunner.run() passes callbacks to agent.ainvoke().

### Prior phase context
- `.planning/phases/14-service-api-error-taxonomy/14-CONTEXT.md` — D-09 (Phase 15 evolves stream to typed events), D-03 (event_sink defaults to NullEventSink).
- `.planning/phases/11-protocols-providers/11-CONTEXT.md` — D-05 (EventSink Protocol + NullEventSink scope), D-19 (@runtime_checkable).

### Research artifacts
- `.planning/research/STACK.md` §Event models — Rationale for @dataclass over Pydantic for events. Non-frozen, __post_init__ for timestamp.
- `.planning/research/ARCHITECTURE.md` — SrmfService <-> EventSink interaction: fire-and-forget signals, no backpressure.

### Requirements
- `.planning/REQUIREMENTS.md` §Observability — OBSV-01 (11 typed events), OBSV-03 (CancelledError propagation)
- `.planning/REQUIREMENTS.md` §Quality — QUAL-01 (integration test), QUAL-02 (CLI parity test)

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `srmf/observability.py:AgentCallback` — Already tracks tool_start/tool_end/llm_start/llm_end lifecycle. Emit calls convert to typed event construction + EventSink.emit().
- `srmf/observability.py:UsageTracker` — Stays as internal accumulator for RunMetadata. No changes needed.
- `srmf/interfaces.py:NullEventSink` — Exists, needs signature update from dict to AssessmentEvent.
- `srmf/service.py:run_assessment()` — Graph streaming loop already observes update chunks for node tracking. NodeStarted/NodeCompleted events emitted from this loop.
- `srmf/agents/runner.py:AgentContext` — Already carries emit field + llm_provider. event_sink replaces emit using same pattern.

### Established Patterns
- `@dataclass` for all new data types (AssessmentEvent follows RunContext, ToolDeps, RuntimeServices pattern)
- `from __future__ import annotations` for string type annotations avoiding import cycles
- `AgentContext` as the DI carrier for agent-scoped dependencies
- `@runtime_checkable` on all Protocol classes (Phase 11 D-19)
- Test fixtures in tests/conftest.py for shared utilities

### Integration Points
- `srmf/events.py` — NEW file. AssessmentEvent base + 11 subclasses.
- `srmf/interfaces.py` — EventSink.emit() signature change: dict -> AssessmentEvent
- `srmf/observability.py` — AgentCallback takes EventSink, emits typed events. create_emit() removed.
- `srmf/service.py` — on_stream_chunk removed. Service emits lifecycle events via EventSink. stream_mode drops 'custom'.
- `srmf/agents/runner.py` — AgentContext.emit replaced with AgentContext.event_sink.
- `srmf/cli.py` — CliEventSink class added, drives Rich rendering from typed events. on_stream_chunk callback removed.
- All 7 agent wrappers — Pass event_sink through AgentContext instead of raw emit function.

</code_context>

<specifics>
## Specific Ideas

- Integration plan's event list is authoritative — ROADMAP names (PhaseStarted, FindingRecorded, etc.) are NOT implemented. Update ROADMAP to match integration plan names.
- on_stream_chunk was a Phase 14 transitional bridge, never in the integration plan's API design. Phase 15 removes it cleanly.
- Codex review note (ROADMAP Phase 14 Notes): "tracker.record_node() lives in CLI callback, not service." Fixed by Phase 15 — service emits NodeStarted/NodeCompleted events from the astream loop, and UsageTracker.record_node() is called from the same loop inside the service.
- The integration plan's RichEventSink example (`.planning/research/STACK.md`) shows the pattern: isinstance-dispatch on event type to select Rich rendering behavior.
- Python 3.9+ means CancelledError is BaseException — standard `except Exception` blocks already don't catch it. Light audit for `except BaseException` patterns only.

</specifics>

<deferred>
## Deferred Ideas

- Cooperative cancellation token — deferred per REQUIREMENTS.md
- Domain-specific events (FindingRecorded, ScoreCalculated, RedFlagTriggered, NarrativeGenerated) — can be added incrementally if platform needs them
- Event batching/buffering for high-throughput platform scenarios — not needed for v2.0
- Event persistence (writing events to AssessmentStore) — platform concern, not SRMF library

</deferred>

---

*Phase: 15-events-quality-verification*
*Context gathered: 2026-03-25*
