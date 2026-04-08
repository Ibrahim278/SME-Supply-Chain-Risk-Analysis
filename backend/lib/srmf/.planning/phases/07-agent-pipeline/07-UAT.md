---
status: testing
phase: 07-agent-pipeline
source: [07-01-SUMMARY.md, 07-02-SUMMARY.md, 07-03-SUMMARY.md]
started: 2026-03-18T07:41:00Z
updated: 2026-03-18T07:41:00Z
---

## Current Test

number: 1
name: Per-model LLM factory
expected: |
  Run: `.venv/bin/python -c "from srmf.llm import get_llm, _llm_cache, reset_llm; reset_llm(); a = get_llm(); b = get_llm('openai/gpt-4o'); c = get_llm(); print(f'same default: {a is c}'); print(f'different model: {a is not b}'); print(f'cache size: {len(_llm_cache)}'); print(f'models: {list(_llm_cache.keys())}')"`
  Expected: `same default: True`, `different model: True`, `cache size: 2`, and both model keys listed.
awaiting: user response

## Tests

### 1. Per-model LLM factory
expected: Run: `.venv/bin/python -c "from srmf.llm import get_llm, _llm_cache, reset_llm; reset_llm(); a = get_llm(); b = get_llm('openai/gpt-4o'); c = get_llm(); print(f'same default: {a is c}'); print(f'different model: {a is not b}'); print(f'cache size: {len(_llm_cache)}'); print(f'models: {list(_llm_cache.keys())}')"`  Expected: `same default: True`, `different model: True`, `cache size: 2`, and both model keys listed.
result: [pending]

### 2. Per-agent config constants
expected: Run: `.venv/bin/python -c "from srmf.config import RESEARCH_MAX_STEPS, SCORING_MAX_STEPS, NARRATIVE_MAX_STEPS, RESEARCH_LLM_MODEL, SCORING_LLM_MODEL, NARRATIVE_LLM_MODEL; print(f'steps: {RESEARCH_MAX_STEPS}/{SCORING_MAX_STEPS}/{NARRATIVE_MAX_STEPS}'); print(f'models: {RESEARCH_LLM_MODEL}/{SCORING_LLM_MODEL}/{NARRATIVE_LLM_MODEL}')"`  Expected: steps 40/20/15 and all three models print without error.
result: [pending]

### 3. Async DataStore contract
expected: Run: `.venv/bin/python -c "import asyncio; from srmf.store.file_store import FileDataStore; s = FileDataStore(); asyncio.run(s.persist('test', '1', {'a': 1})); print(asyncio.run(s.fetch('test', '1'))); print(asyncio.run(s.all('test')))"`  Expected: `{'a': 1}` then `{'1': {'a': 1}}` — both store methods work as async.
result: [pending]

### 4. Entity resolver GLEIF+Yente only (no OC)
expected: Run: `.venv/bin/python -c "import inspect; from srmf.tools.entity_resolver import resolve_entity; src = inspect.getsource(resolve_entity); print(f'has oc_tool: {\"oc_tool\" in src}'); print(f'has gleif: {\"gleif_tool\" in src}'); print(f'has yente: {\"yente_tool\" in src}'); print(f'has opencorporates in source_results: {\"opencorporates\" in src}')"`  Expected: `has oc_tool: False`, `has gleif: True`, `has yente: True`, `has opencorporates in source_results: False`.
result: [pending]

### 5. Research agent wrapper imports and signature
expected: Run: `.venv/bin/python -c "import inspect; from srmf.agents.research_agent import run_research; sig = inspect.signature(run_research); print(f'params: {list(sig.parameters.keys())}'); print(f'is_async: {inspect.iscoroutinefunction(run_research)}')"`  Expected: params include `state`, `toolsets`, `store`, `llm_factory`, `http_client`. `is_async: True`.
result: [pending]

### 6. Scoring agent wrapper imports and defaults
expected: Run: `.venv/bin/python -c "import inspect; from srmf.agents.scoring_agent import run_scoring; sig = inspect.signature(run_scoring); print(f'params: {list(sig.parameters.keys())}'); print(f'is_async: {inspect.iscoroutinefunction(run_scoring)}')"`  Expected: params include `state`, `toolsets`, `store`, `llm_factory`. `is_async: True`.
result: [pending]

### 7. Narrative agent wrapper imports and defaults
expected: Run: `.venv/bin/python -c "import inspect; from srmf.agents.narrative_agent import run_narrative; sig = inspect.signature(run_narrative); print(f'params: {list(sig.parameters.keys())}'); print(f'is_async: {inspect.iscoroutinefunction(run_narrative)}')"`  Expected: params include `state`, `toolsets`, `store`, `llm_factory`. `is_async: True`.
result: [pending]

### 8. build_graph compiles without error
expected: Run: `.venv/bin/python -c "from srmf.agents.graph import build_graph; from srmf.store.file_store import FileDataStore; from unittest.mock import MagicMock; ts = MagicMock(); ts.research = []; ts.scoring = []; ts.narrative = []; g = build_graph(toolsets=ts, store=FileDataStore(), llm_factory=lambda name: MagicMock()); print(f'type: {type(g).__name__}'); print(f'nodes: {sorted([n for n in g.get_graph().nodes if n not in (\"__start__\", \"__end__\")])}')"`  Expected: `type: CompiledStateGraph`, `nodes: ['narrative', 'research', 'scoring']`.
result: [pending]

### 9. Feedback loop routing logic
expected: Run: `.venv/bin/python -c "from srmf.agents.state import route_after_scoring; s1 = {'confidence_grade': 'C', 'loop_count': 0}; s2 = {'confidence_grade': 'B', 'loop_count': 1}; s3 = {'confidence_grade': 'C', 'loop_count': 2}; print(f'C+loop0: {route_after_scoring(s1)}'); print(f'B+loop1: {route_after_scoring(s2)}'); print(f'C+loop2: {route_after_scoring(s3)}')"`  Expected: `C+loop0: research` (retry), `B+loop1: narrative` (good confidence), `C+loop2: narrative` (budget exhausted).
result: [pending]

### 10. Full test suite passes
expected: Run: `.venv/bin/python -m pytest tests/ -x --tb=short -q`  Expected: 460+ tests pass, 0 failures, 0 errors.
result: [pending]

## Summary

total: 10
passed: 0
issues: 0
pending: 10
skipped: 0

## Gaps

[none yet]
