# Phase 17: Integrate DeepEval Evaluation Framework - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-03-26
**Phase:** 17-integrate-deepeval-evaluation-framework
**Areas discussed:** Evaluation scope, Integration mode, Metrics selection, Golden datasets, Test organization, Trajectory capture, Threshold & gating, DeepEval configuration, Dependency management, Test case structure, Capture tooling, Module placement, Live mode mechanics, Eval report content, Synthetic fixture design, Eval configuration, Async compatibility, Historical report storage, DeepEval version strategy, Metric-to-stage mapping, EventSink composition, Optional import guarding

---

## Evaluation Scope

| Option | Description | Selected |
|--------|-------------|----------|
| Summarize extraction | Structured input/output, evidence provenance makes it the cleanest eval target | ✓ |
| Narrative generation | Final report text. Evaluate faithfulness to findings/scores, completeness | ✓ |
| Scoring rationale | LLM-generated explanations for scores. Partially deterministic | ✓ |
| Agent tool-calling | How agents decide which tools to call. Hardest to evaluate | ✓ |

**User's choice:** All four pipeline stages
**Notes:** Comprehensive evaluation coverage desired

### Agent Eval Depth

| Option | Description | Selected |
|--------|-------------|----------|
| Tool selection only | Evaluate whether the agent called the right tools for the scenario | |
| Full trajectory analysis | Evaluate entire reasoning chain — tool selection, argument quality, result interpretation | ✓ |
| You decide | Claude picks appropriate depth | |

**User's choice:** Full trajectory analysis
**Notes:** Later downscoped to research-gated — implement full trajectory if DeepEval supports dynamic multi-agent routing well, otherwise fall back to tool-selection-only

---

## Integration Mode

| Option | Description | Selected |
|--------|-------------|----------|
| Pytest test suite | DeepEval native pytest integration. Run with `pytest tests/eval/` | ✓ |
| Standalone CLI command | New `srmf eval` CLI command | |
| Both pytest + CLI | Pytest for CI/regression, CLI for ad-hoc | |

**User's choice:** Pytest test suite

### Data Source

| Option | Description | Selected |
|--------|-------------|----------|
| Saved outputs | Evaluate pre-captured assessment outputs (JSON fixtures) | |
| Live LLM calls | Run actual assessments during eval | |
| Both modes | Default to saved outputs, optional --live flag | ✓ |

**User's choice:** Both modes

### Reporting Platform

| Option | Description | Selected |
|--------|-------------|----------|
| Local only | Results in pytest output + local reports | ✓ |
| Confident AI dashboard | Push to DeepEval's cloud platform | |

**User's choice:** Local only

---

## Metrics Selection

| Option | Description | Selected |
|--------|-------------|----------|
| Start with DeepEval builtins | Faithfulness, Answer Relevancy, Hallucination, Contextual Recall, Tool Correctness | ✓ |
| Custom metrics from day one | Domain-specific metrics alongside builtins | |
| Builtins + one custom metric | Builtins plus one custom risk-domain metric | |

**User's choice:** Start with DeepEval builtins

### Judge Approach

| Option | Description | Selected |
|--------|-------------|----------|
| LLM-as-judge via OpenRouter | Route through existing OpenRouter setup | ✓ |
| Prefer non-LLM metrics | Embedding-based or heuristic where possible | |

**User's choice:** LLM-as-judge via OpenRouter

---

## Golden Datasets

### Creation Method

| Option | Description | Selected |
|--------|-------------|----------|
| Capture from real runs | Run assessments on known suppliers, curate | |
| Synthetic fixtures | Craft synthetic scenarios with known-correct outputs | |
| Hybrid approach | 2-3 real captures + 5-7 synthetic for edge cases | ✓ |

**User's choice:** Hybrid approach

### Storage Location

| Option | Description | Selected |
|--------|-------------|----------|
| tests/eval/fixtures/ | JSON files in test tree, version-controlled | ✓ |
| Separate data directory | Top-level eval_data/ or data/eval/ | |

**User's choice:** tests/eval/fixtures/

### Scale

| Option | Description | Selected |
|--------|-------------|----------|
| 10-15 cases | 2-3 real + 8-12 synthetic | ✓ |
| 5-8 cases | Minimal viable set | |
| 20+ cases | Comprehensive from start | |

**User's choice:** 10-15 cases

---

## Test Organization

### File Layout

| Option | Description | Selected |
|--------|-------------|----------|
| tests/eval/ subdirectory | Separate directory, isolates eval from unit tests | ✓ |
| Flat in tests/ | Alongside existing test files | |

**User's choice:** tests/eval/ subdirectory

### Default Exclusion

| Option | Description | Selected |
|--------|-------------|----------|
| Excluded by default | Add to pytest exclusions, run with `pytest tests/eval/` | ✓ |
| Included with marker skip | @pytest.mark.eval marker, --run-eval flag | |
| Always included | Run with every `pytest tests/` | |

**User's choice:** Excluded by default

---

## Trajectory Capture

### Capture Mechanism

| Option | Description | Selected |
|--------|-------------|----------|
| EventSink tap | Evaluation-aware EventSink collects events into trajectory object | ✓ |
| LangChain callback wrapper | Separate callback handler for raw execution trace | |
| Serialized agent state | Full LangGraph state snapshots at each node | |

**User's choice:** EventSink tap

### Persistence Format

| Option | Description | Selected |
|--------|-------------|----------|
| JSON files per assessment | One JSON file per run, in tests/eval/fixtures/ | ✓ |
| JSONL append log | All traces in single .jsonl file | |

**User's choice:** JSON files per assessment

---

## Threshold & Gating

### Failure Behavior

| Option | Description | Selected |
|--------|-------------|----------|
| Informational only | Report scores, don't fail test suite | ✓ |
| Hard fail on thresholds | Tests fail if metrics drop below configured thresholds | |
| Configurable per-metric | Some hard-fail, others warn-only | |

**User's choice:** Informational only

### Report Output

| Option | Description | Selected |
|--------|-------------|----------|
| Markdown report | eval_report.md with scores, status, trends | ✓ |
| JSON report only | Machine-readable output | |
| Both markdown + JSON | Human and machine readable | |

**User's choice:** Markdown report

---

## DeepEval Configuration

### OpenRouter Connection

| Option | Description | Selected |
|--------|-------------|----------|
| Custom model wrapper | Wrap existing srmf/llm.py OpenRouter setup | ✓ |
| DeepEval native OpenAI-compatible | Point at OpenRouter's OpenAI-compatible URL directly | |

**User's choice:** Custom model wrapper

### Judge Model

| Option | Description | Selected |
|--------|-------------|----------|
| Same as pipeline default | Use OPENROUTER_MODEL | |
| Dedicated judge model | Specific model for judging via EVAL_JUDGE_MODEL env var | ✓ |

**User's choice:** Dedicated judge model — baselines stay stable when pipeline models change

---

## Dependency Management

| Option | Description | Selected |
|--------|-------------|----------|
| Optional extra [eval] | `pip install srmf[eval]` | ✓ |
| Dev dependency only | In dev/test requirements only | |
| Required dependency | Core dependency | |

**User's choice:** Optional extra [eval]

---

## Test Case Structure

| Option | Description | Selected |
|--------|-------------|----------|
| One fixture, multiple test cases | Each JSON = one assessment, test cases extracted per stage | ✓ |
| One test case per fixture | Each fixture = one end-to-end test case | |
| One fixture per stage | Separate files for each stage's outputs | |

**User's choice:** One fixture, multiple test cases

---

## Capture Tooling

| Option | Description | Selected |
|--------|-------------|----------|
| CLI flag --capture-eval | Add flag to `srmf assess` | ✓ |
| Separate capture script | Standalone scripts/capture_eval_data.py | |
| EventSink-based auto-capture | SRMF_EVAL_CAPTURE=1 env var | |

**User's choice:** CLI flag --capture-eval

---

## Module Placement

| Option | Description | Selected |
|--------|-------------|----------|
| srmf/eval/ subpackage | Eval utilities importable from package | ✓ |
| All in tests/eval/ | Everything in test tree | |

**User's choice:** srmf/eval/ subpackage

---

## Live Mode Mechanics

### Cost Guardrails

| Option | Description | Selected |
|--------|-------------|----------|
| Run all golden cases live | Every golden fixture gets fresh assessment | ✓ |

**User's choice:** Run all cases, with --max-cases N flag added for optional cap

### Evaluation Approach

| Option | Description | Selected |
|--------|-------------|----------|
| Independent evaluation | Run metrics on fresh output alone, no golden comparison | ✓ |
| Compare against golden | Diff fresh vs expected | |
| Both | Independent metrics + similarity to golden | |

**User's choice:** Independent evaluation

---

## Eval Report Content

| Option | Description | Selected |
|--------|-------------|----------|
| Per-case metric scores | Table with scores per metric per case | ✓ |
| Aggregate summary | Averages, min/max/stddev per metric | ✓ |
| Failure details | Input/output + judge reasoning for low scores | ✓ |
| Historical comparison | Deltas vs previous run | ✓ |

**User's choice:** All four

---

## Synthetic Fixture Design

### Scenarios

| Option | Description | Selected |
|--------|-------------|----------|
| Happy path | Full data availability, no sanctions | ✓ |
| Sanctions short-circuit | Exact match triggers abbreviated pipeline | ✓ |
| Data-sparse | Minimal public data, gap_filler loop | ✓ |
| High-risk country | Poor CPI/WGI/ITUC scores | ✓ |

**User's choice:** All four scenario types

### Creation Method

**User's choice:** Claude hand-crafts fixtures, working forward through the pipeline with internal consistency checks. Research into DeepEval's fixture format required first.

---

## Eval Configuration

| Option | Description | Selected |
|--------|-------------|----------|
| Config file in tests/eval/ | eval_config.json loaded by conftest.py | ✓ |
| Extend SrmfSettings | EVAL_ prefixed env vars | |
| Hardcoded with env overrides | Defaults in srmf/eval/config.py | |

**User's choice:** Config file in tests/eval/

---

## Async Compatibility

| Option | Description | Selected |
|--------|-------------|----------|
| Sync eval tests | Saved outputs sync, live mode uses asyncio.run() | ✓ |
| Async eval wrapper | Async-compatible wrappers around assert_test | |

**User's choice:** Sync eval tests

---

## Historical Report Storage

| Option | Description | Selected |
|--------|-------------|----------|
| Gitignored output dir | tests/eval/reports/, current + prev for diffing | ✓ |
| Git-tracked reports | Commit reports to git | |
| Timestamped reports | New file per run | |

**User's choice:** Gitignored output dir

---

## DeepEval Version Strategy

| Option | Description | Selected |
|--------|-------------|----------|
| Pin minor range | deepeval>=X.Y,<X+1.0 | ✓ |
| Pin exact version | deepeval==X.Y.Z | |

**User's choice:** Pin minor range

---

## Metric-to-Stage Mapping (Gap Closure)

| Option | Description | Selected |
|--------|-------------|----------|
| Base mapping (no Contextual Precision) | Summarize: F+AR+CR, Narrative: F+H, Scoring: F, Agents: TC | ✓ |
| Add Contextual Precision to summarize | Additional metric for ranking quality | |

**User's choice:** Base mapping without Contextual Precision

---

## EventSink Composition (Gap Closure)

| Option | Description | Selected |
|--------|-------------|----------|
| CompositeEventSink | Wraps multiple sinks, fans out events to all | ✓ |
| Tee at service level | Service forwards events to both sinks | |

**User's choice:** CompositeEventSink

---

## Optional Import Guarding (Gap Closure)

| Option | Description | Selected |
|--------|-------------|----------|
| Split capture vs evaluation | capture.py + models.py: zero deepeval imports. metrics.py + judge.py: import deepeval normally | ✓ |
| Lazy import everywhere | try/except in every module | |

**User's choice:** Split capture vs evaluation
**Notes:** Claude recommended this approach — capture code is plain Python, only evaluation runner needs deepeval

---

## Concern Resolutions

### Agent Trajectory Risk
- Research-gated: implement if DeepEval supports dynamic routing well, fall back to tool-selection-only otherwise

### Scope Size
- Full scope retained, planner authorized for 6-10 plans

### Live Mode Cost
- --max-cases N flag added for optional cap, no default limit

### Config Split
- srmf/eval/ uses env vars for capture, tests/eval/ owns eval_config.json for evaluation

---

## Claude's Discretion

- DeepEval version selection
- eval_config.json schema and defaults
- CompositeEventSink error handling
- Fixture JSON schema structure
- Test parametrization approach
- Report formatting
- Live mode handling of unavailable external services

## Deferred Ideas

- Custom domain-specific evaluation metrics
- Confident AI cloud dashboard
- Contextual Precision metric for summarize
- CI gating with hard thresholds
- Eval result trending/dashboards
