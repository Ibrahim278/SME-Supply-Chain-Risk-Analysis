# Phase 6: Scoring & Narrative - Context

**Gathered:** 2026-03-17
**Status:** Ready for planning

<domain>
## Phase Boundary

Take research findings and produce a scored, graded, and narrated risk assessment with red-flag alerts, confidence grades, and structured report output — all driven by risk_framework.json with zero hardcoded logic. Covers SCOR-01 through SCOR-07 and REPT-01 through REPT-05.

</domain>

<decisions>
## Implementation Decisions

### Scoring Engine — Range Interpolation
- **Continuous interpolation** for range-type deterministic indicators — linearly map raw value across full scale to points_range
- Formula: `points = round(range_min + (risk_position * (range_max - range_min)))`, clamped to points_range
- `interpretation_rules` thresholds provide narrative band labels (low/medium/high) only, NOT discrete scoring breakpoints
- Use Python's built-in `round()` (banker's rounding) consistently — never `int(value + 0.5)`

### Scoring Engine — Normalization Direction
- **Infer from interpretation_rules threshold ordering**: descending thresholds (low=60, medium=30, high=0) → higher raw value = better → invert. Ascending → higher = worse → direct
- CPI: `(100 - value) / 100`, WGI: `(2.5 - value) / 5.0`, EPI: `(100 - value) / 100`, GSI: `value / 50.0`

### Scoring Engine — Config Fields (New)
- Add **`scale: [min, max]`** to each `interpretation_rules` entry — fully config-driven scale bounds, no hardcoded scale hints
- Add **`interpretation_key`** to range indicator scoring — points to interpretation_rules entry (e.g., T5_CPI_INVERT → interpretation_key: "cpi")
- Add **`raw_data_key`** to range/ordinal/continuous indicator scoring — specifies which key in finding.raw_data holds the value (e.g., "cpi_score", "tip_tier", "child_labor_rate")
- Add **`scoring_guidance`** to judgemental indicators — calibration rubric for the LLM (e.g., "30: single allegation. 50: multiple corroborated.")
- Add **`evaluation`** + **`indicator_ids`** to each red_flag_trigger — `"deterministic"` or `"judgemental"` (default: judgemental/LLM)
- All config changes included in Phase 6 Plan 06-01 as first task

### Scoring Engine — Clear/Low-Risk Indicators
- **Evidence-gated**: T1_CLEAR, T2_CLEAR, T4_CLEAR, T5_CLEAR, T6_LOW_RISK, T7_FULL_DISCLOSURE only fire when:
  1. At least 1 finding from a relevant data source exists for the theme (negative/no-hit findings count)
  2. No higher-risk indicator already fired for the theme
- No findings at all → clear indicator does NOT fire (no evidence ≠ all clear)
- Evidence inferred from findings list — if any finding's source_id matches the theme's data_sources, evidence exists

### Scoring Engine — Mitigating Cap (T3)
- **Hard floor** algorithm: `mitigating_cap_algorithm: "hard_floor"` in config
- Sum non-mitigating indicator points into `hard_floor`
- Mitigating credits (negative values) subtracted but final score never goes below hard_floor
- E.g., UFLPA (40) + ILAB (25) = 65 hard_floor. Mitigating -10 → max(65, 55) = 65. Policies can't wash away hard evidence

### Scoring Engine — FindingRecord.status Handling
- Valid statuses: `confirmed | alleged | negative | needs_review`
- `confirmed`: score normally using indicator's evaluation type
- `alleged`: score normally (treated same as confirmed for scoring purposes)
- `negative`: contributes to evidence-gating only (proves a source was checked), does not add points
- `needs_review`: indicator pushed to `needs_judgment` regardless of the indicator's `evaluation` field — Scoring agent decides: confirm (full points) or dismiss (0 points)

### Scoring Engine — Tier 4 Web Evidence
- Apply `entity_multiplier` (0.5) from source_catalog.json when a finding's `source_tier == 4`
- Multiplier applied to awarded points for all scoring types
- Flagged in report as "unverified"
- Tier 3 and above: full points, no multiplier

### Scoring Engine — Indicator Dedup
- **Each indicator fires independently** — a finding tagged with [T1_NO_LEI, T1_NO_BO] fires both indicators separately
- **Once per indicator for deterministic**: if multiple findings match the same indicator, best finding wins (primary: lowest source_tier, tiebreak: highest confidence)
- **All findings forwarded for judgemental**: LLM sees all matching findings to assess corroboration signal (multiple sources about corruption > single source)
- Scores accumulate across indicators, capped at 100 per theme

### Scoring Engine — Two-Pass Flow
- **Single tool with optional `judgement_overrides` param** — no separate finalize tool
- Pass 1: `calculate_theme_score(theme_id, findings)` → returns partial score + needs_judgment list
- Pass 2: `calculate_theme_score(theme_id, findings, judgement_overrides={indicator_id: {points, reasoning}})` → returns final score
- Overrides carry **both points and reasoning** for auditability (FRAMEWORK.md principle #1: transparent)

### Scoring Engine — Composite Score
- **Tool computes composite internally** in `save_scoring_outcome` — agent passes per-theme scores, tool reads weights from risk_framework.json
- Formula: `Σ(theme_score × weight)` — fully config-driven, no hardcoded weights
- Agent never does floating-point weight math

### Scoring Engine — No Findings for Theme
- Theme gets score 0 (no risk signals) but gap tracked in `research_gaps` list
- Confidence grading penalizes sparse data
- Report distinguishes "scored 0 with evidence" from "scored 0 with no data" via gaps annotation

### Traffic Light Bands
- Applied to **both per-theme scores AND composite score** using same bands from risk_framework.json
- ThemeAssessment model already has traffic_light field

### Confidence Grading — Source Counting
- Count **unique source_id + source_domain pairs** — web evidence from reuters.com and bbc.com count as 2 separate sources
- API/curated sources (gleif, yente, cpi) count as 1 each regardless of finding count
- source_domain already on FindingRecord

### Confidence Grading — Floor-Override Policy
- **Layered floors, can only LOWER grade, never raise:**
  - < 6 usable sources → cap at B
  - < 3 usable sources → force C
  - Any Tier 1 source in failed_sources → force C
- No "contradictory findings" detection — that's LLM territory
- **Data freshness: skip for v1** — curated data refreshed offline, APIs return live data. TODO for v2

### Confidence Grading — Failed Sources
- **Agent passes `failed_sources` in `AssessConfidenceInput`** (add field to input model)
- Research agent tracks tool failures, passes through PipelineState to Scoring agent
- Tool resolves tiers via SourceTrustCatalog.source_tier() to check tier 1 failure rule

### Confidence Grading — Reasoning
- **Template-based trace** — tool generates structured explanation: "Grade B: 5 sources (2 tier 1-2). Floor applied: <6 sources, capped at B. Failed sources: yente (tier 2)."
- Deterministic, auditable — not LLM prose

### Red Flag Evaluation — Hybrid Approach
- **5 deterministic triggers** (#1, #2, #3, #8, #11) + any user-added with eval=deterministic: generic indicator_ids check — zero code changes for new triggers
- **5 judgemental triggers** (#4, #5, #6, #7, #9 + user-added, default): LLM evaluates — handles compound conditions (#4 TIP+commodity, #7 CPI+corruption) and judgment calls (#5 "credible", #6 "major", #9 "material")
- **1 manual trigger** (#10): skipped — analyst input only
- `evaluation` field on each red_flag_trigger in config: `"deterministic"` or `"judgemental"` (default: judgemental)
- Deterministic triggers: `indicator_ids` list in config, generic "any fired?" check — zero code changes when user adds/removes triggers

### Red Flag — Two-Pass Pattern
- Same pattern as calculate_theme_score: `check_red_flags()` returns `red_flags` (confirmed) + `needs_judgment` (LLM triggers with relevant findings)
- Agent resolves judgemental triggers, calls back with `judgement_overrides: {trigger_id: true/false}`
- Consistent two-pass workflow across scoring and red flags

### Red Flag — Data Input
- **Store + indicators_fired input**: tool reads findings from store (for raw_data values), gets `indicators_fired: dict[str, list[str]]` from input (Scoring agent's theme scoring results)
- No dependency on save_scoring_outcome running first

### Red Flag — Evidence Strings
- **LLM-generated (default)**: Scoring agent produces contextual evidence from trigger description + findings
- **Generic template (fallback)**: `"{trigger.description}. Finding: {finding.summary}. Source: {finding.source_id} (tier {finding.source_tier})."`
- Both modes supported — LLM default handles arbitrary user-added triggers without code changes

### Red Flag — EDD Checklist
- **LLM-generated from findings** by the Narrative agent — contextual, references actual entity names, sources, evidence
- Not config-driven templates — must work for any trigger type including user-added

### Report — RenderReportTool
- **Pure formatter, no LLM** — takes fully-formed content from Narrative agent, assembles markdown + JSON
- Deterministic: same inputs always produce same report
- Narrative agent does all creative writing; tool handles structure and formatting

### Report — Markdown Template
- **Hardcoded template in tool** following FRAMEWORK.md §10 structure
- Report structure is presentation, not business logic — zero-hardcoded-logic principle doesn't apply
- Sections: header, overall score, theme scores table, red flags/EDD, requires verification, risk narrative (per-theme), key gaps, sources

### Report — Source Attribution
- **Inline citations + grouped source list** — per-theme narratives include `[Source, Tier N]` after key claims, plus grouped SOURCES section at bottom
- FRAMEWORK.md says "source tier alongside each finding" — inline citations are compliance report standard

### Report — JSON Output
- **Full mirror of markdown content** — scores, narratives, sources, red flags, EDD checklist, executive summary all in ReportJson
- Enables v2 features (change comparison, portfolio dashboard)

### Report — Requires Verification Section
- **Dedicated section** listing all `needs_review` findings with entity name, match score, source, and what to verify
- Distinct from EDD checklist (EDD = red flag verification, this = finding verification)
- Analyst gets clear checklist of uncertain items

### Report — Supplier Metadata
- **Read from store**: entity profile (name, country) + pipeline input (sector) already persisted by Research agent
- assessment_date = datetime.now()
- No extra input fields on RenderReportInput

### Report — Persistence
- Tool returns `{markdown, json_report}` and persists ReportJson to store
- CLI (Phase 8) writes markdown/JSON files via --output flag

### LLM Role — Scoring Agent Workflow
- **Structured prompt guides workflow** in prompts.json — step-by-step: score each theme (two-pass), check red flags (two-pass), assess confidence, save outcome
- Agent follows script but has judgment authority within each step
- 14+ tool calls for scoring alone — structured prompt ensures reliability

### LLM Role — Judgemental Scoring Calibration
- **Scoring rubric hints in config** via `scoring_guidance` field on judgemental indicators
- Provides calibration: "30: single allegation. 50: multiple corroborated." LLM sees rubric + findings
- Auditable, config-driven calibration

### LLM Role — Judgment Reasoning
- **Points + reasoning captured** in judgement_overrides: `{indicator_id: {points: int, reasoning: str}}`
- Reasoning persisted in store via save_scoring_outcome
- Available to Narrative agent for per-theme narrative consistency
- Matches FRAMEWORK.md transparency principle

### LLM Role — Reasoning Flow to Narrative
- **Judgement reasoning flows via store**: save_scoring_outcome persists `judgement_reasoning` dict
- get_scores returns reasoning alongside scores
- Narrative agent sees exactly why each judgment was made — ensures consistency between scores and narrative

### LLM Role — Narrative Generation
- **Free-form with required elements**: natural prose but prompt requires (1) key findings with inline [Source, Tier] citations, (2) score justification, (3) gaps/uncertainties
- Executive summary generated **after** per-theme narratives — synthesizes full picture
- EDD checklist and key_gaps generated by Narrative agent, passed to render_report

### Claude's Discretion
- Exact markdown template formatting (spacing, separators, emoji usage)
- IndicatorFired model extensions for reasoning field
- Internal scoring engine implementation (loop structure, error handling)
- Confidence template string exact wording
- Narrative agent prompt engineering (tone, length guidance)
- How render_report extracts needs_review findings for the Requires Verification section
- Exact fallback evidence template string

### FindingRecord.confidence Convention
- **Source-appropriate confidence**, documented convention for Research tools:
  - API/curated tools (GLEIF, CPI, ILAB, EPI, etc.): `confidence = 1.0` (deterministic data)
  - Yente matches: `confidence = match_score / 100` (normalized 0-1)
  - Web evidence: tier-based default (`tier 1-2: 0.8`, `tier 3: 0.6`, `tier 4: 0.4`)
  - XML fuzzy matches: `confidence = match_score / 100`
- **Dedup sort order**: primary by `source_tier` (lower = better), secondary by `confidence` (higher = better). Authoritative sources always win over web evidence.

### Testing Strategy
- **Exhaustive unit tests** (~20+): one per scoring type (fixed, ordinal, range, continuous), mitigating cap, clear gates (with/without evidence), tier 4 multiplier, needs_review deferral, indicator dedup, two-pass with overrides, composite score, red flag deterministic, red flag needs_judgment, confidence grading (all grade paths, floor overrides, failed tier 1), report markdown structure, report JSON completeness
- **Integration test** with realistic findings across all themes
- **All tests print actual results** (project convention)
- **Mock + integration split**: same pattern as Phases 2-5 (@pytest.mark.integration for live store tests)

### Findings Tools (Phase 6 implements)
- **SaveFindingTool, GetFindingsTool, SaveEntityProfileTool, SaveIdentifiedPersonTool** — all stubs, implemented in Phase 6 (store CRUD operations, not agent logic)
- Phase 7 focuses purely on agent wrappers — all store operations completed by Phase 6
- Research agent (Phase 7) responsible for saving negative findings (`status: "negative"`) — critical for evidence-gating of clear indicators

### Narrative Agent Design
- **No generate_narrative tool** — Narrative agent generates all prose directly in its LLM reasoning
- Narrative toolset: `[get_findings, get_scores, render_report]`
- Agent reads data, generates executive_summary + per-theme narratives + EDD checklist + key_gaps in its reasoning, passes to render_report
- `generate_narrative` from PROJECT.md effectively replaced by agent's own generation

### Plan Split (3 plans)
- **06-01**: Config migration (risk_framework.json updates) + model updates + findings tools (SaveFindingTool, GetFindingsTool, SaveEntityProfileTool, SaveIdentifiedPersonTool) + GetScoringRulesTool + CalculateThemeScoreTool (all 4 scoring types, mitigating cap, clear gates, tier 4 multiplier, dedup, two-pass) + ~12 scoring tests
- **06-02**: Confidence + red flags + persistence — AssessConfidenceTool, CheckRedFlagsTool (hybrid eval), SaveScoringOutcomeTool, GetScoresTool + store layer additions + ~8 tests
- **06-03**: Report generation — RenderReportTool (markdown + JSON), store persistence for report, Requires Verification section + ~4 tests
- Dependency chain: 06-01 → 06-02 → 06-03

### Store Layer Changes
- **Typed store methods with Pydantic models** — consistent with existing cpi(), epi(), wgi() pattern
- New Pydantic models: `ScoringOutcome` (theme_scores, composite_score, confidence_grade, red_flags, research_gaps, judgement_reasoning), `PipelineInput` (supplier_name, country, sector). `ReportJson` already exists.
- New DataStore ABC + FileDataStore methods: `save_scoring_outcome()` / `scoring_outcome()`, `save_report()` / `report()`, `save_pipeline_input()` / `pipeline_input()`
- All read methods use lazy-loading cache (consistent with existing pattern)
- Write: `model_dump()` → JSON file. Read: JSON → `model_validate()` → cached instance.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Scoring Methodology
- `docs/FRAMEWORK.md` §1-3 — Scoring overview, 7 themes with weights, point-based indicators per theme (fixed, ordinal, range, continuous)
- `docs/FRAMEWORK.md` §4 — Confidence grade criteria (A/B/C), source trust tiers (1-4), entity_multiplier for Tier 4
- `docs/FRAMEWORK.md` §5 — 11 red-flag triggers with EDD recommendation
- `docs/FRAMEWORK.md` §10 — Report template structure
- `docs/FRAMEWORK.md` §11 — Design principles (transparent, explainable, conservative, actionable, consistent, extensible)

### Configuration
- `srmf/conf/risk_framework.json` — Themes, indicators, scoring rules, traffic_light bands, confidence_grades, red_flag_triggers, interpretation_rules, feedback_loop. **Config migration needed**: add scale, interpretation_key, raw_data_key, scoring_guidance, evaluation, indicator_ids
- `srmf/conf/source_catalog.json` → `domain_trust` — entity_multiplier for Tier 4 scoring, source_tier resolution for confidence grading

### Old Plan Reference
- `docs/plan/phase-4-scoring-tools.md` §Tasks 23-27 — Detailed implementation guidance for all scoring/narrative tools, test patterns, framework-driven rules, scoring engine algorithm, confidence floor-override policy, composite score formula

### Existing Code (Phase 6 implements)
- `srmf/tools/scoring.py` — 6 tool stubs: GetScoringRulesTool, CalculateThemeScoreTool, AssessConfidenceTool, CheckRedFlagsTool, SaveScoringOutcomeTool, GetScoresTool
- `srmf/tools/report.py` — RenderReportTool stub
- `srmf/tools/models.py` — All input/output Pydantic models (need updates: add judgement_overrides, failed_sources, indicators_fired, judgement_reasoning fields)
- `srmf/store/base.py` — RiskFramework accessor class with theme weights, indicator points, traffic_light bands, confidence criteria, red flag triggers, ordinal maps, interpretation rules
- `srmf/tools/registry.py` — Toolsets.scoring and Toolsets.narrative already wired with all tool instances
- `srmf/tools/findings.py` — SaveFindingTool, GetFindingsTool (store-aware, used by scoring tools)
- `srmf/store/base.py` → SourceTrustCatalog — source_tier(), domain_tier(), entity_multiplier() for tier resolution

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `srmf/store/base.py::RiskFramework`: Full accessor class — theme_weight(), indicators_for_theme(), indicator_points(), ordinal_map(), traffic_light(), confidence_criteria(), red_flag_triggers(), interpretation(), has_mitigating_cap(), is_mitigating(), score_cap/score_floor
- `srmf/store/base.py::SourceTrustCatalog`: source_tier(), domain_tier(), entity_multiplier() — for Tier 4 multiplier and confidence tier resolution
- `srmf/tools/base.py`: ToolBase ABC + ToolResult envelope + make_tool factory — all scoring/report tools use this
- `srmf/tools/models.py`: FindingRecord, IndicatorFired, JudgementalIndicator, RedFlag, ThemeAssessment, SourceCitation, ReportJson — all helper models exist
- `srmf/tools/registry.py`: build_toolsets() already wires all 7 scoring/narrative tools into Toolsets.scoring and Toolsets.narrative

### Established Patterns
- Pydantic v2 with ConfigDict(extra="forbid") on all models
- Async-first: all tool methods are async def run()
- Generic envelope: ToolResult[O] wraps every tool return
- DI via constructor injection (DataStore)
- Store-aware tools read from store, no singleton access
- Config loaded via RiskFramework accessor (already cached in store)

### Integration Points
- `srmf/conf/risk_framework.json` — Add scale, interpretation_key, raw_data_key, scoring_guidance to indicators; add evaluation, indicator_ids to red_flag_triggers
- `srmf/tools/models.py` — Update CalculateThemeScoreInput (add judgement_overrides), CheckRedFlagsInput (add indicators_fired, judgement_overrides), AssessConfidenceInput (add failed_sources), SaveScoringOutcomeInput (add judgement_reasoning), CheckRedFlagsData (add needs_judgment), GetScoresData (add judgement_reasoning)
- `srmf/store/base.py` — Add typed ABC methods: save_scoring_outcome/scoring_outcome, save_report/report, save_pipeline_input/pipeline_input. Add ScoringOutcome and PipelineInput Pydantic models.
- `srmf/store/file_store.py` — Implement new typed store methods with lazy-loading cache and JSON persistence

</code_context>

<concerns>
## Implementation Concerns

### 1. Model I/O Contract Gaps
Several Pydantic models need updates: CalculateThemeScoreInput (judgement_overrides), CheckRedFlagsInput (indicators_fired, judgement_overrides), AssessConfidenceInput (failed_sources), SaveScoringOutcomeInput (judgement_reasoning), CheckRedFlagsData (needs_judgment), GetScoresData (judgement_reasoning), IndicatorFired (reasoning). Significant model churn but straightforward.

### 2. risk_framework.json Config Migration Scope
Adding interpretation_key, raw_data_key, scale, scoring_guidance across ~30 indicator entries and evaluation + indicator_ids across 11 red flag triggers. Mechanical but error-prone — should be first task with thorough validation.

### 3. Scoring Agent Token Budget
14+ tool calls for theme scoring (7 themes × 2 passes), plus red flags (2 passes), confidence, and save. Each call returns findings and indicator data. For assessments with 50+ findings, agent context window could get large. Agent prompt should be efficient and tools should return minimal data. (Phase 7 concern but affects tool output design.)

### 4. FindingRecord.confidence Reliability (RESOLVED)
Confidence convention documented: API/curated=1.0, Yente=score/100, web=tier-based default, XML=score/100. Dedup sorts by source_tier first, confidence second. Research tools (Phases 2-5) need to follow this convention — verify existing tools set confidence correctly.

### 5. Narrative Agent Has No Generate Tool
Narrative toolset is [get_findings, get_scores, render_report]. All narrative generation (executive summary, per-theme narratives, EDD checklist, key_gaps) happens in the agent's LLM reasoning, not via tools. Agent prompt must be very explicit about what to generate and in what format. (Phase 7 prompt design concern.)

</concerns>

<specifics>
## Specific Ideas

- "the user can add and remove red flags at any time" — drove the decision for evaluation + indicator_ids config fields and LLM-default evidence generation. Zero code changes when triggers change.
- "i want both of these options. defaults to llm-generated" — red flag evidence supports both LLM-generated (default) and generic template (fallback)
- "tell me the pros and cons of each and which one is better" — all decisions include trade-off analysis

</specifics>

<deferred>
## Deferred Ideas

- **Data freshness for confidence grading** — v2 feature. Would add data_date to FindingRecord and all research tools.
- **Change comparison alerts** — v2 feature per REQUIREMENTS.md (ENHX-04). Report includes placeholder "First scan — no comparison" section.
- **Compound condition syntax for deterministic red flag triggers** — cross-theme triggers (#4, #7) use judgemental (LLM) evaluation instead. Full condition DSL deferred unless user demand emerges.

### Phase 7 Handoff (carry into Phase 7 discuss-phase)
- **Scoring-agent prompt/workflow** — structured prompt in `prompts.json` guides scoring agent's two-pass workflow (call CalculateThemeScore, review needs_judgment, call again with overrides)
- **Narrative-agent generation** — executive summary generated AFTER per-theme narratives; required elements defined in CONTEXT.md §Narrative Agent Design
- **Research-agent responsibility for saving negative findings** — research agent (Phase 7) must call SaveFindingTool with `status: "negative"` for clear/low-risk evidence gating to work
- **Finding confidence convention** — upstream research tools should set confidence by source type (API/curated = 0.95, scraped = 0.7, LLM-inferred = 0.5) so scoring dedup and confidence grading consume meaningful values

</deferred>

---

*Phase: 06-scoring-narrative*
*Context gathered: 2026-03-17*
