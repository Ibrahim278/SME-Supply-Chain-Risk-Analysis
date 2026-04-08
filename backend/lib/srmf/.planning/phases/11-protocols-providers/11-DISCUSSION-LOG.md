# Phase 11: Protocols & Providers - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-03-25
**Phase:** 11-protocols-providers
**Areas discussed:** Provider module layout, Singleton elimination, EventSink scope, AssessmentStore boundary, LlmProvider contract, ReferenceDataProvider surface, Agent DI fix, CLI wiring, BrightDataClient Protocol, ConfigProvider/PromptProvider split, Module cleanup, HttpClient, Provider factory design, Testing

---

## Provider Module Layout

| Option | Description | Selected |
|--------|-------------|----------|
| srmf/providers/ sub-package | providers/__init__.py + per-provider files. Clean grouping. | ✓ |
| Flat in srmf/ | srmf/file_config_provider.py etc. No new package but 6 new top-level files. | |
| Single srmf/providers.py | All 6 implementations in one module. Compact but 400+ lines. | |

**User's choice:** srmf/providers/ sub-package

---

## Singleton Elimination

| Option | Description | Selected |
|--------|-------------|----------|
| Kill module caches, fresh per run | Provider instance IS the cache boundary. Multi-run safe. | ✓ |
| Move caches into provider instances | Same performance, multi-run safe, more code in providers. | |
| Key caches by settings hash | Module-level caches stay, subtle edge cases. | |

**User's choice:** Kill module caches, fresh per run

---

## EventSink Scope

| Option | Description | Selected |
|--------|-------------|----------|
| Protocol + NullEventSink | Define Protocol, build NullEventSink, wire through DI. Phase 15 adds real events. | ✓ |
| Protocol only, Optional everywhere | Define Protocol, no default impl. Optional[EventSink] in signatures. | |
| Defer entirely to Phase 15 | Only 6 Protocols in Phase 11. Breaks PROV-01. | |

**User's choice:** Protocol + NullEventSink

---

## AssessmentStore Boundary

| Option | Description | Selected |
|--------|-------------|----------|
| Thin protocol + minimal impl | Phase 11: Protocol + basic FileAssessmentStore. Phase 12: run_id isolation. | ✓ |
| Full FileAssessmentStore now | Pull DATA-03 forward. Phase 12 only needs RunContext. | |
| Protocol only, no impl | Breaks PROV-02. | |

**User's choice:** Thin now + evolve in Phase 12
**Notes:** User confirmed Phase 12 roadmap already covers run_id isolation (DATA-03) and RunContext (DATA-04).

---

## LlmProvider Contract

Extended discussion with Codex consultation. Multiple iterations.

### Initial options considered:

| Option | Description | Selected |
|--------|-------------|----------|
| Three explicit methods | get_llm(agent_name), get_summarize_llm(), get_embeddings() | |
| Unified get_llm(name) | name can be "identity", "summarize", etc. + get_embeddings() | |
| Role-based with Literal | get_llm(role: Literal["default","summarize"], model=None) | |
| Simple get_llm(model=None) | Provider routes internally based on model string | |

### Codex consultation:

Codex recommended 4-method Protocol: get_agent_llm(role: AgentRole), get_agent_fallback_llm(role), get_summarize_llm(), get_embeddings(). Rationale: hides config properly, supports platform routing, fixes DI leak.

### User corrections:

1. "Why are we baking agent roles into the LLM? It should be default or summarize" — correctly identified that per-agent model dispatch doesn't belong in the LLM provider Protocol.
2. "Summarize could be same or different, so why not just get_llm(role)?" — pointed out summarize endpoint difference is an implementation detail.
3. "Why can't fallback be internalized?" — challenged the need for a separate fallback method.
4. "Why is it necessary to expose the model? Isn't that config-defined?" — challenged model param exposure.
5. Resolution: per-agent model overrides exist since Phase 7 as env vars. The model param on get_llm() serves this existing feature. Agent-to-model mapping stays in caller.

### Final decision:

| Option | Description | Selected |
|--------|-------------|----------|
| get_llm(model=None), get_summarize_llm(), get_embeddings() | 3 methods. model param for per-agent overrides. Summarize separate (different endpoint/key). | ✓ |

**User's choice:** 3-method Protocol matching existing Phase 7+ pattern

---

## ReferenceDataProvider Surface

| Option | Description | Selected |
|--------|-------------|----------|
| All 11 methods now | Match integration plan. Methods map 1:1 to DataStore accessors. | ✓ |
| Simpler generic interface | Generic get_data(category). Loses type safety. | |

**User's choice:** All 11 methods now

---

## Agent DI Fix

| Option | Description | Selected |
|--------|-------------|----------|
| LlmProvider via AgentContext | AgentContext gets llm_provider field. Fallback calls provider.get_llm(fallback_model). | ✓ |
| Use existing llm_factory closure | Doesn't expose model override cleanly. | |

**User's choice:** LlmProvider via AgentContext

---

## CLI Wiring

| Option | Description | Selected |
|--------|-------------|----------|
| Factory function | build_default_services(settings) -> RuntimeServices. | ✓ |
| Inline in cli.py | Simple but verbose. | |

**User's choice:** Factory function

---

## BrightDataClient Protocol

| Option | Description | Selected |
|--------|-------------|----------|
| Keep params — match current API | scrape, scrape_batch, search(query, engine, geo_location), search_batch. Internals stay internal. | ✓ |
| Simplify to integration plan | Drop engine/geo_location. | |

**User's choice:** Keep params

---

## ConfigProvider / PromptProvider Split

| Option | Description | Selected |
|--------|-------------|----------|
| Keep split | Separate Protocols, separate implementations. Different lifecycles. | ✓ |
| Combine into one | Simpler but loses lifecycle separation. | |

**User's choice:** Keep split

---

## Module Cleanup (llm.py, http.py)

| Option | Description | Selected |
|--------|-------------|----------|
| Keep as stripped utilities | Remove singletons, keep factory helpers. Existing test imports keep working. | ✓ |
| Absorb into providers, delete | More churn. | |

**User's choice:** Keep as stripped utilities

---

## HttpClient

| Option | Description | Selected |
|--------|-------------|----------|
| Pass httpx.AsyncClient directly | No Protocol. Already an abstraction. | ✓ |
| Wrap in Protocol | Extra layer, no value. | |

**User's choice:** Pass directly

---

## Provider Factory Design

| Option | Description | Selected |
|--------|-------------|----------|
| RuntimeServices frozen dataclass | build_default_services(settings) -> RuntimeServices. Clean, typed. | ✓ |
| Individual returns | Tuple or dict. Less structured. | |

**User's choice:** RuntimeServices frozen dataclass

---

## Testing

| Option | Description | Selected |
|--------|-------------|----------|
| @runtime_checkable + isinstance | All 7 Protocols get @runtime_checkable. isinstance checks + unit tests. | ✓ |
| Structural typing only | Skip isinstance. | |

**User's choice:** @runtime_checkable + isinstance

---

## Claude's Discretion

- Plan sequencing and task breakdown
- Exact RuntimeServices field names
- cosine_similarity_top_k placement
- Internal caching strategy within providers
- ToolDeps evolution timing

## Deferred Ideas

- Error taxonomy expansion — Phase 14
- RunContext — Phase 12
- Tool migration from DataStore — Phase 13
- Typed events — Phase 15
