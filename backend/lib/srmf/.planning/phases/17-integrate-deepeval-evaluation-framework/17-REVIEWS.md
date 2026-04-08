---
phase: 17
reviewers: [codex]
reviewed_at: 2026-03-26T08:26:00Z
plans_reviewed: [17-01-PLAN.md, 17-02-PLAN.md, 17-03-PLAN.md, 17-04-PLAN.md, 17-05-PLAN.md, 17-06-PLAN.md, 17-07-PLAN.md, 17-08-PLAN.md]
---

# Cross-AI Plan Review — Phase 17

## Codex Review

**Cross-Plan View**

The plan set is directionally sound, but there are three structural blockers that raise risk across the phase. First, `pytest` exclusion via `--ignore=tests/eval` in pyproject.toml likely suppresses explicit eval runs too, so the eval suite may become un-runnable. Second, the live-mode design in later plans does not match the real service API in srmf/service.py. Third, the phase goal says hybrid captured + synthetic goldens, but the plans only concretely define synthetic fixtures and a weak capture path.

### 17-01
**Summary**
Good foundation split and sensible dependency boundary, but it bakes in two repo-level problems early: test exclusion is too blunt, and the report directory strategy conflicts with git tracking.

**Strengths**
- Clean separation of `capture/models` from `deepeval` meets the optional-dependency goal.
- `CompositeEventSink` and `CaptureEventSink` are a reasonable extension point over srmf/interfaces.py.

**Concerns**
- `HIGH`: `--ignore=tests/eval` in `addopts` likely prevents `pytest tests/eval/...` from running at all, not just default collection.
- `HIGH`: `tests/eval/reports/.gitkeep` will not be tracked if `tests/eval/reports/` is fully gitignored.
- `MEDIUM`: tool completion pairing by only `tool_name` can mis-attach results when the same tool is called multiple times in one run or node.
- `LOW`: plan 01's `tests/eval/conftest.py` references `srmf.eval.judge` before plan 02 exists.

**Suggestions**
- Replace global `--ignore=tests/eval` with a marker, custom collection rule, or dedicated invocation path.
- Ignore `tests/eval/reports/*.md` instead of the whole directory, or explicitly unignore `.gitkeep`.
- Pair `ToolCompleted` using `(run_id, node_name, tool_name, sequence)` rather than tool name alone.

**Risk Assessment**
`MEDIUM-HIGH` because the test collection and gitignore choices can break the entire eval workflow before the deeper work starts.

### 17-02
**Summary**
The judge wrapper is necessary, but this plan is too optimistic about the DeepEval API and about how LangChain responses will map to DeepEval's schema-driven calls.

**Strengths**
- Correctly isolates DeepEval-specific logic into one module.
- Explicit spike-first step is the right move for an unstable external API.

**Concerns**
- `HIGH`: the import path for `DeepEvalBaseLLM` looks unstable; current public examples often use `deepeval.models.base_model`, not only `deepeval.models`.
- `HIGH`: `generate()`/`a_generate()` parsing raw JSON from `response.content` is fragile for LangChain `AIMessage` content lists and schema-returning DeepEval metrics.
- `MEDIUM`: ad hoc `pip install deepeval` inside execution is not a clean repo workflow when `[eval]` extras already exist.
- `MEDIUM`: no error strategy for missing `OPENROUTER_API_KEY`, invalid JSON, or models that do not support structured output.

**Suggestions**
- Make the spike authoritative and update the plan to treat import path and method signatures as unknown until verified.
- Add explicit handling for structured output, `AIMessage.content` variants, and missing credentials.
- Test import and behavior with `deepeval` actually installed via project extras, not task-local pip commands.

**Risk Assessment**
`HIGH` because if the custom model adapter is wrong, every LLM-based metric fails downstream.

### 17-03
**Summary**
This is the weakest plan in the set. It maps DeepEval metrics onto the wrong fields for summarize and scoring, so even if it runs, it likely evaluates the wrong thing.

**Strengths**
- It correctly identifies the important DeepEval field distinctions: `context` vs `retrieval_context`, sync mode, tool correctness settings.
- Centralizing metric/test-case builders is a good design.

**Concerns**
- `HIGH`: `SummarizationMetric` expects `actual_output` to be the summary text, but the plan feeds the full serialized `SummarizeData` JSON.
- `HIGH`: `AnswerRelevancyMetric` and `ContextualRecallMetric` are query-oriented; using source-page text as `input` is likely semantically wrong.
- `HIGH`: "scoring rationale" is not actually isolated; the plan evaluates a full `ScoringOutcome` JSON blob, not the rationale text.
- `MEDIUM`: `ToolCorrectnessMetric` is deterministic; passing a judge model into the agent metric factory is unnecessary complexity.

**Suggestions**
- Split summarize into separate eval views: one for the natural-language summary, one for JSON schema correctness.
- Store explicit rationale text in fixtures for scoring-stage eval instead of reusing full score JSON.
- Use stage-specific test cases per metric family instead of forcing all summarize metrics onto one `LLMTestCase`.

**Risk Assessment**
`HIGH` because this plan can produce misleading scores while appearing to work.

### 17-04
**Summary**
The CLI flag is a good idea, but the capture payload is under-specified and does not actually capture enough data to support the later eval suite.

**Strengths**
- Widening srmf/cli.py with a composite sink is low-impact and aligns with the current event model.
- Capture can work without `deepeval` installed, which is the right dependency boundary.

**Concerns**
- `HIGH`: `result.findings` is empty by default unless `AssessmentOptions(include_findings=True)` is set in srmf/service.py.
- `HIGH`: `result.report_json.get("scoring", {})` is an unsupported assumption; the current service only guarantees report JSON, markdown, and `scoring_outcome`.
- `HIGH`: leaving summarize stage empty means the capture path does not satisfy the stated goal of generating usable golden fixtures.
- `MEDIUM`: tests only verify help/wiring, not that a valid fixture file is emitted.

**Suggestions**
- Add `AssessmentOptions(include_findings=True)` for capture mode.
- Capture from store or explicit event payloads, not guessed `report_json` keys.
- Write one integration-style test that verifies emitted fixture structure on a mocked run.

**Risk Assessment**
`HIGH` because later plans depend on captured data that this plan does not really provide.

### 17-05
**Summary**
The fixture coverage is broad, but this plan is large, expensive to maintain, and does not fully satisfy the hybrid real-plus-synthetic requirement.

**Strengths**
- Scenario diversity is good and aligned with the roadmap.
- Internal-consistency checks are the right instinct.

**Concerns**
- `HIGH`: D-16 calls for hybrid captured + synthetic goldens, but this plan only creates synthetic fixtures.
- `HIGH`: validating against `EvalFixture` is weak because `stages` is `dict[str, Any]`; nested stage schemas are not actually enforced.
- `MEDIUM`: real company names with invented sanctions/PEP/labor facts create avoidable reputational risk in repo fixtures.
- `MEDIUM`: eight long hand-authored fixtures is a maintenance burden and likely to drift from actual pipeline outputs.

**Suggestions**
- Use fictional or clearly synthetic supplier identities.
- Add stage-specific validation, not just top-level fixture validation.
- Reduce fixture count initially and add captured real fixtures before expanding synthetic coverage.

**Risk Assessment**
`MEDIUM-HIGH` because the output may look comprehensive while remaining weakly validated and costly to keep accurate.

### 17-06
**Summary**
The test shape is reasonable, but the live-mode implementation does not match the actual service construction and will not run as written.

**Strengths**
- Using `evaluate()` for programmatic result extraction is the right direction.
- Report wiring through a shared helper is clean.

**Concerns**
- `HIGH`: `SrmfService()` cannot be constructed with no arguments; the real constructor in srmf/service.py requires full DI.
- `HIGH`: `AssessmentRequest` requires `run_id` in srmf/service.py; the proposed live helper omits it.
- `HIGH`: `FIXTURES = load_eval_fixtures()` at import time ignores `--max-cases`, so D-11 is not actually implemented.
- `MEDIUM`: `report_generator` is hardcoded to `mode="saved"` even for live runs.
- `MEDIUM`: no guard for missing `deepeval` extra or missing `OPENROUTER_API_KEY`.

**Suggestions**
- Build live mode through the same service/bootstrap path the CLI uses, or via `SrmfService.from_services(...)`.
- Load fixtures through a parametrization hook that reads `request.config`, not module import time.
- Add `pytest.importorskip("deepeval")` and env-based skips for judge-dependent tests.

**Risk Assessment**
`HIGH` because the live path is currently incompatible with the actual codebase API.

### 17-07
**Summary**
The saved-fixture agent test is fine, but the live-mode requirement is explicitly deferred, so the plan does not meet its own must-haves.

**Strengths**
- Correctly uses `ToolCorrectnessMetric` as deterministic unordered-set evaluation.
- Narrowing scope to tool selection rather than full trajectory semantics is pragmatic.

**Concerns**
- `HIGH`: the plan says live mode is required, but the implementation explicitly skips it with a TODO.
- `MEDIUM`: this is not really "trajectory evaluation"; it is tool-name-set evaluation only.
- `MEDIUM`: keeping `judge_model` in the test signature adds unnecessary setup for a non-LLM metric.

**Suggestions**
- Re-scope the requirement text to "tool selection correctness" unless argument/output correctness will be captured too.
- Either implement live capture here or remove the live-mode must-have from this plan.
- Remove judge-model dependency from the agent tests.

**Risk Assessment**
`MEDIUM-HIGH` because the plan is internally inconsistent: the stated requirement is not what the implementation delivers.

### 17-08
**Summary**
The report generator is appropriately modest and local-only, but the persistence format is too markdown-centric and somewhat brittle for historical comparison.

**Strengths**
- Good separation: no `deepeval` dependency in the reporting module.
- The report sections match the roadmap well enough for local use.

**Concerns**
- `MEDIUM`: parsing previous markdown to compute deltas is fragile; small formatting changes can break history.
- `MEDIUM`: the report omits scenario descriptions even though the intended layout includes them.
- `LOW`: no markdown escaping for reasons/previews can damage report formatting.
- `LOW`: pass rate is emitted as a count string, not an actual rate.

**Suggestions**
- Save a JSON sidecar alongside markdown and use that for historical comparison.
- Include scenario description and mode accurately from the test session.
- Escape markdown-sensitive content in previews/reasons.

**Risk Assessment**
`MEDIUM` because it likely works for a first version, but the history mechanism is brittle.

### Overall Risk
`HIGH`. The main issue is not scope creep; it is interface mismatch and metric-shape mismatch. Plans 02, 03, 04, and 06 contain assumptions that do not line up cleanly with the current SRMF codebase or with current DeepEval behavior. If those are corrected first, the phase becomes much more manageable.

---

## Consensus Summary

### Agreed Strengths
- Clean separation of deepeval-dependent vs deepeval-free modules (D-26)
- CompositeEventSink / CaptureEventSink extension pattern
- Spike-first approach for DeepEval API (CLAUDE.md compliance)
- Centralized metric factory design
- evaluate() over deepeval test run CLI

### Agreed Concerns
- **Interface mismatch:** Plans assume SrmfService(), AssessmentRequest, and result attributes that don't match the actual codebase signatures
- **Metric-shape mismatch:** SummarizationMetric and scoring rationale eval feed wrong data shapes to DeepEval metrics
- **Test exclusion too blunt:** `--ignore=tests/eval` in addopts may prevent explicit eval runs too
- **Capture payload incomplete:** --capture-eval doesn't capture summarize stage data or require include_findings=True
- **Fixture validation shallow:** EvalFixture stages field is dict[str, Any], no nested schema enforcement

### Divergent Views
N/A (single reviewer)
