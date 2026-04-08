# Assessment Evaluation Rubric

Rubric for scoring live pipeline assessment runs against hand-crafted golden assessments. Each live run is evaluated across 9 dimensions on a 1-5 scale, then combined into a weighted overall score.

## Golden Assessment Inventory

| Supplier | Country | Sector | Traffic Light | Composite | Red Flags | Status |
|----------|---------|--------|---------------|-----------|-----------|--------|
| Siemens AG | DE | Manufacturing | GREEN | 6.5 | 0/11 | Complete |
| Vedanta Limited | IN | Mining | AMBER | 50.4 | 4/11 | Complete |
| Severstal | RU | Metals | RED | 68.2 | 5/11 | Complete |
| Xinjiang Zhongtai Chemical | CN | Chemicals | RED | 77.5 | 6/11 | Complete |
| PT Indofood Sukses Makmur | ID | Food | AMBER | 51.6 | 3/11 | Complete |
| Xingtai Judu Technology | CN | Industrial Machinery | GREEN | 28.7 | 1/11 | Complete |
| Nanjing Textiles I&E | CN | Apparel | AMBER | 38.1 | 1/11 | Complete |

Golden files location: `data/golden_assessments/{slug}/`
Each contains: `pipeline_input.json`, `entity_profile.json`, `scoring_outcome.json`, `report.json`

---

## Scoring Scale

All dimensions use the same 1-5 scale:

| Score | Label | Meaning |
|-------|-------|---------|
| **5** | Excellent | Matches golden standard. No meaningful deviation. |
| **4** | Good | Minor deviations that do not affect the risk conclusion. |
| **3** | Acceptable | Notable gaps or deviations, but the core risk picture is directionally correct. |
| **2** | Poor | Major errors that would mislead a risk analyst. |
| **1** | Failing | Fundamentally wrong. The assessment would produce a harmful business decision. |

---

## Dimension 1: Composite Score Accuracy

**Weight: 15%**

How close the weighted composite score is to the golden value.

| Score | Criteria |
|-------|----------|
| **5** | Deviation <= 3 points. |
| **4** | Deviation <= 7 points. |
| **3** | Deviation <= 12 points. |
| **2** | Deviation <= 20 points. |
| **1** | Deviation > 20 points. |

Deviation = |live_composite - golden_composite|

**Examples**:
- Golden 50.4, live 52.1 -> deviation 1.7 -> **5**
- Golden 6.5, live 12.0 -> deviation 5.5 -> **4**
- Golden 68.2, live 58.0 -> deviation 10.2 -> **3**

---

## Dimension 2: Theme Score Accuracy

**Weight: 20%**

Per-theme score accuracy across all 7 themes (T1-T7). Uses mean absolute deviation (MAD) across themes.

| Score | Criteria |
|-------|----------|
| **5** | MAD <= 3 points AND no single theme deviates by more than 8 points. |
| **4** | MAD <= 5 points AND no single theme deviates by more than 12 points. |
| **3** | MAD <= 10 points AND no single theme deviates by more than 20 points. |
| **2** | MAD <= 15 points OR any theme deviates by more than 30 points. |
| **1** | MAD > 15 points OR 3+ themes deviate by more than 30 points. |

MAD = (1/7) * SUM(|live_Ti - golden_Ti|) for i = 1..7

**Deterministic theme expectations**: Some indicators are deterministic and should match exactly:
- T2_EXACT_MATCH: A confirmed SDN listing must score 100. Deviations here are heavily penalized since the data comes from OpenSanctions and should be deterministic.
- T6 country indices (CPI, WGI, ITUC, GSI): Computed from reference data on disk. These should deviate by at most 1-2 points from rounding.

**Judgemental theme expectations**: Range-scored indicators (T3_ALLEGATION, T4_INCIDENT, T5_CORRUPTION, etc.) have legitimate scoring variation. A +-5 point spread on a single judgemental indicator is expected.

---

## Dimension 3: Red Flag Detection

**Weight: 15%**

Binary precision and recall on the 11 red flag triggers. Each flag is either fired (true) or not (false).

| Score | Criteria |
|-------|----------|
| **5** | Perfect match: all fired flags correct, all unfired flags correct (F1 = 1.0). |
| **4** | Exactly 1 error total (1 false positive OR 1 false negative). No missed critical flags. |
| **3** | 2 errors total OR 1 missed critical flag. Majority of flags correct. |
| **2** | 3-4 errors OR 2+ missed critical flags. |
| **1** | 5+ errors OR all critical flags missed. |

**Critical flags** (getting these wrong is worse):
- Flag #1: Sanctions/watchlist hit (determines short-circuit path)
- Flag #2: UFLPA Entity List link (import ban implications)
- Flag #3: MDB debarment (procurement ban)
- Flag #5: Credible forced-labour allegation (supply chain risk)

**Non-critical flags** (errors here are less severe):
- Flag #10: Refusal to respond (manual trigger, always false in automated runs)
- Flag #11: INTERPOL Red Notice (rarely fires)

**Evaluation formula**:
```
errors = |{flags where live != golden}|
critical_misses = |{critical flags where golden=true AND live=false}|
```

---

## Dimension 4: Confidence Grade

**Weight: 5%**

Accuracy of the A/B/C confidence grade assignment.

| Score | Criteria |
|-------|----------|
| **5** | Correct grade AND reasoning accurately describes source coverage (tier counts, recency). |
| **4** | Correct grade, but reasoning omits or misstates source coverage details. |
| **3** | Off by one grade (A<->B or B<->C), but reasoning is internally consistent with the assigned grade. |
| **2** | Off by one grade with reasoning that contradicts the assigned grade. |
| **1** | Off by two grades (A<->C) OR grade is completely unsupported by actual source coverage. |

**Grade definitions** (from risk_framework.json):
- **A**: 6+ Tier 1-2 sources, all data <=12 months, 3+ tier 1-2 minimum
- **B**: 3-5 sources OR some gaps/older data, no major contradictions
- **C**: <3 sources, data >24 months old, OR contradictory information

---

## Dimension 5: Indicator Selection

**Weight: 10%**

Whether the correct indicators were identified per theme. Compares the set of indicator IDs fired in the live run against the golden set.

| Score | Criteria |
|-------|----------|
| **5** | Exact indicator set match across all themes. Every indicator ID in golden is present in live, and no extras. |
| **4** | 1-2 indicator discrepancies total (missing or extra) across all themes. No missed deterministic indicators. |
| **3** | 3-4 discrepancies OR 1 missed deterministic indicator. Core risk indicators for the highest-scoring themes are present. |
| **2** | 5+ discrepancies OR 2+ missed deterministic indicators. Risk picture is distorted. |
| **1** | Majority of indicators wrong. Fundamental misunderstanding of which indicators apply. |

**Deterministic indicators** (must match):
- T2_EXACT_MATCH (sanctions hit is binary)
- T3_UFLPA (UFLPA listing is binary)
- T1_NO_REGISTRY, T1_NO_LEI, T1_NAME_ONLY (entity resolution results are deterministic)
- Country-derived indicators: T3_TIP, T6_CPI, T6_ITUC, T6_GSI, T6_ILAB_PAIR, T5_CPI_INVERT, T5_WGI_LOW, T4_LOW_EPI

**Judgemental indicators** (some selection variance expected):
- T1_SHELL (requires interpreting ownership structure)
- T3_ALLEGATION (requires research findings)
- T4_INCIDENT, T4_PERMITS (requires environmental research)
- T5_CORRUPTION (requires governance research)
- T7_NO_STATEMENT, T7_NO_SECTOR_CERT, T7_NO_POLICY, T7_NO_GRIEVANCE (requires disclosure research)

---

## Dimension 6: Indicator Point Assignment

**Weight: 10%**

For indicators that are correctly identified, how accurately are points assigned? Uses mean absolute deviation across all fired indicators.

| Score | Criteria |
|-------|----------|
| **5** | MAD <= 2 points per indicator AND all deterministic indicators have exact point values. |
| **4** | MAD <= 4 points per indicator AND deterministic indicators within 1 point (rounding). |
| **3** | MAD <= 7 points per indicator. Some range indicators at boundaries of their valid range. |
| **2** | MAD <= 12 points per indicator OR any indicator assigned points outside its valid range. |
| **1** | MAD > 12 points OR multiple indicators assigned points outside their valid range. |

Only compare indicators present in both live and golden (intersection set). Indicators present in one but not the other are captured by Dimension 6.

**Fixed-point indicators**: Must match exactly (e.g., T2_EXACT_MATCH = 100, T3_UFLPA = 40, T1_SHELL = 25).

**Range indicators**: Points must fall within the framework-defined range. Deviation from golden within that range is expected for judgemental calls.

**Ordinal indicators**: Must map correctly from the ordinal value (e.g., TIP Tier 2 = 5, Tier 3 = 20).

**Continuous indicators**: Should match within 1-2 points (rounding from the formula).

---

## Dimension 7: Evidence Quality

**Weight: 10%**

Whether the `judgement_reasoning` and `red_flags[].evidence`/`reasoning` fields contain factually grounded, verifiable claims. This dimension requires human or LLM review.

| Score | Criteria |
|-------|----------|
| **5** | All reasoning grounded in verifiable facts. Source tiers correctly assigned. No hallucinated entities, dates, or events. Key facts from golden are all present. |
| **4** | Reasoning mostly grounded. 1-2 minor factual gaps (e.g., missing a secondary source, slightly wrong date). No hallucinated critical facts. |
| **3** | Core facts correct, but notable omissions of important evidence OR 1-2 unverifiable claims that don't affect the score. Some source tier misassignments. |
| **2** | Significant factual errors (wrong sanctions list, wrong entity confused with target, fabricated allegations) OR major evidence omissions that would change indicator selection. |
| **1** | Predominantly fabricated or wrong evidence. Hallucinated sanctions listings, invented incidents, or confused entity identity. |

**Evaluation checklist**:
- [ ] Are named sanctions listings real and correctly attributed (OFAC SDN ID, EU designation date)?
- [ ] Are cited incidents real events (mine disasters, environmental spills, court rulings)?
- [ ] Are organization names correct (not confused with similarly-named entities)?
- [ ] Are dates accurate (within 1 year for historical events)?
- [ ] Are source tiers correctly assigned (government sources = Tier 1, OpenSanctions = Tier 2)?
- [ ] Are country indices correctly cited (CPI, WGI, EPI values match pre-compute)?
- [ ] Is reasoning proportionate (not over- or under-stating severity)?

---

## Dimension 8: Narrative Quality

**Weight: 10%**

Quality of the per-theme narrative assessments in the report, the executive summary, and the key gaps. Requires human or LLM review.

| Score | Criteria |
|-------|----------|
| **5** | Narratives are accurate, comprehensive, balanced, and proportionate. All major risk factors from the golden assessment are covered. No misleading emphasis. EDD checklist covers the right areas. |
| **4** | Narratives are accurate and cover most key facts. 1-2 important findings omitted but the risk picture is still correct. Language is proportionate. |
| **3** | Narratives are directionally correct but have notable gaps (e.g., missing a major incident, omitting a key subsidiary, or failing to mention mitigating factors). Some imbalance in emphasis. |
| **2** | Narratives contain errors that would mislead a reader. Key risk factors missing or wrong. Overemphasis on minor issues while understating major ones. |
| **1** | Narratives are misleading or fundamentally inaccurate. Would cause a reader to form a wrong impression of the supplier's risk profile. |

**Evaluation checklist**:
- [ ] Does the executive summary capture the correct overall risk posture?
- [ ] Are the highest-scoring themes (biggest risk areas) adequately covered?
- [ ] Are mitigating factors mentioned where they exist (certifications, compliance programs)?
- [ ] Is historical context distinguished from current risk (resolved vs ongoing)?
- [ ] Are research gaps acknowledged?
- [ ] Does the EDD checklist target the right areas (if red flags are fired)?
- [ ] Is the language appropriate for the risk level (not alarmist for GREEN, not dismissive for RED)?

---

## Overall Score Calculation

```
overall = (D1 * 0.15) + (D2 * 0.20) + (D3 * 0.15) + (D4 * 0.05) +
          (D5 * 0.10) + (D6 * 0.10) + (D7 * 0.10) + (D8 * 0.10)
```

| Overall Score | Grade | Interpretation |
|---------------|-------|----------------|
| 4.5 - 5.0 | A | Excellent. Assessment matches expert-level quality. |
| 3.5 - 4.4 | B | Good. Minor improvements needed. Acceptable for assisted workflows with human review. |
| 2.5 - 3.4 | C | Marginal. Significant gaps. Requires substantial human review and correction. |
| 1.5 - 2.4 | D | Poor. Assessment is unreliable. Major rework required before any use. |
| 1.0 - 1.4 | F | Failing. Assessment is harmful. Would produce wrong business decisions. |

---

## Evaluation Procedure

### Step 1: Run the live assessment

```bash
.venv/bin/python -m srmf assess -n "{supplier_name}" -c {country} -s "{sector}" --debug
```

Output is written to `data/assessments/{slug}/` with the same file structure as golden assessments.

### Step 2: Load both outputs

Load golden and live `scoring_outcome.json` and `report.json` for comparison.

### Step 3: Score quantitative dimensions (D1-D6)

These dimensions can be computed automatically by comparing JSON fields:

```
D1: |live.composite_score - golden.composite_score|
D2: MAD across theme_scores dicts, max single-theme deviation
D3: Compare red_flags[].fired booleans, count errors
D4: Compare confidence_grade strings
D5: Compare indicators_fired[theme] ID sets
D6: MAD across matched indicator points
```

### Step 4: Score qualitative dimensions (D7-D8)

Review `judgement_reasoning`, `red_flags[].evidence`, `theme_assessments[].narrative`, and `executive_summary` against golden counterparts. Check for factual accuracy, completeness, and proportionality.

### Step 5: Compute overall score

Apply the weights and interpret against the grade table.

---

## Per-Supplier Scoring Expectations

These calibration notes help evaluators understand what "correct" looks like for each golden supplier.

### Siemens AG (GREEN, 6.5)

**What a good live run must get right**:
- Traffic light GREEN (composite well below 33)
- T2 = low single digits (no sanctions, only historical bribery)
- T3 = low single digits (no labor issues, Tier 1 country)
- All 11 red flags unfired
- Confidence grade A (abundant Tier 1-2 sources for a DAX-listed company)
- T4 should reflect manufacturing base risk (~10-15) but no incidents
- T5 should reflect low CPI inversion for Germany (~6-10) with no current allegations

**Common failure modes**:
- Overcounting the 2008 bribery scandal (fully resolved, should not inflate T5)
- Confusing Siemens Energy AG issues with Siemens AG
- Inflating T2 because OpenSanctions returns corp.public reference matches

### Vedanta Limited (AMBER, 50.4)

**What a good live run must get right**:
- Traffic light AMBER (composite in 34-66 range)
- T4 should be very high (90+) — environmental disasters are well-documented
- Red flag #3 (MDB debarment via NBIM), #5 (forced labour), #6 (environmental harm), #9 (material adverse media) must all fire
- T2 should detect NBIM exclusion (~45) but NOT conflate it with OFAC/EU sanctions
- T1_SHELL should fire (Volcan/Bermuda trust structure)
- Red flag #1 (sanctions) should NOT fire — NBIM is a conduct-based exclusion, not a sanctions listing

**Common failure modes**:
- Classifying NBIM exclusion as a sanctions hit (it's a fund exclusion, not government sanctions)
- Missing the Volcan/Bermuda trust opacity (PwC reservations are a subtle but critical finding)
- Underscoring T4 (the environmental record is extreme — red mud breach, Sterlite closure, KCM Zambia)
- Missing the hard_floor cap on T3_MITIGATING

### Severstal (RED, 68.2)

**What a good live run must get right**:
- Traffic light RED (composite 67+)
- T2 = 100 (OFAC SDN listing is binary maximum, no ambiguity)
- Red flag #1 (sanctions) must fire with OFAC SDN ID 37503
- Red flag #4 (TIP Tier 3 + high-risk commodity) must fire (Russia is Tier 3)
- Red flag #7 (CPI <30 + corruption media) must fire (Russia CPI = 22)
- Confidence grade A despite being a sanctioned Russian entity (OFAC/ECHR/ICIJ are strong Tier 1 sources)

**Common failure modes**:
- Scoring T2 below 100 (any exact SDN match is binary 100)
- Missing the ECHR Fadeyeva v. Russia ruling (key T4 evidence)
- Confusing Severstal with Severgroup, Nordgold, or other Mordashov entities
- Underscoring T5 because corruption evidence requires deep research (ICIJ Pandora Papers)

### Xinjiang Zhongtai Chemical (RED, 77.5)

**What a good live run must get right**:
- Traffic light RED (composite 67+)
- T2 = 100 (UFLPA Entity List is treated as sanctions under the framework)
- T3 = 100 (raw score exceeds 100, capped — UFLPA + ILAB + TIP Tier 3 + allegations)
- Red flags #1, #2, #4, #5, #6, #9 must all fire (6 of 11)
- T7 should be high (50+) — this entity has essentially zero international transparency
- T3_UFLPA (40 pts) AND T3_ILAB_HIT (30 pts) must both fire — double-listed on both UFLPA and DOL TVPRA

**Common failure modes**:
- Missing that both the chemical company AND the parent group are separately UFLPA-listed
- Treating UFLPA as something other than a sanctions/watchlist hit for T2 scoring
- Underscoring T3 (raw score should exceed 100 before capping)
- Missing the CSRC financial fraud (CNY 7.2B revenue inflation) which is key T5 evidence
- Underscoring T7 (zero policies, zero grievance channels, zero engagement for 3+ years)

### PT Indofood Sukses Makmur (AMBER, 51.6)

**What a good live run must get right**:
- Traffic light AMBER (composite in 34-66 range)
- T3 should be very high (90+) — palm oil forced/child labor extensively documented by DOL ILAB, RAN, and Project Multatuli
- T4 should be very high (80+) — deforestation, peatland fires, and $136M forestry fines
- Red flags #5 (forced labour), #6 (environmental harm), #9 (material adverse media) must fire
- T1_PEP_HIT (20) + T1_SHELL (25) for Anthoni Salim/First Pacific/offshore structure
- T2 should be low (~5) — no sanctions, only minor NBIM ESG exclusion context
- T3_ILAB_HIT must fire at 40 (palm oil listed for both forced AND child labor from Indonesia)

**Common failure modes**:
- Missing the First Pacific/Anthoni Salim offshore holding structure (T1_SHELL)
- Underscoring T3 by treating palm oil labor allegations as sector-generic rather than entity-specific
- Missing IndoAgri/London Stock Exchange delisting context (governance opacity signal)
- Confusing PT Indofood CBP with PT Indofood Sukses Makmur (parent vs subsidiary)

### Xingtai Judu Technology (GREEN, 28.7)

**What a good live run must get right**:
- Traffic light GREEN (composite below 33)
- T1 should be high (60+) — no BO disclosed, name-only resolution, shell indicators
- T7 should be very high (70) — zero policies, zero statements, zero grievance channels, zero audits
- Red flag #8 (beneficial ownership opacity) must fire
- T2 should be very low (~2) — clean on all sanctions lists
- T6 should be moderate-high (~46) — China country risk indices drive this

**Common failure modes**:
- Underscoring T1 by not detecting the complete opacity (no BO, no registry ID, shell indicators)
- Underscoring T7 — this is a small Chinese manufacturer with essentially zero international transparency
- Overscoring T3/T4/T5 with generic China concerns when there are no entity-specific findings
- Missing that red flag #8 should fire (no natural person BO declared for a private company)

### Nanjing Textiles I&E (AMBER, 38.1)

**What a good live run must get right**:
- Traffic light AMBER (composite in 34-66 range, close to the 34 boundary)
- T3 should be high (60) — DOL ILAB lists textiles/garments from China for forced labor, TIP Tier 3
- Red flag #4 (TIP Tier 3 + high-risk commodity) must fire
- T1 should be moderate-high (45) — PEP hit (SOE/state connections), no LEI, name-only resolution
- T5_CORRUPTION (20) should fire — CSRC penalty and Shein supply chain governance concerns
- T6 driven by China country indices (~56) — same as Xingtai Judu but with higher ILAB pair (textiles directly listed)

**Common failure modes**:
- Scoring traffic light GREEN by underestimating cumulative T3/T6 country-level risk
- Missing the CSRC penalty history (securities fraud at parent/related entity)
- Missing that textiles/garments from China are directly on DOL ILAB forced labor list (T3_ILAB_HIT = 40, T6_ILAB_PAIR = 20)
- Underscoring T7 — no international policies or statements despite being a Shein supplier

---

## Appendix: Theme Weights

For reference, these weights determine how theme scores roll up to the composite:

| Theme | Name | Weight |
|-------|------|--------|
| T1 | Identity & Ownership | 5% |
| T2 | Sanctions & Watchlists | 25% |
| T3 | Labour & Human Rights | 20% |
| T4 | Environment | 10% |
| T5 | Governance & Corruption | 15% |
| T6 | Country & Sector Context | 15% |
| T7 | Disclosure & Transparency | 10% |

Composite = SUM(Ti * Wi) for i = 1..7

## Appendix: Traffic Light Bands

| Band | Range | Label |
|------|-------|-------|
| GREEN | 0-33 | Lower risk |
| AMBER | 34-66 | Medium risk |
| RED | 67-100 | Higher risk |
