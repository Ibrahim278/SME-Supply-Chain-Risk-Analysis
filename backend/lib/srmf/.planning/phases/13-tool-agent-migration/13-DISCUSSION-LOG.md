# Phase 13: Tool & Agent Migration - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-03-25
**Phase:** 13-tool-agent-migration
**Areas discussed:** ToolDeps evolution, Mutable state migration, Migration ordering, Adapter strategy, Agent wrapper signatures, pre_compute migration, Test migration strategy, Registry/build_toolsets wiring, Tool constructor patterns, prompts.py migration, CLI wiring changes, Screening.py UFLPA fallback, BrightData tools migration, store/ package removal, SummarizeTool deps

---

## ToolDeps Evolution

| Option | Description | Selected |
|--------|-------------|----------|
| Through RunContext only | RunContext for immutable reads, assessment_store for mutable writes. Remove store: DataStore. | ✓ |
| Flatten into ToolDeps | Add config_snapshot, reference_data_provider as top-level fields | |
| You decide | Claude's discretion | |

**User's choice:** Through RunContext only (aligns with integration plan step 23)
**Notes:** User asked to check what the integration plan says before choosing. Plan prescribes RunContext in ToolDeps for config/reference access.

---

## Mutable State Migration

| Option | Description | Selected |
|--------|-------------|----------|
| 1:1 swap | Replace every store.persist()/fetch()/save_*() with AssessmentStore equivalent | ✓ |
| Narrow the API first | Clean up generic persist/fetch to typed methods before swapping | |
| You decide | Claude's discretion | |

**User's choice:** 1:1 swap — AssessmentStore Protocol already has all required methods

---

## Migration Ordering

| Option | Description | Selected |
|--------|-------------|----------|
| By data access type | Plan 1: config reads, Plan 2: ref data reads, Plan 3: mutable state, Plan 4: cleanup | ✓ |
| By module grouping | Plan 1: wiring, Plan 2: all tools, Plan 3: all agents, Plan 4: removal | |
| Two plans only | Plan 1: everything, Plan 2: removal | |
| You decide | Claude's discretion | |

**User's choice:** By data access type — 4 incremental plans, each independently testable

---

## Adapter Strategy

| Option | Description | Selected |
|--------|-------------|----------|
| Skip adapter, migrate directly | 4 incremental plans with tests sufficient | |
| Build adapter in Plan 1 | LegacyDataStoreAdapter delegates to providers as safety net | ✓ |
| You decide | Claude's discretion | |

**User's choice:** Build adapter in Plan 1 — safety net during incremental migration

---

## Agent Wrapper Signatures

| Option | Description | Selected |
|--------|-------------|----------|
| Replace with assessment_store (narrow) | Direct 1:1 rename, build_graph() extracts from RuntimeServices | ✓ |
| Pass RuntimeServices | Agents see everything — violates interface segregation | |
| You decide | Claude's discretion | |

**User's choice:** Narrow params — aligns with plan's RuntimeServices-at-graph-level pattern
**Notes:** User asked to check plan alignment. Plan says build_graph() accepts RuntimeServices; agent wrappers get narrow params extracted by graph closures.

---

## pre_compute Migration

| Option | Description | Selected |
|--------|-------------|----------|
| Two params | assessment_store + reference_data as explicit keyword args | ✓ |
| Through RunContext | RunContext for ref data, still need assessment_store separately | |
| You decide | Claude's discretion | |

**User's choice:** Two explicit params — matches agent wrapper pattern

---

## Test Migration Strategy

| Option | Description | Selected |
|--------|-------------|----------|
| Migrate alongside code | Each plan updates its tests, green after every plan | ✓ |
| Separate test migration plan | Production code first, fix all tests in dedicated Plan 4 sweep | |
| You decide | Claude's discretion | |

**User's choice:** Migrate alongside code — tests stay green after every plan

---

## Registry/build_toolsets Wiring

| Option | Description | Selected |
|--------|-------------|----------|
| ToolDeps carries everything | build_toolsets extracts from ToolDeps (RunContext + assessment_store) | ✓ |
| Pass RuntimeServices | Change build_toolsets to accept RuntimeServices | |
| You decide | Claude's discretion | |

**User's choice:** ToolDeps carries everything — no signature change to build_toolsets

---

## Tool Constructor Patterns

| Option | Description | Selected |
|--------|-------------|----------|
| Specific typed deps | Config tools get config_snapshot, ref data tools get ref_snapshot, mutable tools get assessment_store | ✓ |
| Pass ToolDeps or RunContext | Tools take full container, have access to more than needed | |
| You decide | Claude's discretion | |

**User's choice:** Specific typed deps — each tool declares exactly what it needs

---

## prompts.py Migration

| Option | Description | Selected |
|--------|-------------|----------|
| Include in Phase 13 | Same category as DataStore migration, fits Plan 3 | ✓ |
| Defer to Phase 14 | Keep Phase 13 focused on DataStore only | |
| You decide | Claude's discretion | |

**User's choice:** Include in Phase 13 — removes module-level cache, uses PromptSnapshot

---

## CLI Wiring Changes

| Option | Description | Selected |
|--------|-------------|----------|
| Inline snapshot creation | CLI calls create_snapshot()/resolve_snapshot() directly, temporary until Phase 14 | ✓ |
| Helper function | Extract into shared helper that both CLI and SrmfService call | |
| You decide | Claude's discretion | |

**User's choice:** Inline snapshot creation — per Phase 12 D-12

---

## Screening.py UFLPA Fallback

| Option | Description | Selected |
|--------|-------------|----------|
| Pass ref_data to orchestrator | Replace store=None with ref_data: ReferenceDataSnapshot | ✓ |
| Pre-build CheckUflpaTool | Pass pre-constructed tool instance | |
| You decide | Claude's discretion | |

**User's choice:** Pass ref_data — narrow dependency, same pattern as other reference data tools

---

## BrightData Tools Migration

| Option | Description | Selected |
|--------|-------------|----------|
| config_snapshot | BrightdataSearchTool(config: AssessmentConfigSnapshot) for source catalog access | ✓ |
| You decide | Claude's discretion | |

**User's choice:** config_snapshot — aligns with integration plan (source_catalog is config data)

---

## store/ Package Removal

| Option | Description | Selected |
|--------|-------------|----------|
| Delete entire store/ package | store/base.py, store/file_store.py, store/__init__.py all deleted | ✓ |
| Keep store/ with type exports | Delete ABC/impl but keep package for re-exporting types | |
| You decide | Claude's discretion | |

**User's choice:** Delete entire package — SC3 requires zero DataStore hits in production code

---

## SummarizeTool Deps

| Option | Description | Selected |
|--------|-------------|----------|
| Two specific deps | Keeps ToolDeps constructor, internally splits config_snapshot + assessment_store | ✓ |
| You decide | Claude's discretion | |

**User's choice:** Two specific deps — aligns with integration plan (page_cache → assessment_store)

---

## Claude's Discretion

- LegacyDataStoreAdapter implementation details
- Type alias relocation targets (models.py vs snapshots.py vs interfaces.py)
- Internal caching within migrated tools
- Plan task breakdown

## Deferred Ideas

None — discussion stayed within phase scope
