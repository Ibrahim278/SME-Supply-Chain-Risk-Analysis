# Supplier Risk Management Framework (SRMF)

## 1. Scoring Overview

Each supplier is scored **0–100** per theme (higher = riskier).
Weighted theme scores roll up into a single **Overall Risk Score**.
A **traffic light**, **confidence grade**, and **red-flag check** accompany every score.

| Overall Score | Traffic Light | Meaning     |
|---------------|---------------|-------------|
| 0–33          | 🟢 GREEN      | Lower risk  |
| 34–66         | 🟡 AMBER      | Medium risk |
| 67–100        | 🔴 RED        | Higher risk |

> **Overall Score** = Σ (theme score × weight) across T1–T7.

---

## 2. Themes & Weights

| #  | Theme                         | Weight | What It Captures |
|----|-------------------------------|--------|------------------|
| T1 | **Identity & Ownership**      | 5%     | Entity verification, beneficial ownership transparency, PEP screening, shell structures |
| T2 | **Sanctions & Watchlists**    | 25%    | OFAC, UN, EU, UK, BIS, MDB debarment, SAM exclusions; fuzzy + exact matching |
| T3 | **Labour & Human Rights**     | 20%    | DOL ILAB lists, TIP tier, UFLPA/CBP WRO, forced/child labour allegations, grievance channels, modern slavery statements |
| T4 | **Environment**               | 10%    | Sector base risk, environmental permits, incidents, EPI overlay |
| T5 | **Governance & Corruption**   | 15%    | CPI, WGI Rule-of-Law, corruption allegations, adverse media |
| T6 | **Country & Sector Context**  | 15%    | CPI country context, DOL commodity-country risk, ITUC rights index, Global Slavery Index, WB child labor rate |
| T7 | **Disclosure & Transparency** | 10%    | Policy presence, supplier code, grievance mechanism, modern slavery statement, audit/certification history |

---

## 3. Theme Scoring Rules (Point-Based)

Each theme starts at **0** and adds points for risk indicators found. Scores are capped at 100.

### T1 — Identity & Ownership

| Indicator                                    | Points |
|----------------------------------------------|--------|
| Entity not found in national registry        | +25    |
| Beneficial owner(s) not disclosed            | +30    |
| PEP hit on owner/director                    | +20    |
| INTERPOL Red Notice on owner/director        | +30    |
| Nominee/shell structure detected             | +25    |
| Missing LEI where one is expected            | +15    |
| No registry ID found (name-only resolution)  | +10    |
| All clear (registered, BO disclosed, no PEPs)| 0–10   |

**Data sources:** GLEIF LEI (+ Level 2 ownership), country registries (Companies House, Recherche Entreprises, etc.), OpenCorporates, Yente PEP datasets, INTERPOL Red Notices (via Yente + web scrape fallback), web evidence (Research agent).

### T2 — Sanctions & Watchlists

| Indicator                                    | Points |
|----------------------------------------------|--------|
| Exact match on any sanctions list (OFAC, UN, EU, UK) | +100 |
| Fuzzy/high-confidence match (score ≥ 80)     | +30    |
| Match on BIS denied-persons / entity list    | +30    |
| MDB debarment (World Bank, ADB, etc.)        | +30    |
| Fuzzy/partial name match (needs review)      | +10    |
| Parent or related entity sanctioned          | +15    |
| All lists clear                              | 0–5    |

**Data sources:** Yente (OpenSanctions), OFAC SDN XML, UN SC XML, EU Sanctions XML, UK Sanctions XML, World Bank debarred firms list, INTERPOL Red Notices.

### T3 — Labour & Human Rights

| Indicator                                    | Points  |
|----------------------------------------------|---------|
| UFLPA Entity List or CBP WRO link           | +40     |
| DOL ILAB country+goods hit                   | +20–40  |
| TIP tier (graduated: T1=0, T2=5, T2WL=10, T3=20, Special=25) | +0–25 |
| Credible forced/child labour allegation (≤24m)| +30–50 |
| Has policy + supplier code + grievance channel| −5 to −15 |
| None of the above                            | 0–10    |

> Mitigating credits (policies, codes) are **capped** so they never reduce the score below the base risk from hard indicators.

**Data sources:** DOL ILAB (JSON), UFLPA entity list, UK/AU/CA Due Diligence Registries, TIP Report tiers, web evidence (Research agent).

### T4 — Environment

| Indicator                                    | Points |
|----------------------------------------------|--------|
| High-risk sector base (textiles, mining, ag) | +10–25 |
| Credible environmental incident (≤24m)       | +25–50 |
| Environmental permits unverified             | +10    |
| Low EPI score for operating region           | +5–15  |
| Clean record + permits on file               | 0–10   |

**Data sources:** Environmental Performance Index (EPI), sector plugins, web evidence (Research agent).

### T5 — Governance & Corruption

| Indicator                                    | Points |
|----------------------------------------------|--------|
| CPI inversion (100 − CPI)                   | +0–25  |
| WGI governance composite (avg of 6 indicators) | +0–10 |
| Corruption allegation / adverse media (≤36m) | +20–40 |
| No adverse findings                          | 0–5    |

**Data sources:** Transparency International CPI, World Bank WGI (6 indicators averaged as governance composite), web evidence (Research agent — adverse media).

### T6 — Country & Sector Context

| Indicator                                    | Points |
|----------------------------------------------|--------|
| CPI country corruption context (CPI only)    | +0–20  |
| DOL commodity-country risk pairing           | +0–20  |
| ITUC rights index ≥ 4                        | +10–20 |
| GSI high modern-slavery prevalence           | +10–20 |
| WB child labor rate                          | +0–10  |
| Low contextual risk                          | 0–5    |

**Data sources:** Transparency International CPI, World Bank child labour %, DOL ILAB, ITUC Global Rights Index, Global Slavery Index.

### T7 — Disclosure & Transparency

| Indicator                                    | Points |
|----------------------------------------------|--------|
| No public policy or supplier code            | +20    |
| No modern slavery / due-diligence statement  | +15    |
| No grievance mechanism evidence              | +15    |
| No audit / certification history             | +10    |
| Expected sector certifications absent        | +10–20 |
| Full disclosure suite present                | 0–10   |

> T7 scores *absence* of disclosure as risk, keeping the 0–100 direction consistent with all other themes.

**Data sources:** Web evidence (Research agent), sector plugins (BGMEA, GOTS, OEKO-TEX, RSC, etc.), UK/AU/CA Due Diligence Registries, company websites.

---

## 4. Confidence Grade

Confidence reflects how much you can trust the score based on source coverage.

| Grade | Criteria |
|-------|----------|
| **A** | ≥ 3 Tier 1–2 sources, 6+ total sources, data ≤ 12 months old |
| **B** | 3–5 sources or some gaps/older data; no major contradictions |
| **C** | < 3 sources, data > 24 months old, or contradictory information |

### Source Trust Tiers

Not all data is equal. Each source has a trust tier that affects confidence grading and scoring weight.

| Tier | Trust Level | Sources | Scoring Impact |
|------|------------|---------|---------------|
| **1 — Authoritative** | Full | GLEIF, OFAC/UN/EU/UK XMLs, Companies House API, Recherche Entreprises (FR) | Used at face value |
| **2 — Curated** | High | Yente/OpenSanctions, World Bank ESG, DOL ILAB, CPI, EPI | Used at face value |
| **3 — Structured Web** | Medium | Scraped official registries, Modern Slavery Registries | Trusted but flagged if sole source |
| **4 — Unstructured Web** | Low | BrightData web search results from unknown domains, general web scrapes | Flagged as **unverified**; should not be sole basis for a high score |

**Rules:**
- Confidence grade **A** requires at least 3 Tier 1–2 sources
- A theme scored **only** from Tier 4 data is capped at a preliminary score and flagged for verification
- Identified persons (BOs) from Tier 4 sources are tagged `verified: false` — screening hits are scored at **0.5x** (`entity_multiplier`) and flagged for verification in the report
- The report must show source tier alongside each finding for transparency
- **Web evidence tiering**: The Research agent discovers evidence via BrightData (web search/scrape), but the source tier is assigned based on the **actual source domain**, not the retrieval method. An EPA enforcement action found via web search is tier 2. See `srmf/conf/source_catalog.json` → `domain_trust` for domain-to-tier mapping.
---

## 5. Red-Flag Triggers (Immediate EDD)

If **any** of the following are found, the report must display an **"EDD Recommended"** banner regardless of the numeric score, along with a **"What to Verify"** checklist.

| #  | Trigger |
|----|---------|
| 1  | Sanctions or watchlist hit (entity, owner, or director) |
| 2  | Direct link to UFLPA Entity List or CBP WRO commodity path |
| 3  | Inclusion on any MDB debarment list |
| 4  | TIP Tier-3 or Special Case country **and** high-risk commodity pairing |
| 5  | Credible forced-labour or child-labour allegation (recent, reputable) |
| 6  | Major environmental harm (deaths, serious contamination) |
| 7  | Very low CPI (< 30) combined with corruption/bribery adverse media |
| 8  | Beneficial-ownership opacity where a natural person should be declared |
| 9  | Material adverse media: deaths, serious injuries, bribery (recent) |
| 10 | Refusal or failure to respond to follow-up due-diligence requests *(manual trigger — not automated; set via analyst input)* |
| 11 | INTERPOL Red Notice on owner, director, or beneficial owner |

---

## 6. Sector Plugins (Additive)

Sector-specific plugins add additional scoring signals to T3, T4, and T7.

| Sector        | Additional Sources |
|---------------|-------------------|
| `apparel`     | BGMEA, BKMEA, RSC, International Accord, GOTS, OEKO-TEX |
| `pharma`      | FDA Warning Letters, WHO prequalification, EMA |
| `food`        | FDA import alerts, EU RASFF |
| `electronics` | RBA, conflict minerals (SEC filings) |
| `mining`      | EU conflict minerals regulation, EITI |
| `construction`| World Bank debarment, national debarment lists |
| `generic`     | Core sources only (default) |

Plugin findings feed into the relevant theme scores — e.g., missing BGMEA membership for a Bangladesh apparel supplier adds points to T7 (Disclosure).

---

## 7. Data Sources Summary

### Structured APIs (always queried)

| Source | What We Extract |
|--------|----------------|
| **GLEIF** | LEI, legal name, address, status, parent/child ownership |
| **Yente** (OpenSanctions) | Sanctions/PEP matches with score, source list, match quality |
| **World Bank ESG** | WGI (6 governance indicators), child labour % |
| **CPI** (Transparency International) | Corruption Perceptions Index score per country (0–100) |
| **OpenCorporates** | Company name, company number, jurisdiction (140+ jurisdictions) |

### Downloaded Files (on-disk; refreshed via separate data-refresh command)

| Source | Format |
|--------|--------|
| **DOL ILAB Forced Labor List** | JSON (pre-extracted from XLSX) |
| **OFAC SDN** | XML |
| **UN SC Sanctions** | XML |
| **EU Sanctions** | XML |
| **UK Sanctions** | XML |
| **World Bank Debarred Firms** | Via Yente (`worldbank_debarred` dataset) |
| **US CBP UFLPA Entity List** | Via Yente (`us_dhs_uflpa` dataset) |

### Additional Indices & Watchlists

| Source | Feeds Into |
|--------|-----------|
| **CPI** (Transparency International) | T5, T6 |
| **EPI** (Environmental Performance Index) | T4 |
| **INTERPOL Red Notices** (via Yente + web scrape) | T1, T2 |
| **ITUC Global Rights Index** | T6 |
| **Global Slavery Index** | T6 |

### Web Enrichment (gap filler)

| Use Case | When Triggered |
|----------|----------------|
| Scrape non-API registries | Country has no free API |
| Scrape certification databases | Sector plugin needs it |
| Scrape Modern Slavery Registries | UK/AU statement checks |
| Web search enrichment | Structured sources returned thin data |

---

## 8. Entity Resolution Strategy

Layered resolution (no universal supplier ID exists):

1. **GLEIF LEI** — search by name + country → canonical ID + ownership tree
2. **Yente** — fuzzy match → sanctions/PEP hits + entity deduplication
3. **Registry ID** — country-specific APIs or web scrape of registry portal
4. **Web search** — fallback: `"{supplier name}" {country} company registration`
5. **Composite key** — normalized (name + country) as final fallback; flagged "low confidence"

| Resolution Depth | Confidence |
|-------------------|-----------|
| LEI found         | **High**  |
| Registry ID only  | **Medium** |
| Name-only match   | **Low**   |

---

## 9. Monitoring & Change Detection

Previously profiled suppliers are re-scanned periodically. Alerts fire when:

| Change Type | Trigger |
|-------------|---------|
| Score shift | Any theme score changes by > 10 points |
| New sanctions match | Match not present in previous scan |
| Media spike | Article count > 3× previous scan |
| Ownership change | Parent entity changed in GLEIF |
| Certification lost | Previously found certification no longer detected |
| Entity status change | GLEIF status changed from ACTIVE |

---

## 10. Report Template

```
SUPPLIER RISK REPORT
====================================================
Supplier:    [Name]
Location:    [City, Country]
Sector:      [Industry / HS code / Service]
Date:        [Assessment date]
Analyst:     [Name / System]

----------------------------------------------------
OVERALL: [SCORE]/100  [🟢/🟡/🔴]  Confidence: [A/B/C]
----------------------------------------------------

THEME SCORES
  T1  Identity & Ownership      [score]/100  [light]
  T2  Sanctions & Watchlists    [score]/100  [light]
  T3  Labour & Human Rights     [score]/100  [light]
  T4  Environment               [score]/100  [light]
  T5  Governance & Corruption   [score]/100  [light]
  T6  Country & Sector Context  [score]/100  [light]
  T7  Disclosure & Transparency [score]/100  [light]

RED FLAGS / EDD
  [ ] EDD Recommended?  YES / NO
  If YES — What to verify:
    •  [item 1]
    •  [item 2]

RISK NARRATIVE
  [LLM-generated summary of key findings, context,
   and recommended actions]

KEY GAPS & NEXT STEPS
  1. [gap or open item]
  2. [gap or open item]

CHANGE ALERTS (vs previous scan)
  • [alert if applicable, or "First scan — no comparison"]

SOURCES ([count] sources; oldest: [date])
  • [source 1]
  • [source 2]
====================================================
```

---

## 11. Design Principles

1. **Transparent** — every point added or subtracted is traceable to a named indicator.
2. **Explainable** — the report is readable by non-specialists.
3. **Conservative** — disclosure credits are capped so policies can't "wash" hard evidence.
4. **Actionable** — red-flag triggers produce a concrete verification checklist, not just a score.
5. **Consistent** — all themes use the same 0–100 direction (higher = riskier) and the same traffic-light bands.
6. **Extensible** — sector plugins add domain-specific signals without changing the core framework.
