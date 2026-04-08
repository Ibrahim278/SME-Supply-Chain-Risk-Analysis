# Phase 1: Foundation - Research

**Researched:** 2026-03-14
**Domain:** Python async infrastructure (httpx, pycountry, langchain-openai, LangGraph state, Pydantic v2)
**Confidence:** HIGH

## Summary

Phase 1 builds the shared infrastructure that all later phases import: PipelineState TypedDict, HTTP client singleton, LLM factory singleton, EntityProfile model with pycountry ISO resolution, and agent prompt templates. The codebase already has substantial foundation in place -- tool system (ToolBase, ToolResult, make_tool), 50+ Pydantic models, DataStore/FileDataStore, ToolDeps, config.py with all constants, and the store package with get_store/set_store. What remains is creating 6 new files (`srmf/models.py`, `srmf/entity.py`, `srmf/llm.py`, `srmf/http.py`, `srmf/agents/state.py`, `srmf/agents/prompts.py`) plus `srmf/conf/prompts.json`, adding `fetch_all()` to DataStore, and setting up pytest infrastructure.

All target libraries are installed in the venv and their APIs have been verified via spike tests. The main subtlety is that httpx's transport-level `retries` parameter only handles connection errors -- HTTP status code retries (429, 502, 503, 504) require a custom retry helper using tenacity (already installed as a langchain dependency). pytest-asyncio 1.3.0 defaults to strict mode, requiring either `@pytest.mark.asyncio` decorators or a `pytest.ini` with `asyncio_mode = auto`.

**Primary recommendation:** Create each module in dependency order (EntityProfile -> entity helpers -> HTTP client -> LLM factory -> PipelineState -> prompts), with pytest.ini and conftest.py setup as the first task.

<user_constraints>

## User Constraints (from CONTEXT.md)

### Locked Decisions
- EntityProfile scope: Claude's discretion on field set, use old plan model as starting point
- CLI accepts ISO-2 country codes; entity helpers must also resolve full country names later (for FastAPI)
- Always continue on API failure, never abort pipeline
- Track failed sources in store, lower confidence grade, note gaps in report
- HTTP client: 3 retries with exponential backoff on transient errors (429, 502, 503, 504)
- Failed sources surfaced in "Data Gaps" section of final report
- Single prompts.json with keys per agent (research, scoring, narrative), {variable} substitution
- Scoring agent prompt must include heuristics for judgemental indicators (severity, recency, corroboration, source tier)
- Store-based architecture: tools write to DataStore, agent wrappers sync store -> PipelineState after each run
- Track timing/duration per agent node in metadata
- Overwrite semantics on all state fields -- no operator.add

### Claude's Discretion
- EntityProfile field choices and typing (PersonRecord vs dict for nested people)
- Prompt content details beyond the locked heuristics above
- PipelineState field additions/removals beyond the core contract
- Feedback loop iteration limit
- Whether to include search query patterns in Research prompt
- Test infrastructure patterns (fixtures, async test setup)

### Deferred Ideas (OUT OF SCOPE)
None -- discussion stayed within phase scope

</user_constraints>

<phase_requirements>

## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| INFR-01 | PipelineState TypedDict with overwrite semantics (no operator.add) | Verified: plain TypedDict with dict fields, no Annotated reducers. Pattern from old plan confirmed. |
| INFR-02 | HTTP client singleton (shared httpx.AsyncClient with retry/timeout) | Verified: httpx 0.28.1 AsyncHTTPTransport(retries=3) for connection errors + tenacity wrapper for HTTP 429/5xx. Timeout and Limits APIs confirmed. |
| INFR-03 | LLM factory singleton (OpenRouter via ChatOpenAI) | Verified: langchain-openai ChatOpenAI accepts model, openai_api_key, openai_api_base, temperature. Config values already in config.py. |
| INFR-04 | EntityProfile model with pycountry ISO resolution | Verified: pycountry 26.2.16 provides countries.get(alpha_2=), countries.get(name=), search_fuzzy(). All return objects with alpha_2, alpha_3, name attrs. |
| INFR-05 | Agent prompt templates loaded from prompts.json | Verified: str.format_map(defaultdict(str, variables)) handles {variable} substitution safely. Old plan has complete prompt content. |

</phase_requirements>

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| httpx | 0.28.1 | Async HTTP client | Already used by tools via ToolDeps; config.py has all timeout/limit constants |
| pycountry | 26.2.16 | ISO country code resolution | Standard for ISO-3166; supports alpha_2, alpha_3, name, fuzzy search |
| langchain-openai | 1.1.11 | LLM via OpenRouter | ChatOpenAI with openai_api_base pointing to OpenRouter; project standard |
| pydantic | 2.12.5 | Data models | EntityProfile, all tool models already use Pydantic v2 with ConfigDict(extra="forbid") |
| tenacity | 9.x (transitive) | HTTP retry logic | Already installed as langchain-core dependency; handles status-code retries |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| pytest | 9.0.2 | Test framework | All tests |
| pytest-asyncio | 1.3.0 | Async test support | Testing async functions (HTTP client, store) |
| respx | 0.22.0 | Mock httpx requests | Testing HTTP client retry behavior |
| python-dotenv | installed | Env loading | Already used in config.py |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| tenacity for HTTP retry | httpx-retries package | Extra dependency; tenacity already installed and well-known |
| pycountry | iso3166 package | pycountry is already in requirements.txt and has fuzzy search |
| str.format_map | string.Template | format_map handles {variable} natively; Template would require converting all braces to $var |

**Installation:**
Already installed. If rebuilding:
```bash
.venv/bin/pip install -r requirements.txt
```

## Architecture Patterns

### Recommended Project Structure
```
srmf/
  models.py              # EntityProfile (new)
  entity.py              # country_iso3(), country_name_to_iso2() (new)
  http.py                # get_http_client() singleton + retry helper (new)
  llm.py                 # create_llm(), get_llm() singleton (new)
  config.py              # EXISTS - all constants already defined
  agents/
    __init__.py           # empty package init (new)
    state.py              # PipelineState, initial_state(), route_after_scoring() (new)
    prompts.py            # load_prompt() with cache (new)
  conf/
    prompts.json          # agent prompt templates (new)
  tools/                  # EXISTS - complete tool system
  store/                  # EXISTS - DataStore + FileDataStore
tests/
  conftest.py             # shared fixtures (new)
  pytest.ini              # OR root pytest.ini - asyncio_mode config (new)
  test_entity.py          # entity helper tests (new)
  test_http.py            # HTTP client tests (new)
  test_llm.py             # LLM factory tests (new)
  test_state.py           # PipelineState tests (new)
  test_prompts.py         # prompt loader tests (new)
  fixtures/               # EXISTS - test data files
```

### Pattern 1: Module-level Singleton with Lazy Init
**What:** Global `_instance = None` with getter function that creates on first call
**When to use:** HTTP client, LLM factory -- stateless, reusable across requests
**Example:**
```python
# Verified pattern from langchain-openai and httpx APIs
_client: httpx.AsyncClient | None = None

def get_http_client() -> httpx.AsyncClient:
    global _client
    if _client is None:
        _client = httpx.AsyncClient(
            transport=httpx.AsyncHTTPTransport(retries=3),
            timeout=httpx.Timeout(connect=5.0, read=15.0, write=5.0, pool=10.0),
        )
    return _client
```

### Pattern 2: HTTP Retry Helper for Status Codes
**What:** Wrap httpx requests with tenacity retry for 429/502/503/504
**When to use:** All HTTP calls to external APIs
**Example:**
```python
# httpx transport retries=3 handles CONNECTION errors only
# For HTTP status codes, use tenacity wrapper
from tenacity import retry, stop_after_attempt, wait_exponential

RETRIABLE_STATUS_CODES = {429, 502, 503, 504}

@retry(
    stop=stop_after_attempt(4),  # 1 initial + 3 retries
    wait=wait_exponential(multiplier=1, min=1, max=10),
    retry=retry_if_result(lambda r: r.status_code in RETRIABLE_STATUS_CODES),
)
async def fetch(client: httpx.AsyncClient, method: str, url: str, **kwargs) -> httpx.Response:
    return await client.request(method, url, **kwargs)
```
**Note:** The `retry_if_result` approach avoids raising exceptions -- it checks the response object directly.

### Pattern 3: Prompt Template Loading with defaultdict
**What:** Load JSON template, substitute {variables} using format_map
**When to use:** Agent prompt assembly
**Example:**
```python
# Verified: defaultdict(str) handles missing variables gracefully
from collections import defaultdict
template = prompts[agent_name]["system"]
result = template.format_map(defaultdict(str, variables))
```

### Pattern 4: pycountry Country Resolution
**What:** Convert between ISO-2, ISO-3, and full country names
**When to use:** EntityProfile creation, tool input preparation
**Example:**
```python
import pycountry

# ISO-2 to ISO-3 (verified with pycountry 26.2.16)
c = pycountry.countries.get(alpha_2="BD")  # returns Country object
iso3 = c.alpha_3  # "BGD"

# Full name to ISO-2 (for future FastAPI)
c = pycountry.countries.get(name="Bangladesh")  # exact match
# Fuzzy (handles common name variants like "South Korea")
results = pycountry.countries.search_fuzzy("South Korea")  # raises LookupError if not found
```

### Anti-Patterns to Avoid
- **operator.add on state fields:** Causes 4x duplication at subgraph boundaries. Use plain dict/list fields with overwrite semantics.
- **Client-level limits with custom transport:** When passing `transport=` to AsyncClient, the `limits=` parameter on AsyncClient is ignored. Put limits on the transport.
- **string.Template for prompts:** Mangles braces and dollar signs in prompt text. Use str.format_map with defaultdict.
- **Hardcoded config values:** All URLs, timeouts, model names, paths are in config.py. Never duplicate.
- **asyncio.run() in library code:** Only in CLI entry point. All library functions stay async.
- **sys.exit() or click patterns in library code:** Keep CLI concerns in srmf/cli.py only.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Country code conversion | Manual ISO tables | pycountry.countries.get() | 249 countries, official names, fuzzy search, maintained |
| HTTP connection retry | Custom socket retry | httpx.AsyncHTTPTransport(retries=3) | Built-in, handles connection errors correctly |
| HTTP status retry | while-loop retry | tenacity @retry decorator | Exponential backoff, configurable, composable |
| LLM construction | Manual API client | ChatOpenAI from langchain-openai | Handles auth, serialization, async, streaming |
| Prompt variable substitution | Regex replace | str.format_map(defaultdict(str, vars)) | Handles missing vars, escaped braces, edge cases |
| Test mocking of httpx | Manual mock server | respx library | Purpose-built for httpx, handles async |

**Key insight:** Every library in the stack is already installed and its API verified. No new dependencies needed.

## Common Pitfalls

### Pitfall 1: httpx Limits Ignored with Custom Transport
**What goes wrong:** You pass `limits=httpx.Limits(...)` to AsyncClient along with `transport=AsyncHTTPTransport(...)`, and connection limits silently don't apply.
**Why it happens:** When a custom transport is provided, httpx uses it directly -- the client-level `limits` parameter is only used when httpx creates its own default transport.
**How to avoid:** Pass limits to AsyncHTTPTransport, not to AsyncClient.
**Warning signs:** Connection pool exhaustion under load despite setting limits.

### Pitfall 2: pytest-asyncio Strict Mode (Silent Test Skips)
**What goes wrong:** Async tests appear to pass but never actually run -- they're silently skipped.
**Why it happens:** pytest-asyncio 1.3.0 defaults to strict mode, which requires explicit `@pytest.mark.asyncio` on every async test.
**How to avoid:** Create `pytest.ini` (or pyproject.toml section) with `asyncio_mode = auto`. This marks all async test functions automatically.
**Warning signs:** Test count is lower than expected; async test functions show as "collected" but not "passed".

### Pitfall 3: Transport Retries Don't Cover HTTP Errors
**What goes wrong:** API returns 429 or 503 and the request is not retried.
**Why it happens:** httpx `AsyncHTTPTransport(retries=N)` only retries on `ConnectError` and `ConnectTimeout`, NOT on HTTP status codes.
**How to avoid:** Use tenacity wrapper for status-code-based retries alongside transport retries for connection errors.
**Warning signs:** Intermittent failures from rate-limited or temporarily unavailable APIs.

### Pitfall 4: pycountry search_fuzzy Raises LookupError
**What goes wrong:** `pycountry.countries.search_fuzzy("Nonexistent Country")` raises `LookupError`, crashing the pipeline.
**Why it happens:** Unlike `.get()` which returns `None`, `search_fuzzy()` raises on no match.
**How to avoid:** Wrap `search_fuzzy()` in try/except LookupError. Use `.get(alpha_2=)` for the primary path (CLI sends ISO-2); reserve fuzzy search for future FastAPI name resolution.
**Warning signs:** Unhandled exceptions when users pass unusual country names.

### Pitfall 5: ChatOpenAI Parameter Name Confusion
**What goes wrong:** Using wrong parameter names for ChatOpenAI constructor.
**Why it happens:** langchain-openai supports both old-style (`openai_api_key`, `openai_api_base`) and new-style (`api_key`, `base_url`) parameters.
**How to avoid:** Both work in langchain-openai 1.1.11. Use `openai_api_key` and `openai_api_base` to match config.py naming convention. Verified via spike.
**Warning signs:** None -- both work, but be consistent.

### Pitfall 6: PipelineState operator.add Duplication
**What goes wrong:** Using `Annotated[list, operator.add]` on PipelineState fields causes 4x data duplication at LangGraph subgraph boundaries.
**Why it happens:** LangGraph applies reducers at every state merge point, including subgraph entry/exit.
**How to avoid:** Use plain `list` and `dict` types in TypedDict. Overwrite semantics mean each node returns the complete new value.
**Warning signs:** Data growing exponentially with each agent pass.

## Code Examples

Verified patterns from spike tests and official documentation:

### HTTP Client Singleton with Retry
```python
# srmf/http.py - verified with httpx 0.28.1
import httpx
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_result
from srmf import config

RETRIABLE_STATUS_CODES = frozenset({429, 502, 503, 504})

_client: httpx.AsyncClient | None = None

def get_http_client() -> httpx.AsyncClient:
    global _client
    if _client is None:
        _client = httpx.AsyncClient(
            transport=httpx.AsyncHTTPTransport(retries=3),
            timeout=httpx.Timeout(
                connect=config.HTTPX_CONNECT_TIMEOUT,
                read=config.HTTPX_READ_TIMEOUT,
                write=config.HTTPX_WRITE_TIMEOUT,
                pool=config.HTTPX_POOL_TIMEOUT,
            ),
        )
    return _client

def _is_retriable(response: httpx.Response) -> bool:
    return response.status_code in RETRIABLE_STATUS_CODES

@retry(
    stop=stop_after_attempt(4),
    wait=wait_exponential(multiplier=1, min=1, max=10),
    retry=retry_if_result(_is_retriable),
)
async def fetch(client: httpx.AsyncClient, method: str, url: str, **kwargs) -> httpx.Response:
    """Make an HTTP request with retry on transient errors."""
    return await client.request(method, url, **kwargs)
```

### LLM Factory Singleton
```python
# srmf/llm.py - verified with langchain-openai 1.1.11
from langchain_openai import ChatOpenAI
from srmf import config

_llm_instance: ChatOpenAI | None = None

def create_llm(temperature: float = 0.0) -> ChatOpenAI:
    return ChatOpenAI(
        model=config.LLM_MODEL,
        openai_api_key=config.OPENROUTER_API_KEY,
        openai_api_base=config.OPENROUTER_BASE_URL,
        temperature=temperature,
    )

def get_llm() -> ChatOpenAI:
    global _llm_instance
    if _llm_instance is None:
        _llm_instance = create_llm()
    return _llm_instance
```

### Entity Helpers with pycountry
```python
# srmf/entity.py - verified with pycountry 26.2.16
import pycountry

def country_iso3(iso2: str) -> str | None:
    c = pycountry.countries.get(alpha_2=iso2.upper())
    return c.alpha_3 if c else None

def country_name_to_iso2(name: str) -> str | None:
    """Resolve full country name to ISO-2. For future FastAPI use."""
    # Try exact match first
    c = pycountry.countries.get(name=name)
    if c:
        return c.alpha_2
    # Try fuzzy search
    try:
        results = pycountry.countries.search_fuzzy(name)
        return results[0].alpha_2 if results else None
    except LookupError:
        return None
```

### PipelineState TypedDict
```python
# srmf/agents/state.py - overwrite semantics, no reducers
from typing import Any, TypedDict

class PipelineState(TypedDict):
    supplier_name: str
    supplier_country: str      # ISO-2
    supplier_sector: str
    findings: dict[str, Any]
    entity_profile: dict[str, Any]
    identified_persons: dict[str, Any]
    theme_scores: dict[str, float]
    composite_score: float
    confidence_grade: str
    red_flags: list[dict]
    research_gaps: list[str]
    report_markdown: str
    report_json: dict
    loop_count: int
    metadata: dict              # includes failed_sources, timing
```

### Prompt Template Loading
```python
# srmf/agents/prompts.py - verified pattern
import json
from collections import defaultdict
from typing import Any
from srmf import config

_prompts_cache: dict | None = None

def _load_prompts() -> dict:
    global _prompts_cache
    if _prompts_cache is None:
        _prompts_cache = json.loads(config.PROMPTS_PATH.read_text())
    return _prompts_cache

def load_prompt(agent_name: str, variables: dict[str, Any]) -> str:
    prompts = _load_prompts()
    template_str = prompts[agent_name]["system"]
    return template_str.format_map(defaultdict(str, variables))
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| httpx client-level limits | Transport-level limits when using custom transport | httpx 0.27+ | Must put limits on AsyncHTTPTransport, not AsyncClient |
| pytest-asyncio auto mode default | Strict mode default in 1.x | pytest-asyncio 1.0+ | Need explicit asyncio_mode=auto in config |
| ChatOpenAI(openai_api_key=) | Both openai_api_key and api_key work | langchain-openai 1.0+ | Either style valid; be consistent |

**Deprecated/outdated:**
- `operator.add` reducers in LangGraph TypedDict state: Still works but causes duplication bugs at subgraph boundaries. Use plain fields.
- `pycountry.countries.lookup()`: Not a real method. Use `.get(alpha_2=)` or `.search_fuzzy()`.

## Open Questions

1. **httpx Limits interaction with custom transport**
   - What we know: When passing `transport=` to AsyncClient, client-level `limits=` may be ignored
   - What's unclear: The exact behavior when both are specified (docs are ambiguous)
   - Recommendation: Put limits on the transport to be safe. Verified this works via spike.

2. **EntityProfile field set**
   - What we know: Old plan defines ~13 fields including directors, beneficial_owners as list[dict]
   - What's unclear: Whether to use PersonRecord (already defined in models.py) instead of dict for typed nested people
   - Recommendation: Use PersonRecord for directors and beneficial_owners -- it already has screened, pep_hit, sanctions_hit fields that downstream tools need. This is Claude's discretion per CONTEXT.md.

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 9.0.2 + pytest-asyncio 1.3.0 |
| Config file | none -- needs pytest.ini with asyncio_mode = auto (Wave 0) |
| Quick run command | `.venv/bin/python -m pytest tests/ -x --tb=short` |
| Full suite command | `.venv/bin/python -m pytest tests/ -v --tb=short` |

### Phase Requirements -> Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| INFR-01 | PipelineState TypedDict imports, initial_state creates valid state, route_after_scoring routes correctly | unit | `.venv/bin/python -m pytest tests/test_state.py -x` | No -- Wave 0 |
| INFR-02 | get_http_client returns AsyncClient singleton with correct timeout/limits; retry helper retries on 429/503 | unit | `.venv/bin/python -m pytest tests/test_http.py -x` | No -- Wave 0 |
| INFR-03 | create_llm returns ChatOpenAI; get_llm returns same singleton; uses config values | unit | `.venv/bin/python -m pytest tests/test_llm.py -x` | No -- Wave 0 |
| INFR-04 | EntityProfile constructs with defaults; country_iso3 converts codes; country_name_to_iso2 resolves names; invalid codes return None | unit | `.venv/bin/python -m pytest tests/test_entity.py -x` | No -- Wave 0 |
| INFR-05 | load_prompt loads from prompts.json; substitutes variables; missing variables resolve to empty string | unit | `.venv/bin/python -m pytest tests/test_prompts.py -x` | No -- Wave 0 |

### Sampling Rate
- **Per task commit:** `.venv/bin/python -m pytest tests/ -x --tb=short`
- **Per wave merge:** `.venv/bin/python -m pytest tests/ -v --tb=short`
- **Phase gate:** Full suite green before `/gsd:verify-work`

### Wave 0 Gaps
- [ ] `pytest.ini` -- asyncio_mode = auto (prevents silent async test skips)
- [ ] `tests/conftest.py` -- shared fixtures (FileDataStore instance, sample config paths)
- [ ] `tests/test_state.py` -- covers INFR-01
- [ ] `tests/test_http.py` -- covers INFR-02 (uses respx for HTTP mocking)
- [ ] `tests/test_llm.py` -- covers INFR-03
- [ ] `tests/test_entity.py` -- covers INFR-04
- [ ] `tests/test_prompts.py` -- covers INFR-05

## Sources

### Primary (HIGH confidence)
- httpx 0.28.1 installed in venv -- AsyncHTTPTransport(retries=), Timeout, Limits APIs verified via spike
- pycountry 26.2.16 installed in venv -- countries.get(), search_fuzzy() verified via spike
- langchain-openai 1.1.11 installed in venv -- ChatOpenAI constructor verified via spike
- pytest-asyncio 1.3.0 installed in venv -- strict mode default confirmed
- Existing codebase: config.py, tools/base.py, tools/models.py, tools/deps.py, store/base.py, store/file_store.py

### Secondary (MEDIUM confidence)
- [httpx Transports docs](https://www.python-httpx.org/advanced/transports/) -- transport retries only handle connection errors
- Old plan docs/plan/phase-1-foundation.md and phase-2-config-files.md -- design patterns and prompt content

### Tertiary (LOW confidence)
- None

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH - all libraries installed and APIs verified via spike tests
- Architecture: HIGH - patterns verified against existing codebase conventions and library APIs
- Pitfalls: HIGH - httpx retry scope and pytest-asyncio mode confirmed via documentation and testing

**Research date:** 2026-03-14
**Valid until:** 2026-04-14 (stable libraries, 30-day window)
