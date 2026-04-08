# Milestones

## v2.0 Integration Readiness (Shipped: 2026-03-26)

**Phases completed:** 15 phases, 48 plans, 97 tasks

**Key accomplishments:**

- BrightdataSearchTool with domain trust tier tagging, SourceCatalogTool with fuzzy category discovery/lookup, embeddings factory, and extended models for Phase 5 web intelligence
- SummarizeTool with hybrid short/long content pipeline, LLM structured JSON extraction, PDF fallback via pypdf, page cache, and full Phase 5 registry wiring
- Config-driven scoring engine with 4 scoring types (fixed/ordinal/range/continuous), mitigating cap, clear indicator gating, tier 4 multiplier, two-pass judgemental flow, and findings CRUD -- 61 tests passing
- Confidence grading with floor-override policy, hybrid red flag evaluation with two-pass pattern, and composite score computation with config-driven weights -- 26 tests passing
- Deterministic markdown+JSON report tool following FRAMEWORK.md section 10 template with source citations, EDD checklist, requires verification section, and research gap annotations -- 33 tests passing
- LangGraph create_agent API verified via spike, per-model LLM factory with dict cache, async DataStore methods, resolve_entity() slimmed to GLEIF+Yente only
- Three agent wrappers (research, scoring, narrative) bridging ReAct agents to PipelineState via DataStore reads with Mode A/B pre-resolution, crash-safe pre-persistence, and safe defaults
- build_graph() wires research/scoring/narrative into a StateGraph with conditional feedback loop on confidence C, verified by 10 graph+E2E tests (463 total passing)
- Click CLI with Rich progress panel, astream dual-mode consumption, collision-safe report output, pycountry validation, and 11 unit tests
- E2E integration test validating full pipeline through CLI with CliRunner, Foxconn test supplier, and human-verified real execution
- Config-driven FrameworkIndicators loader with fail-fast validation, eliminating all 6 hardcoded indicator coupling points from screening.py
- AgentRunner DRYs ~120 lines of duplicated retry/fallback code across 3 agent wrappers; pre-compute node runs entity resolution and country lookups concurrently before any LLM agent with short-circuit on exact sanctions match
- 4 focused sub-agents (identity, adverse_media, disclosure, gap_filler) with parallel fan-out/fan-in graph wiring and conditional gap-filler routing
- Per-agent prompt templates with pre-compute awareness/scope/stop constraints in prompts.json; sanctions alert report for short-circuit path with entity match details, OpenSanctions link, country snapshot, and EDD recommendation
- Updated CLI progress display, ExternalCallBudget system, batch scoring tools, and negative-status scoring fix — pipeline now produces complete reports E2E
- pyproject.toml pip-installable packaging with frozen SrmfSettings dataclass tree, error hierarchy, and zero import side effects
- Gutted config.py to 5 static constants with backward-compat shims, rewired cli.py/llm.py/http.py/store to receive SrmfSettings via parameters
- Migrated all 9 tool modules from config.py env-derived imports to SrmfSettings via ToolDeps, configure(), and constructor params
- Migrated all 11 agent files to receive config from SrmfSettings instead of importing from config.py -- zero env-derived imports remain in srmf/agents/
- Migrated all test files from config.py to SrmfSettings, added PKG acceptance tests, removed requirements.txt, 614 tests green
- 7 @runtime_checkable Protocol interfaces and NullEventSink default in srmf/interfaces.py with 12 contract tests
- 4 file-based providers (config, prompts, reference data, assessment store) satisfying Protocol contracts with async caching and 18 behavioral tests
- DefaultLlmProvider with config-keyed caching, DefaultBrightDataClient with instance-scoped state, NullBrightDataClient null object, RuntimeServices frozen dataclass, and build_default_services factory
- Eliminated all module-level singletons from llm.py, http.py, brightdata_mcp.py and wired 7 agents + CLI to use RuntimeServices provider pattern
- Frozen snapshot dataclasses with deterministic SHA-256 identity, RunContext for per-run immutability, and Protocol evolution with snapshot creation methods
- Frozen snapshot creation on all file providers with deterministic SHA-256 IDs, symlink-safe reference data resolution, and per-run_id directory isolation on FileAssessmentStore
- Evolved ToolDeps to carry RunContext + AssessmentStore, migrated 4 tool files (14 classes) from async DataStore config reads to sync AssessmentConfigSnapshot
- Migrated 6 reference data tool classes (CPI, country indices, WorldBank ESG, forced labor, UFLPA, modern slavery) and ScreenEntityTool UFLPA fallback from DataStore to ReferenceDataProvider
- All 6 agent wrappers, pre_compute, prompts, summarize, and report tools migrated from DataStore to AssessmentStore with PromptSnapshot support
- Graph/CLI/registry rewired for AssessmentStore, all 113 test failures fixed, 717 tests passing
- Deleted srmf/store/ package (4 files, 962 lines), consolidated 14 type/accessor classes in models.py, verified SC2/SC3/SC4 with 717 tests green
- Error taxonomy with ExternalServiceError/AssessmentExecutionError plus 4 frozen API dataclasses (AssessmentRequest, AssessmentResult, AssessmentOptions, RunMetadata) forming the SrmfService contract
- SrmfService.run_assessment() as single public entry point orchestrating snapshots, RunContext, ToolDeps, graph streaming, and error boundary wrapping into frozen AssessmentResult
- CLI rewritten as thin adapter delegating to SrmfService.run_assessment(), AgentRunner exception catches classified with ExternalServiceError taxonomy for structured observability
- 11 typed event dataclasses with AssessmentEvent base, evolved EventSink Protocol, and AgentCallback rewritten to emit ToolCalled/ToolCompleted/ToolFailed/LlmCompleted via EventSink
- Complete event pipeline wiring: 8 agent wrappers migrated from create_emit to event_sink, service emits lifecycle events (AssessmentStarted/NodeCompleted/RunCompleted/RunFailed/RunCancelled), CancelledError produces RunCancelled, on_stream_chunk removed
- CliEventSink replaces _handle_stream_chunk with isinstance dispatch on 11 typed events; 3 test files prove platform integration (QUAL-01), scoring parity (QUAL-02), and wheel packaging (SC5)

---
