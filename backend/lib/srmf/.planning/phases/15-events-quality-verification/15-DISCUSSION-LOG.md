# Phase 15: Events, Quality & Verification - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md -- this log preserves the alternatives considered.

**Date:** 2026-03-25
**Phase:** 15-events-quality-verification
**Areas discussed:** Event taxonomy, CLI progress bridge, Cancellation behavior, Verification scope, UsageTracker evolution, Event testing strategy, on_stream_chunk removal scope

---

## Event Taxonomy

| Option | Description | Selected |
|--------|-------------|----------|
| Integration plan list | 11 events matching existing observability hooks: AssessmentStarted, NodeStarted, NodeCompleted, ToolCalled, ToolCompleted, ToolFailed, LlmCompleted, RunWarning, RunCompleted, RunFailed, RunCancelled | ✓ |
| Merged (both lists) | ~15 events combining infrastructure lifecycle + domain events (FindingRecorded, ScoreCalculated, RedFlagTriggered, NarrativeGenerated) | |
| Integration plan + key domain events | Integration plan's 11 + ScoreCalculated and RedFlagTriggered only (~13 events) | |

**User's choice:** Integration plan list
**Notes:** ROADMAP and Integration Plan had different event lists. Integration plan is the authoritative architecture doc.

### EventSink Protocol evolution

| Option | Description | Selected |
|--------|-------------|----------|
| Typed (emit(AssessmentEvent)) | Matches integration plan signature. Platform can isinstance-dispatch on event types. | ✓ |
| Keep dict, add typed factory | emit() stays dict-based, factory creates typed events that serialize to dict. Less type safety. | |

**User's choice:** Typed
**Notes:** None

### Import dependency (interfaces.py -> events.py)

| Option | Description | Selected |
|--------|-------------|----------|
| Fine as-is | from __future__ import annotations avoids runtime import cycle. events.py is stdlib-only. | ✓ |
| Keep dict in Protocol | Less coupling but less type safety at Protocol level. | |

**User's choice:** Fine as-is

### Event serialization

| Option | Description | Selected |
|--------|-------------|----------|
| to_dict() on base | AssessmentEvent gets to_dict() via dataclasses.asdict(). Platform convenience. | ✓ |
| Leave to consumers | Platform calls dataclasses.asdict() directly. | |
| You decide | | |

**User's choice:** to_dict() on base

### Emit semantics

| Option | Description | Selected |
|--------|-------------|----------|
| Await each emit | Simple, ordered, predictable. NullEventSink no-op. | ✓ |
| Fire-and-forget | asyncio.create_task. Out of order risk. | |

**User's choice:** Await each emit

### Emit wiring location

| Option | Description | Selected |
|--------|-------------|----------|
| Service + AgentCallback | Service emits lifecycle events. AgentCallback emits tool/LLM events. NodeStarted/NodeCompleted from service stream loop. | ✓ |
| Service only | All events from service.py. Requires parsing raw stream data. | |
| You decide | | |

**User's choice:** Service + AgentCallback

### EventSink DI path to AgentCallback

| Option | Description | Selected |
|--------|-------------|----------|
| EventSink on AgentContext | Replaces ctx.emit with ctx.event_sink. Same DI pattern as llm_provider. | ✓ |
| EventSink on ToolDeps | Longer path, mixes concerns. | |
| You decide | | |

**User's choice:** EventSink on AgentContext
**Notes:** User asked what the integration plan said about this. Plan doesn't specify the exact wiring -- it's an implementation detail. AgentContext is the established pattern.

---

## CLI Progress Bridge

| Option | Description | Selected |
|--------|-------------|----------|
| Full replacement | CliEventSink drives Rich rendering. Remove on_stream_chunk. Clean break. | ✓ |
| Typed events + keep on_stream_chunk | Both mechanisms. Transitional. More code paths. | |
| You decide | | |

**User's choice:** Full replacement

### CliEventSink location

| Option | Description | Selected |
|--------|-------------|----------|
| In srmf/cli.py | Rich rendering is CLI-specific. Platform never imports cli.py. | ✓ |
| In srmf/observability.py | Groups observability but adds CLI dependency to library layer. | |
| You decide | | |

**User's choice:** In srmf/cli.py

### create_emit() removal

| Option | Description | Selected |
|--------|-------------|----------|
| Remove | Delete create_emit() from observability.py. AgentCallback uses EventSink. | ✓ |
| Keep alongside for debug | Keep for --debug mode raw logging. More code to maintain. | |
| You decide | | |

**User's choice:** Remove

### graph.astream stream_mode

| Option | Description | Selected |
|--------|-------------|----------|
| Keep astream with updates only | stream_mode=['updates']. Service emits NodeStarted/NodeCompleted from update chunks. | ✓ |
| Switch to ainvoke | Simpler but loses node-level granularity. | |
| You decide | | |

**User's choice:** Keep astream with updates only

---

## Cancellation Behavior

| Option | Description | Selected |
|--------|-------------|----------|
| Emit + re-raise | Emit RunCancelled, persist trace, re-raise CancelledError. | ✓ |
| Just propagate (current) | Current behavior, no event, no explicit handling. | |
| You decide | | |

**User's choice:** Emit + re-raise

### CancelledError audit

| Option | Description | Selected |
|--------|-------------|----------|
| Verify + light audit | Confirm Python >= 3.9, audit except BaseException only. Standard except Exception is safe. | ✓ |
| Full audit regardless | Audit all except blocks. | |
| You decide | | |

**User's choice:** Verify + light audit

### Partial result on cancel

| Option | Description | Selected |
|--------|-------------|----------|
| Re-raise only | No partial AssessmentResult. Platform determines status. | ✓ |
| Return partial result | Assemble partial result, add warning. Complicates contract. | |

**User's choice:** Re-raise only

### RunCancelled reason field

| Option | Description | Selected |
|--------|-------------|----------|
| Include with default | reason: str = 'unknown'. Platform can determine specific reason. | ✓ |
| No reason field | Just run_id + timestamp. | |
| You decide | | |

**User's choice:** Include with default

---

## Verification Scope

### Integration test depth (QUAL-01)

| Option | Description | Selected |
|--------|-------------|----------|
| Minimal mock providers | In-memory mocks proving DI contract. Mocked LLM. | |
| Realistic mock platform | Elaborate mocks simulating latency, concurrent calls, error scenarios. | ✓ |
| You decide | | |

**User's choice:** Realistic mock platform

### Concurrency test

| Option | Description | Selected |
|--------|-------------|----------|
| Yes, include concurrency | Two parallel SrmfService instances, verify no cross-contamination. | ✓ |
| Single assessment only | One mock assessment proves DI contract. | |
| You decide | | |

**User's choice:** Yes, include concurrency

### Event verification in integration test

| Option | Description | Selected |
|--------|-------------|----------|
| Yes, verify events | Mock EventSink collects events, assert sequence. | ✓ |
| Events tested separately | Separate unit tests for events. | |
| You decide | | |

**User's choice:** Yes, verify events

### CLI parity definition (QUAL-02)

| Option | Description | Selected |
|--------|-------------|----------|
| Structural parity | Compare ScoringOutcome fields, report section presence. Not byte-for-byte. | ✓ |
| Strict byte parity | Diff baseline output. Brittle. | |
| Score-only parity | Composite score, traffic light, confidence grade only. | |

**User's choice:** Structural parity

### CLI parity LLM usage

| Option | Description | Selected |
|--------|-------------|----------|
| Mocked LLM | Deterministic, fast, CI-friendly. | |
| Live LLM with tolerance | Real LLM, tolerance band. Slow, flaky. | |
| Both (mocked CI, live optional) | Mocked for CI, @pytest.mark.live for manual runs. | ✓ |

**User's choice:** Both

### Package install test (SC5)

| Option | Description | Selected |
|--------|-------------|----------|
| Automated pytest | Build wheel, import, verify package data. CI-friendly. | ✓ |
| Manual verification | Document steps as checklist. | |
| You decide | | |

**User's choice:** Automated pytest

---

## UsageTracker Evolution

| Option | Description | Selected |
|--------|-------------|----------|
| Keep alongside | Tracker stays as internal accumulator. Events for external consumers. Different purposes. | ✓ |
| Replace with event accumulator | New EventAccumulator listens to events. Circular feel. | |
| You decide | | |

**User's choice:** Keep alongside

---

## Event Testing Strategy

| Option | Description | Selected |
|--------|-------------|----------|
| CollectorEventSink | Test utility appending events to list. Assert on collected events. | ✓ |
| Mock + assert_called | unittest.mock.AsyncMock. Standard but less readable. | |
| You decide | | |

**User's choice:** CollectorEventSink

---

## on_stream_chunk Removal Scope

| Option | Description | Selected |
|--------|-------------|----------|
| Remove (matches plan) | run_assessment(request, event_sink). Integration plan's intended API. | ✓ |
| You decide | | |

**User's choice:** Remove
**Notes:** User asked what the integration plan said. on_stream_chunk doesn't exist in the plan at all -- it was a Phase 14 transitional bridge. Plan always intended typed events as the sole mechanism.

---

## Claude's Discretion

- Plan sequencing and task breakdown
- CliEventSink Rich component mapping
- CollectorEventSink implementation details
- RunWarning event triggers
- Mock provider implementations for integration test
- create_emit removal scope

## Deferred Ideas

- Domain-specific events (FindingRecorded, ScoreCalculated, etc.) -- add incrementally if platform needs
- Cooperative cancellation token -- deferred per REQUIREMENTS.md
- Event batching/buffering -- not needed for v2.0
- Event persistence to AssessmentStore -- platform concern
