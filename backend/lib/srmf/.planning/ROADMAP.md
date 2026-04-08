# Roadmap: SRMF

## Milestones

- **v1.0 MVP** -- Phases 1-8 (shipped 2026-03-19)
- **v1.1 Pipeline Refinement** -- Phase 9 (shipped 2026-03-24)
- **v2.0 Integration Readiness** -- Phases 10-15 (shipped 2026-03-26)

## Phases

<details>
<summary>v1.0 MVP (Phases 1-8) -- SHIPPED 2026-03-19</summary>

- [x] **Phase 1: Foundation** - PipelineState, HTTP client, LLM factory, EntityProfile, prompts, config validation, test infra
- [x] **Phase 2: Entity Resolution** - GLEIF, Yente, OpenCorporates lookups and composite resolution chain
- [x] **Phase 3: Sanctions & Compliance** - Sanctions screening across OFAC, UN, EU, UK lists and PEP datasets
- [x] **Phase 4: Country Risk & Human Rights** - Country indices (CPI, WGI, EPI, ITUC, GSI, TIP, child labor) and human rights checks (UFLPA, ILAB, modern slavery, beneficial ownership)
- [x] **Phase 5: Web Intelligence** - BrightData search/scrape, page summarization, source catalog routing, domain trust tiering
- [x] **Phase 6: Scoring & Narrative** - Config-driven scoring engine (4 types), confidence grading, red flags, report generation
- [x] **Phase 7: Agent Pipeline** - LangGraph spike, 3 ReAct agent wrappers, parent StateGraph with feedback loop
- [x] **Phase 8: CLI & Integration** - Click entry point, Rich progress output, end-to-end smoke test

</details>

<details>
<summary>v1.1 Pipeline Refinement (Phase 9) -- SHIPPED 2026-03-24</summary>

- [x] **Phase 9: Pipeline Refinement** - Pre-compute node, agent split (identity/adverse_media/disclosure/gap_filler), AgentRunner DRY, config-driven indicators, sanctions alert report, observability

</details>

<details>
<summary>v2.0 Integration Readiness (Phases 10-15) -- SHIPPED 2026-03-26</summary>

- [x] **Phase 10: Packaging & Settings** - pyproject.toml, zero side-effect imports, SrmfSettings dataclass (completed 2026-03-24)
- [x] **Phase 11: Protocols & Providers** - 7 Protocol interfaces, 6 default implementations, global singleton elimination (completed 2026-03-25)
- [x] **Phase 12: Snapshots & Data Architecture** - Config/prompt/reference-data snapshots, RunContext, LegacyDataStoreAdapter shim, AssessmentStore (completed 2026-03-25)
- [x] **Phase 13: Tool & Agent Migration** - 13 tool files and 7 agent files migrated to providers via ToolDeps; legacy DataStore removed (completed 2026-03-25)
- [x] **Phase 14: Service API & Error Taxonomy** - SrmfService.run_assessment(), typed request/response, error hierarchy, CLI as thin adapter (completed 2026-03-25)
- [x] **Phase 15: Events, Quality & Verification** - Typed EventSink, 11 event dataclasses, integration test, CLI parity test, package install verification (completed 2026-03-25)

</details>

## Progress

| Phase | Milestone | Plans Complete | Status | Completed |
|-------|-----------|----------------|--------|-----------|
| 1. Foundation | v1.0 | 2/2 | Complete | 2026-03-14 |
| 2. Entity Resolution | v1.0 | 3/3 | Complete | 2026-03-15 |
| 3. Sanctions & Compliance | v1.0 | 2/2 | Complete | 2026-03-16 |
| 4. Country Risk & Human Rights | v1.0 | 3/3 | Complete | 2026-03-16 |
| 5. Web Intelligence | v1.0 | 2/2 | Complete | 2026-03-17 |
| 6. Scoring & Narrative | v1.0 | 3/3 | Complete | 2026-03-17 |
| 7. Agent Pipeline | v1.0 | 3/3 | Complete | 2026-03-18 |
| 8. CLI & Integration | v1.0 | 2/2 | Complete | 2026-03-19 |
| 9. Pipeline Refinement | v1.1 | 5/5 | Complete | 2026-03-24 |
| 10. Packaging & Settings | v2.0 | 5/5 | Complete | 2026-03-24 |
| 11. Protocols & Providers | v2.0 | 4/4 | Complete | 2026-03-25 |
| 12. Snapshots & Data Architecture | v2.0 | 2/2 | Complete | 2026-03-25 |
| 13. Tool & Agent Migration | v2.0 | 5/5 | Complete | 2026-03-25 |
| 14. Service API & Error Taxonomy | v2.0 | 3/3 | Complete | 2026-03-25 |
| 15. Events, Quality & Verification | v2.0 | 3/3 | Complete | 2026-03-25 |

### Phase 16: Structure-aware summarize pipeline

**Goal:** Replace the naive long-page RAG path (paragraph_pack -> embed -> cosine top-k) with a structure-aware evidence extraction pipeline: HTML-first scraping, DOM-based section/link parsing via BeautifulSoup4, hybrid scoring (embedding + lexical + heading + entity), structured LLM extraction with evidence provenance, and enriched output with confidence scoring.
**Requirements**: D-01 through D-38 (from 16-CONTEXT.md)
**Depends on:** Phase 15
**Plans:** 5/5 plans complete

Plans:
- [x] 16-01-PLAN.md -- Foundation: data models, settings, BrightData HTML scrape layer
- [ ] 16-02-PLAN.md -- Page parser module (HTML + markdown) with tests
- [x] 16-03-PLAN.md -- Evidence ranker module (hybrid scoring) with tests
- [ ] 16-04-PLAN.md -- SummarizeTool orchestrator rewrite + batch tool update
- [ ] 16-05-PLAN.md -- Test updates + agent prompt updates for new output format

### Phase 17: Integrate DeepEval evaluation framework

**Goal:** Add systematic LLM output evaluation to the SRMF pipeline using DeepEval. Covers all four pipeline stages (summarize extraction, narrative generation, scoring rationale, agent trajectory), a pytest-based eval test suite with golden fixtures, capture tooling via --capture-eval CLI flag, and local markdown reporting with historical comparison.
**Requirements**: D-01 through D-33 (from 17-CONTEXT.md)
**Depends on:** Phase 16
**Plans:** 8/8 plans complete

Plans:
- [x] 17-01-PLAN.md -- Foundation: package structure, data models, event capture, eval infrastructure
- [x] 17-02-PLAN.md -- Judge model: OpenRouterJudge wrapping srmf/llm.py for DeepEval
- [ ] 17-03-PLAN.md -- Metric factory: stage-to-metric mapping and LLMTestCase builders
- [ ] 17-04-PLAN.md -- CLI capture: --capture-eval flag for golden fixture generation
- [ ] 17-05-PLAN.md -- Golden fixtures: 8 synthetic scenarios with fictional suppliers
- [ ] 17-06-PLAN.md -- Eval tests: summarize, narrative, and scoring eval test modules
- [ ] 17-07-PLAN.md -- Eval tests: agent trajectory with ToolCorrectnessMetric
- [ ] 17-08-PLAN.md -- Report generator: markdown eval reports with historical comparison
