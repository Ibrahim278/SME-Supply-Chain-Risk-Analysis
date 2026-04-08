# Phase 17: Integrate DeepEval Evaluation Framework - Context

**Gathered:** 2026-03-26
**Status:** Ready for planning

<domain>
## Phase Boundary

Add systematic LLM output evaluation to the SRMF pipeline using the DeepEval framework. Covers all four pipeline stages (summarize extraction, narrative generation, scoring rationale, agent trajectory), a pytest-based eval test suite, golden dataset creation (hybrid real + synthetic), capture tooling via CLI flag, and local markdown reporting with historical comparison.

Planner is authorized for 6-10 plans given the scope breadth.

</domain>

<decisions>
## Implementation Decisions

### Evaluation Scope
- **D-01:** Evaluate all four LLM-powered pipeline stages: summarize extraction, narrative generation, scoring rationale, and agent tool-calling trajectory.
- **D-02:** Agent trajectory evaluation is research-gated. Research DeepEval's `ToolCorrectnessMetric` support for dynamic multi-agent routing. If it handles variable tool sequences well — implement full trajectory analysis. If not — fall back to tool-selection-only (correct set of tools, ignoring order) or defer to a future phase.

### Metric-to-Stage Mapping
- **D-03:** Summarize extraction: Faithfulness + Answer Relevancy + Contextual Recall + SummarizationMetric (alignment + coverage) + JsonCorrectnessMetric (schema validation, zero LLM cost).
- **D-04:** Narrative generation: Faithfulness + Hallucination + BiasMetric (critical for a tool that discusses countries, regions, and labor practices — reports must be factual, not prejudiced).
- **D-05:** Scoring rationale: Faithfulness + JsonCorrectnessMetric (schema validation, zero LLM cost).
- **D-06:** Agent trajectory: ToolCorrectness (research-gated per D-02).
- **D-07:** Start with DeepEval built-in metrics. GEval available as a framework for defining custom criteria in natural language if domain-specific evaluation needs arise (e.g., risk-theme coverage, finding traceability) without building custom metric classes.

### Integration Mode
- **D-08:** Pytest-based test suite using DeepEval's native `assert_test` integration. Eval cases are test functions in `tests/eval/`.
- **D-09:** Two run modes — saved outputs (default, deterministic, no API cost for assessment) and live mode (`--live` flag, runs real assessments then evaluates fresh output).
- **D-10:** Live mode evaluates fresh outputs independently (absolute quality metrics). No comparison against golden expected values.
- **D-11:** Live mode runs all golden cases. Optional `--max-cases N` flag to cap the number of cases per run.
- **D-12:** Local reporting only. No Confident AI cloud dashboard integration.

### Judge Model
- **D-13:** All DeepEval metrics use LLM-as-judge via OpenRouter.
- **D-14:** Custom DeepEval model class wrapping the existing `srmf/llm.py` OpenRouter setup. Reuses `OPENROUTER_API_KEY`.
- **D-15:** Dedicated judge model, separate from the pipeline default. Configured via `EVAL_JUDGE_MODEL` env var. Eval baselines stay stable when pipeline models change.

### Golden Datasets
- **D-16:** Hybrid approach: 2-3 real captured assessment runs (manually curated) + 8-12 synthetic scenarios.
- **D-17:** 10-15 total golden cases targeting four scenario types: happy path (full data), sanctions short-circuit, data-sparse (minimal public data), high-risk country (poor governance indices).
- **D-18:** Synthetic fixtures hand-crafted by Claude, working forward through the pipeline (scenario skeleton → inputs → stage outputs) with internal consistency checks. Research into DeepEval's fixture/test-case format required before crafting.
- **D-19:** Golden data stored as JSON files in `tests/eval/fixtures/`, version-controlled. One JSON file per assessment containing all stage outputs + trajectory.
- **D-20:** One fixture file generates multiple DeepEval test cases — one per stage. Parametrize tests by fixture file.

### Capture Tooling
- **D-21:** `--capture-eval` flag on `srmf assess` CLI command. Dumps full assessment output (all stage outputs + agent trajectory) to a JSON fixture file. Run a real assessment → get a golden fixture → curate by hand.
- **D-22:** Agent trajectory captured via EventSink tap. A `CaptureEventSink` implementation collects `ToolCalled`/`ToolCompleted`/`LlmCompleted` events into a structured trajectory object.
- **D-23:** `CompositeEventSink` wraps multiple sinks and fans out events to all of them. When `--capture-eval` is active: `CompositeEventSink([original_sink, capture_sink])`. No changes to existing sink implementations.

### Module Placement & Dependency
- **D-24:** `srmf/eval/` subpackage for evaluation support code. Test files in `tests/eval/`.
- **D-25:** `deepeval` added as optional `[eval]` extra in pyproject.toml. Pin minor range (e.g., `deepeval>=X.Y,<X+1.0`). Exact version determined during research.
- **D-26:** Clean import split — `srmf/eval/capture.py` and `srmf/eval/models.py` have zero deepeval imports (always work, even without `[eval]` extra). `srmf/eval/metrics.py` and `srmf/eval/judge.py` import deepeval normally (require `[eval]` extra installed).

### Test Organization
- **D-27:** `tests/eval/` subdirectory with own conftest.py. Files: `test_eval_summarize.py`, `test_eval_narrative.py`, `test_eval_scoring.py`, `test_eval_agents.py`.
- **D-28:** Eval tests excluded from default `pytest tests/` run (same exclusion pattern as `test_summarize_live.py`). Run explicitly with `pytest tests/eval/`.
- **D-29:** Sync eval tests. Saved-output mode is fully synchronous. Live mode uses `asyncio.run()` for the assessment, then evaluates the sync result.

### Configuration
- **D-30:** Eval-runner config in `tests/eval/eval_config.json` — judge model, attention thresholds for failure details, metric-to-stage mappings. Loaded by `tests/eval/conftest.py`.
- **D-31:** Capture config in `srmf/eval/` reads from env vars and SrmfSettings. No cross-dependency between capture config and eval-runner config.

### Reporting
- **D-32:** Markdown eval report (`eval_report.md`) with: per-case metric scores table, aggregate summary (averages, min/max/stddev per metric), failure details for metrics below attention threshold (includes input/output and judge reasoning), and historical comparison (deltas vs previous run).
- **D-33:** Reports in gitignored `tests/eval/reports/` directory. Current report overwrites `eval_report.md`, previous report kept as `eval_report.prev.md` for diffing.

### Claude's Discretion
- DeepEval version selection (research current stable version)
- Exact eval_config.json schema and default threshold values
- Attention threshold default for failure detail inclusion
- Judge model default (specific model choice)
- CompositeEventSink implementation details (error handling if one sink fails)
- Fixture JSON schema structure (fields, nesting)
- Test parametrization approach (pytest.mark.parametrize vs fixture-based)
- Report markdown formatting and layout
- How live mode handles external service unavailability (Yente, BrightData down)

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### DeepEval Framework
- DeepEval documentation (research required) — API for `assert_test`, `LLMTestCase`, built-in metrics (FaithfulnessMetric, HallucinationMetric, AnswerRelevancyMetric, ContextualRecallMetric, ToolCorrectnessMetric), custom model classes, pytest integration

### Pipeline Architecture (evaluation targets)
- `srmf/agents/state.py` — PipelineState TypedDict, routing logic (route_after_precompute, route_after_scoring). Defines the pipeline stages being evaluated.
- `srmf/tools/summarize.py` — SummarizeTool: the primary evaluation target for extraction quality
- `srmf/agents/narrative_agent.py` — Narrative generation agent: evaluation target for report faithfulness
- `srmf/agents/scoring_agent.py` — Scoring agent: evaluation target for rationale faithfulness
- `srmf/agents/runner.py` — AgentRunner: orchestrates agent execution, wraps retry/fallback logic

### Event System (trajectory capture)
- `srmf/events.py` — 11 typed event dataclasses: ToolCalled, ToolCompleted, ToolFailed, LlmCompleted are the trajectory-relevant events
- `srmf/observability.py` — AgentCallback (AsyncCallbackHandler) that emits events via EventSink
- `srmf/interfaces.py` — EventSink protocol definition. CompositeEventSink must satisfy this.

### Existing Infrastructure
- `srmf/llm.py` — `create_llm()`, OpenRouter integration. Custom judge model class wraps this.
- `srmf/settings.py` — SrmfSettings dataclass. Capture config extends this or reads same env vars.
- `srmf/cli.py` — Click-based CLI. `--capture-eval` flag added here.
- `srmf/service.py` — `SrmfService.run_assessment()`: entry point for live mode assessments.

### Scoring & Framework (golden data correctness)
- `docs/FRAMEWORK.md` — Scoring methodology, point tables, traffic-light bands, confidence grades. Needed for crafting scoring rationale golden data.
- `srmf/conf/risk_framework.json` — 7 risk themes, indicators, scoring rules. Golden scoring outputs must be consistent with this config.

### Prior Phase Context
- `.planning/phases/15-events-quality-verification/15-CONTEXT.md` — Phase 15 decisions on EventSink protocol, typed events. CompositeEventSink builds on this.
- `.planning/phases/16-structure-aware-summarize-pipeline/16-CONTEXT.md` — Phase 16 decisions on SummarizeTool output contract (evidence_used, relevant_links, answers, gaps, extraction_confidence). Summarize evaluation uses this output.

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `srmf/events.py`: 11 typed event dataclasses with full pipeline coverage. CaptureEventSink collects these without modification.
- `srmf/observability.py::AgentCallback`: Already emits ToolCalled/ToolCompleted/LlmCompleted events. No new callbacks needed for trajectory capture.
- `srmf/llm.py::create_llm()`: OpenRouter LLM factory. Custom judge model class wraps this for DeepEval.
- `srmf/interfaces.py::EventSink`: Protocol interface. CompositeEventSink implements this to fan out to multiple sinks.
- `tests/fixtures/`: Existing JSON/XML fixture pattern (gleif_response.json, yente_response.json, etc.). Golden eval fixtures follow the same convention.
- `srmf/service.py::SrmfService.run_assessment()`: Single entry point for live mode — run a full assessment and capture output.

### Established Patterns
- Optional extras in pyproject.toml (pattern exists for dev dependencies)
- Pytest exclusion via pyproject.toml `testpaths` or `--ignore` (test_summarize_live.py already excluded)
- Pydantic v2 models with `ConfigDict(extra="forbid")` for all data models
- Protocol-based DI via `srmf/interfaces.py` — EventSink, AssessmentStore, etc.
- Async-first pipeline with sync test wrappers where needed

### Integration Points
- `srmf/cli.py` — Add `--capture-eval` Click option to `assess` command
- `srmf/service.py` — Live mode calls `run_assessment()` to produce fresh output
- `srmf/interfaces.py` — CompositeEventSink implements EventSink protocol
- `pyproject.toml` — Add `[eval]` optional extra with deepeval dependency
- `pyproject.toml` or `conftest.py` — Exclude `tests/eval/` from default test run

</code_context>

<specifics>
## Specific Ideas

- Agent trajectory evaluation must account for dynamic routing — the identity agent's tool sequence varies by data availability. Research DeepEval's trajectory support before committing to a specific approach.
- The `--capture-eval` flag should work without installing the `[eval]` extra — capture is plain Python, evaluation requires deepeval.
- Synthetic fixtures are crafted by working forward through the pipeline: define scenario → build inputs → write expected stage outputs → verify internal consistency (narrative matches scores, scores match findings, findings match evidence).
- Historical report comparison requires keeping `eval_report.prev.md` — simple file rename before overwriting.
- Live mode cost awareness: 10-15 full assessments = significant OpenRouter spend and 30+ minutes runtime. Document expected cost in eval README.

</specifics>

<deferred>
## Deferred Ideas

- Custom domain-specific evaluation metrics (risk-theme coverage, source authority scoring, finding traceability) — add if builtins prove insufficient
- Confident AI cloud dashboard integration — revisit if team collaboration needed
- Contextual Precision metric for summarize extraction — measures ranking quality, adds judge cost
- Eval result trending/dashboards — local reports sufficient for now
- CI integration for eval suite — establish baselines first, gate later
- Hard pass/fail thresholds — informational only initially, enforce after baselines established

</deferred>

---

*Phase: 17-integrate-deepeval-evaluation-framework*
*Context gathered: 2026-03-26*
