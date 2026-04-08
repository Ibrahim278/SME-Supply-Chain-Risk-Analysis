# SRMF — Supplier Risk Management Framework

## What This Is

A platform-integratable Python library for agentic supplier risk scoring. Evaluates suppliers (0-100) across 7 risk themes using free public data. A multi-agent LangGraph pipeline (pre_compute -> identity -> [adverse_media, disclosure] -> scoring -> gap_filler/narrative, with a short-circuit path for exact sanctions matches) orchestrates data gathering from GLEIF, Yente/OpenSanctions, World Bank, CPI, DOL ILAB, and BrightData web enrichment, then applies config-driven scoring rules and generates human-readable risk reports with confidence grades and red-flag alerts. Exposes `SrmfService.run_assessment()` as a single public entry point with injectable providers for config, storage, LLM, and event streaming.

## Core Value

Given a supplier name, country, and sector, produce an accurate, transparent, and actionable risk score backed by traceable findings from authoritative public sources — every point added or subtracted is explainable.

## Requirements

### Validated

<!-- Shipped and confirmed valuable. -->

- ✓ Tool system foundation (ToolBase ABC, ToolResult generic envelope, make_tool factory, ToolDeps DI) — existing
- ✓ 24 tool stubs across 13 module files with input/output Pydantic models — existing
- ✓ DataStore ABC + FileDataStore implementation with lazy-loading accessor pattern — existing
- ✓ Risk framework config (risk_framework.json v1.0.0: 7 themes, 30+ indicators, scoring rules, red flags, confidence grades) — existing
- ✓ Source catalog config (source_catalog.json v2.0.0: trust tiers, 25 sources, domain-to-tier mapping, country playbooks) — existing
- ✓ Curated data on disk (CPI, EPI, GSI, ILAB, ITUC, TIP, UFLPA, WB child labor, WGI) — existing
- ✓ srmf/config.py with paths, API URLs, env var loading, httpx defaults — existing
- ✓ EntityProfile model + country/entity resolution helpers (pycountry, ISO codes) — Validated in Phase 1
- ✓ LLM factory helpers (singleton removed in Phase 11, caching moved to DefaultLlmProvider) — Validated in Phase 2, refactored in Phase 11
- ✓ HTTP client factory (singleton removed in Phase 11, now created per-run via create_http_client) — Validated in Phase 2, refactored in Phase 11
- ✓ PipelineState TypedDict for LangGraph parent graph — Validated in Phase 6
- ✓ Agent prompt templates (prompts.json) — Validated in Phase 3
- ✓ 16 Research tools implemented (GLEIF, Yente, OpenCorporates, CPI, country indices, forced labor, modern slavery, sanctions files, BrightData search/scrape, source catalog lookup, findings store) — Validated in Phases 3-4
- ✓ 6 Scoring + Narrative tools implemented (calculate_theme_score, assess_confidence, check_red_flags, save_scoring_outcome, render_report, generate_narrative) — Validated in Phase 5
- ✓ 3 agent wrappers (run_research, run_scoring, run_narrative) using create_react_agent — Validated in Phases 3-5
- ✓ Parent StateGraph with conditional feedback loop (Scoring -> Research if confidence C) — Validated in Phase 6
- ✓ CLI entry point (Click-based: `srmf assess --supplier-name X --country Y --sector Z`) — Validated in Phase 8
- ✓ End-to-end pipeline test — Validated in Phase 8
- ✓ Packaging with pyproject.toml and zero-side-effect imports — v2.0
- ✓ SrmfSettings dataclass replacing all import-time env var reads — v2.0
- ✓ Injectable providers (ConfigProvider, PromptProvider, ReferenceDataProvider, AssessmentStore, LlmProvider, BrightDataClient) — v2.0
- ✓ Tools accept typed deps (config snapshot, assessment store, reference-data provider) instead of DataStore — v2.0
- ✓ srmf/store/ package eliminated; type aliases consolidated in srmf/models.py — v2.0
- ✓ Config/prompt/reference-data snapshots frozen per-run — v2.0
- ✓ Run-scoped persistence keyed by run_id — v2.0
- ✓ Public API: SrmfService.run_assessment(request, event_sink) with typed AssessmentResult and error taxonomy — v2.0
- ✓ Typed event stream (EventSink protocol) for platform SSE bridging — v2.0
- ✓ Explicit error taxonomy (ConfigurationError, ExternalServiceError, AssessmentExecutionError) — v2.0
- ✓ CLI preserved as thin adapter over the service API — v2.0

### Active

<!-- Current scope. Building toward these. -->

(Next milestone will define new requirements.)

### Out of Scope

<!-- Explicit boundaries. Includes reasoning to prevent re-adding. -->

- Platform adapters (PostgresAssessmentStore, PlatformConfigProvider, MountedReferenceDataProvider) — platform-side work
- ARQ task wrapper and job management — platform-side work
- API endpoints (trigger assessment, stream progress, get results) — platform-side work
- DB migrations (assessment_runs, findings, theme_scores, etc.) — platform-side work
- Data refresh automation (ARQ periodic jobs, MinIO sync) — platform-side work
- Docker/deployment configuration — platform-side work
- Real-time monitoring / change detection — future capability
- Sector plugins beyond generic — architecture supports them but implementation deferred
- OAuth / user auth — CLI tool, no multi-user auth needed
- Mobile or web UI — CLI-first

## Current Milestone: Planning

No active milestone. v2.0 Integration Readiness shipped 2026-03-26.

## Context

- **Shipped v2.0 Integration Readiness.** 12,921 LOC Python (srmf/), 21,292 LOC tests. 15 phases, 48 plans, 795 tests passing.
- **Phase 16 complete:** Structure-aware summarize pipeline — HTML-first scrape, section/link parsing, hybrid evidence ranking, typed EvidencePacket output with provenance. 79 new tests.
- **Integration plan:** Detailed architecture in `docs/INTEGRATION_PLAN.md` — protocols, providers, event system, error taxonomy, data architecture, file change inventory
- **Scoring methodology:** Defined in `docs/FRAMEWORK.md` — point-based per theme, weighted rollup, traffic-light bands, confidence grades (A/B/C), 11 red-flag triggers
- **Data sources:** Documented in `docs/DATA_REFERENCE.md` — endpoints, formats, fields, access details
- **Critical invariant:** Zero hardcoded framework logic — all scoring rules, themes, indicators, weights read from config at runtime
- **Platform-ready:** SrmfService.run_assessment() is the single public entry point; 7 Protocol interfaces allow full provider substitution; 11 typed events stream through EventSink

## Constraints

- **Tech stack**: LangGraph 1.0 + LangChain + OpenRouter + httpx + Pydantic 2 + Click — locked per plan
- **Async-first**: All tools and agents are async; no asyncio.run() in library code (CLI only)
- **Per-request state**: Store is per-request via ToolDeps injection, not process-global (except CLI shortcut)
- **Overwrite semantics**: PipelineState uses dict overwrite, NOT operator.add (causes 4x duplication at subgraph boundaries)
- **No runtime downloads**: All curated data pre-loaded from disk; data refresh is a separate command
- **Self-hosted Yente**: OpenSanctions via Yente at http://192.168.144.47:8002

## Key Decisions

<!-- Decisions that constrain future work. Add throughout project lifecycle. -->

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| 3-agent ReAct over single monolithic agent | Separation of concerns; each agent has focused tools and prompts | ✓ Good |
| Config-driven scoring (no hardcoded logic) | Framework must handle arbitrary themes/indicators without code changes | ✓ Good |
| ToolBase ABC + make_tool factory pattern | Clean DI, testable tools, LangGraph compatibility via wrapper | ✓ Good |
| FileDataStore with lazy accessor caching | Simple, sufficient for CLI; upgradeable to DB for FastAPI | Superseded by providers (v2.0) |
| Overwrite semantics (not operator.add) | operator.add causes 4x state duplication at subgraph boundaries | ✓ Good |
| BrightData MCP for web enrichment | Avoids building scraping infra; domain-based trust tiering preserves source quality | ✓ Good |
| Yente for sanctions/PEP screening | Self-hosted OpenSanctions with fuzzy matching; no API key needed | ✓ Good |
| 7 Protocol interfaces in single interfaces.py | Avoids scattered protocol files; all extension points discoverable in one place | ✓ Good |
| Frozen snapshots with SHA-256 identity | Config immutability per-run; deterministic audit trail for AssessmentResult | ✓ Good |
| SrmfService as single public entry point | Encapsulates all orchestration; CLI and platform are both thin adapters | ✓ Good |
| Typed event dataclasses over ad-hoc dicts | Self-documenting event stream; platform callers get a clear contract | ✓ Good |
| Library extraction, not rewrite | Tool business logic unchanged; only data access paths change | ✓ Good |
| stdlib-only v2.0 additions | typing.Protocol, dataclasses, importlib.resources — no new dependencies | ✓ Good |

## Evolution

This document evolves at phase transitions and milestone boundaries.

**After each phase transition** (via `/gsd:transition`):
1. Requirements invalidated? → Move to Out of Scope with reason
2. Requirements validated? → Move to Validated with phase reference
3. New requirements emerged? → Add to Active
4. Decisions to log? → Add to Key Decisions
5. "What This Is" still accurate? → Update if drifted

**After each milestone** (via `/gsd:complete-milestone`):
1. Full review of all sections
2. Core Value check — still the right priority?
3. Audit Out of Scope — reasons still valid?
4. Update Context with current state

---
*Last updated: 2026-03-26 after Phase 16 structure-aware summarize pipeline complete*
