# Phase 14: Service API & Error Taxonomy - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-03-25
**Phase:** 14-service-api-error-taxonomy
**Areas discussed:** SrmfService constructor contract, Error taxonomy scope, CLI extraction boundary, AssessmentResult shape

---

## SrmfService Constructor Contract

| Option | Description | Selected |
|--------|-------------|----------|
| Individual providers (A) | 8-param constructor per integration plan — explicit, no coupling to RuntimeServices | ✓ |
| RuntimeServices as sole param (B) | Simple 1-param, but forces full container construction | |
| Hybrid with overrides (C) | RuntimeServices + individual overrides, confusing precedence | |

**User's choice:** Option A — individual providers
**Notes:** Aligns with integration plan and dependency inversion. RuntimeServices stays as CLI convenience.

---

## Error Taxonomy Scope

### Classification depth

| Option | Description | Selected |
|--------|-------------|----------|
| Service boundary only (A) | Wrap graph.astream in try/except at service level | |
| Full audit all ~20+ catches (B) | Reclassify every tool-level except Exception | |
| Service boundary + runner.py (C) | Service level + AgentRunner retry/fallback conversion | ✓ |

**User's choice:** Option C — service boundary + runner.py
**Notes:** Runner is the critical error-handling chokepoint. Tool-level catches return ToolResult (not exceptions), so already structured.

### ExternalServiceError context

| Option | Description | Selected |
|--------|-------------|----------|
| Simple message string (A) | Like ConfigurationError today | |
| Structured fields (B) | service, status_code, retriable fields for platform retry logic | ✓ |

**User's choice:** Option B — structured fields
**Notes:** Platform ARQ retry logic needs programmatic access to error metadata.

---

## CLI Extraction Boundary

### Preflight checks

| Option | Description | Selected |
|--------|-------------|----------|
| Stay in CLI (A) | CLI UX concern, platform has own health checks | ✓ |
| Move to service validate() (B) | Optional method, adds surface area | |

**User's choice:** Option A (recommended)

### Event stream consumption

| Option | Description | Selected |
|--------|-------------|----------|
| Service yields raw graph stream (A) | CLI parses stream, Phase 15 evolves to typed events | ✓ |
| Events via EventSink only (B) | Clean but requires typed events (Phase 15 scope) | |
| Both: result + on_stream callback (C) | Convenience back door, could leak | |

**User's choice:** Option A (recommended) — with Phase 15 evolving to B

### BrightData module bridge

| Option | Description | Selected |
|--------|-------------|----------|
| Service handles internally (A) | Implementation detail, caller doesn't know | ✓ |
| CLI responsibility (B) | Service stays clean, CLI sets bridge | |

**User's choice:** Option A (recommended)

---

## AssessmentResult Shape

### Dataclass vs Pydantic

| Option | Description | Selected |
|--------|-------------|----------|
| Frozen dataclasses (A) | stdlib-only, consistent with v2.0 pattern | ✓ |
| Pydantic models (B) | Consistent with ScoringOutcome, built-in serialization | |

**User's choice:** Option A (recommended)

### Findings inclusion

| Option | Description | Selected |
|--------|-------------|----------|
| Opt-in via AssessmentOptions (A) | Default lightweight result, findings on request | ✓ |
| Always include (B) | Simpler but can be large | |

**User's choice:** Option A (recommended)

### schema_version

| Option | Description | Selected |
|--------|-------------|----------|
| Simple string version (A) | Start at "1", bump on breaking changes | ✓ |
| No version yet (B) | YAGNI until second version | |

**User's choice:** Option A (recommended)

---

## Additional Items Flagged

### AssessmentStore per-run construction
Initially flagged as a potential gap — service takes assessment_store in constructor but store is per-run. Resolved: the integration plan already accounts for this by making the service per-run (constructed fresh per assessment). Not a problem.

### HTTP client lifecycle
Deferred from Phase 10/11 for Phase 14 confirmation. Decision: caller owns lifecycle, service never closes http_client. Standard DI pattern.

## Claude's Discretion

- RunMetadata exact fields
- Plan sequencing and task breakdown
- Stream yielding mechanism (async generator vs callback vs passthrough)
- Whether to add SrmfService.from_services() convenience classmethod
- Internal error mapping in runner.py

## Deferred Ideas

- Typed EventSink events — Phase 15
- CancelledError propagation + RunCancelled — Phase 15
- CliEventSink with Rich rendering — Phase 15
- Cooperative cancellation token — deferred per REQUIREMENTS.md
