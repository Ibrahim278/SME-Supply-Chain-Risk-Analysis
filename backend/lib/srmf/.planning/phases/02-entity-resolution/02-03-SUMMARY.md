---
phase: 02-entity-resolution
plan: 03
subsystem: tools
tags: [brightdata, mcp, langchain-mcp-adapters, scraping, opencorporates, circuit-breaker]

# Dependency graph
requires:
  - phase: 02-entity-resolution
    provides: "OpenCorporatesLookupTool with direct httpx scraping, entity resolver pipeline"
provides:
  - "BrightData MCP client module (brightdata_scrape, brightdata_search, BrightDataError)"
  - "OpenCorporates tool using BrightData for captcha-free scraping"
  - "Reusable MCP infrastructure for Phase 5 web intelligence"
affects: [05-web-intelligence, 07-assessment-pipeline]

# Tech tracking
tech-stack:
  added: [langchain-mcp-adapters, mcp]
  patterns: [singleton-with-asyncio-lock, circuit-breaker, mcp-tool-output-normalization]

key-files:
  created:
    - srmf/tools/brightdata_mcp.py
    - tests/test_brightdata_mcp.py
  modified:
    - srmf/tools/opencorporates.py
    - tests/test_opencorporates.py

key-decisions:
  - "streamable_http transport (not http or SSE) -- spike confirmed langchain-mcp-adapters 0.2.1 uses Literal['streamable_http']"
  - "MultiServerMCPClient not used as context manager -- spike confirmed async with raises NotImplementedError in 0.2.1"
  - "ainvoke() returns list[dict] content blocks, not str -- spike confirmed, _normalize_tool_output handles all cases"
  - "Markdown regex primary, HTML regex fallback -- BrightData returns markdown but HTML fallback ensures robustness"

patterns-established:
  - "MCP tool output normalization: _normalize_tool_output handles str, list[dict], tuple returns from ainvoke()"
  - "Circuit breaker pattern: track _connect_failures, trip after N failures, reset on success"
  - "Lazy asyncio.Lock singleton: _get_init_lock() defers Lock creation to avoid event-loop issues at import time"

requirements-completed: [ENTY-03]

# Metrics
duration: 5min
completed: 2026-03-15
---

# Phase 2 Plan 3: BrightData MCP Client Summary

**BrightData MCP client via langchain-mcp-adapters with circuit breaker, captcha detection, and OpenCorporates integration**

## Performance

- **Duration:** 5 min
- **Started:** 2026-03-15T08:54:35Z
- **Completed:** 2026-03-15T08:59:33Z
- **Tasks:** 2
- **Files modified:** 4

## Accomplishments
- BrightData MCP client module with brightdata_scrape() and brightdata_search() async helpers
- Circuit breaker preventing retry storms after consecutive MCP connection failures
- Output normalization for LangChain ainvoke() return types (str, list, tuple)
- OpenCorporates tool swapped from direct httpx to BrightData MCP scraping (resolves captcha blocking)
- Markdown regex for OC search results with HTML fallback

## Task Commits

Each task was committed atomically:

1. **Task 1: BrightData MCP client module (TDD RED)** - `59efb2a` (test)
2. **Task 1: BrightData MCP client module (TDD GREEN)** - `d3ebdcb` (feat)
3. **Task 2: Wire OpenCorporates to BrightData MCP** - `31c7de1` (feat)

_TDD task had separate RED/GREEN commits._

## Files Created/Modified
- `srmf/tools/brightdata_mcp.py` - Internal BrightData MCP client with scrape/search helpers, circuit breaker, captcha detection
- `tests/test_brightdata_mcp.py` - 21 unit tests covering scrape, search, normalization, captcha, circuit breaker
- `srmf/tools/opencorporates.py` - Swapped _scrape_oc_search to use brightdata_scrape(), added markdown regex
- `tests/test_opencorporates.py` - Updated to mock brightdata_scrape, markdown fixtures, BrightDataError test

## Decisions Made
- **Transport: streamable_http** -- spike confirmed langchain-mcp-adapters 0.2.1 accepts `"streamable_http"` (not `"http"` as plan suggested). Adapted based on actual API.
- **Not a context manager** -- spike confirmed MultiServerMCPClient raises NotImplementedError when used with `async with`. Create instance and call `get_tools()` directly.
- **ainvoke returns list[dict]** -- spike confirmed MCP-backed tools return `[{"type": "text", "text": "..."}]`, not plain str. `_normalize_tool_output()` handles all documented variants.
- **Markdown regex primary, HTML fallback** -- BrightData returns markdown from scrape_as_markdown, but HTML fallback preserves robustness for edge cases.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Transport value "http" not valid -- used "streamable_http"**
- **Found during:** Task 1 spike
- **Issue:** Plan specified `"http"` transport but langchain-mcp-adapters 0.2.1 only accepts `Literal['streamable_http']` for HTTP-based connections
- **Fix:** Used `"streamable_http"` as transport value (plan had this as fallback option)
- **Files modified:** srmf/tools/brightdata_mcp.py
- **Verification:** Spike connected successfully, all tests pass
- **Committed in:** d3ebdcb (Task 1 GREEN commit)

**2. [Rule 3 - Blocking] MultiServerMCPClient cannot be used as async context manager**
- **Found during:** Task 1 spike
- **Issue:** Spike showed `async with MultiServerMCPClient(...)` raises NotImplementedError in v0.2.1
- **Fix:** Create instance directly without context manager, call get_tools() on instance
- **Files modified:** srmf/tools/brightdata_mcp.py
- **Verification:** Spike verified tools retrieved successfully
- **Committed in:** d3ebdcb (Task 1 GREEN commit)

---

**Total deviations:** 2 auto-fixed (2 blocking -- both discovered via spike)
**Impact on plan:** Both deviations were API surface differences caught by mandatory spike. Plan had anticipated the transport fallback. No scope creep.

## Issues Encountered
None beyond the spike-discovered deviations documented above.

## User Setup Required
None - BRIGHTDATA_MCP_URL already configured in .env.

## Next Phase Readiness
- Phase 2 (Entity Resolution) fully complete with all 3 plans done
- BrightData MCP client ready for reuse in Phase 5 (Web Intelligence)
- brightdata_scrape() and brightdata_search() available as shared infrastructure
- 115 tests passing, no regressions

## Self-Check: PASSED

All files verified present. All commit hashes verified in git log.

---
*Phase: 02-entity-resolution*
*Completed: 2026-03-15*
