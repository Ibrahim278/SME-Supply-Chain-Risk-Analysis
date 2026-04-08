---
status: resolved
phase: 02-entity-resolution
source: [02-01-SUMMARY.md, 02-02-SUMMARY.md]
started: 2026-03-15T04:30:00Z
updated: 2026-03-15T09:09:00Z
---

## Current Test
<!-- OVERWRITE each test - shows where we are -->

[testing complete]

## Tests

### 1. Unit Test Suite
expected: All 86 entity resolution tests pass — pytest runs test_gleif.py, test_yente.py, test_opencorporates.py, test_entity_resolver.py with no failures
result: pass

### 2. GLEIF LEI Lookup (Live API)
expected: GleifLookupTool.run("Apple Inc", "US") returns a ToolResult with LEI string, legal_name, entity_status, and jurisdiction from the live GLEIF API
result: pass

### 3. Yente Sanctions Match (Live)
expected: YenteMatchTool.run("Sberbank") returns a ToolResult with matched entities, each having a score above the configured discard_below threshold, from the local Yente server
result: pass

### 4. OpenCorporates Lookup (Live)
expected: OpenCorporatesLookupTool.run("Microsoft Corporation") returns a ToolResult with at least one company match containing company_number and jurisdiction_code
result: issue
reported: "OpenCorporates uses direct httpx scrape instead of BrightData MCP. Gets captcha-blocked, returns 0 matches. BrightData MCP tools are available NOW (scrape_as_markdown, scrape_as_html) and CONTEXT.md explicitly specified BrightData scraping. Planner incorrectly assumed BrightData was Phase 5 only."
severity: blocker

### 5. Composite Entity Resolution (Live)
expected: resolve_entity("Apple Inc", "US") returns EntityResolutionResult with a populated EntityProfile (legal_name, LEI, country), resolution_depth set, and source classification for each tool
result: pass

### 6. Config Validation
expected: entity_resolution.json loads via EntityResolutionConfig, contains thresholds (discard_below, confirm_above), disambiguation settings (gleif_status_priority), and web_fallback config (trigger_fields)
result: pass

## Summary

total: 6
passed: 5
issues: 1
pending: 0
skipped: 0

## Gaps

- truth: "OpenCorporates lookup returns company matches via BrightData scraping"
  status: resolved
  reason: "User reported: OpenCorporates uses direct httpx scrape instead of BrightData MCP. Gets captcha-blocked, returns 0 matches. BrightData MCP tools are available NOW and CONTEXT.md explicitly specified BrightData scraping. Additionally, captcha-blocked response is misclassified as no_match instead of failure — tool returns success with empty matches on a 200 captcha page instead of detecting the block and returning self.failure()."
  severity: blocker
  test: 4
  root_cause: "BrightData scraping should have been in Foundation phase as shared infrastructure (like http client). Planner incorrectly deferred it to Phase 5, then offered direct httpx as a workaround. BrightData MCP (scrape_as_markdown, scrape_as_html) is available NOW via BRIGHTDATA_MCP_URL in .env. Secondary: no captcha/bot-detection on 200 responses."
  artifacts:
    - path: "srmf/tools/opencorporates.py"
      issue: "_scrape_oc_search() uses direct httpx instead of BrightData; no captcha detection"
  missing:
    - "Create BrightData scraping utility in foundation layer (srmf/brightdata.py or similar)"
    - "Replace _scrape_oc_search() with BrightData-backed scraping"
    - "Add captcha/bot-detection check as fallback safety"
  debug_session: ""
