# Design Proposal: Discrete Evidence Strength Field

**Status:** Proposed (not yet implemented)
**Date:** 2026-03-22
**Source:** Codex discussion on relevancy weighting vs numeric multipliers

## Problem

Multiple findings can match the same indicator (e.g., T3_ALLEGATION), but the scoring engine treats them identically. A detailed Reuters investigation and a vague blog mention both fire the same indicator for the same points. There is no way to express which evidence is probative vs. noise.

This also affects research efficiency: agents scrape weak sources that add no scoring value, wasting external call budget.

## Rejected Approach: Numeric Relevancy Multiplier (0-1)

Adding `relevancy: float` to FindingRecord and computing `final_points = base_points * relevancy` was considered and rejected:

- **Upstream fix is better**: Wrong-entity findings should not be saved at all, not scored at 0.2
- **Double-counting**: `status` (confirmed/alleged/needs_review) and judgmental ranges already capture uncertainty
- **Calibration drift**: Point tables and traffic light bands (0-33/34-66/67-100) were designed without a multiplier — everything needs retuning
- **Fake precision**: LLMs cannot reliably distinguish 0.65 from 0.75

## Recommended Approach: Discrete `evidence_strength` Field

Add a categorical field to FindingRecord:

| Value | Meaning | Example |
|-------|---------|---------|
| `strong` | Specific details (names, dates, facilities) from authoritative source | Reuters investigation naming specific factories and enforcement dates |
| `moderate` | Clearly about the supplier, less detailed or less authoritative | News article confirming allegations without specifics |
| `weak` | Passing mention, repetitive summary, low-information repost | Blog listing 20 companies including the supplier |

Default: `moderate` (backward compatible — existing findings without the field score as they do today).

## Integration Points

### 1. Research Agent Stop Rules

Agents can stop researching an indicator once they have sufficient evidence:
- 1 `strong` finding = sufficient for most indicators
- 1 `moderate` + 1 independent corroborating source = sufficient
- `weak` findings alone are never sufficient — agent should keep searching

This reduces external call waste by preventing agents from scraping low-value sources after they already have strong evidence.

### 2. Judgmental Scoring Guidance

Update scoring prompt to instruct the LLM:
- Base point choice on the strongest available evidence
- Multiple `weak` findings do not justify a high-range score
- `strong` + `moderate` corroboration justifies upper range
- A single `weak` finding with no corroboration justifies lower range only

### 3. Report Narrative

The narrative agent can differentiate language:
- `strong`: "A Reuters investigation found..."
- `moderate`: "News reports indicate..."
- `weak`: "The company was mentioned in passing in..."

## What Does NOT Change

- Deterministic indicator scoring (fixed points, auto-fire rules)
- Point tables in risk_framework.json
- Traffic light band thresholds
- Composite score formula
- Confidence grading (still based on source count and tier distribution)

## Implementation Scope

1. Add `evidence_strength: str = "moderate"` to FindingRecord (backward compatible)
2. Update research agent prompts: tag findings with strength, stop rules
3. Update scoring prompt: use strength in judgmental decisions
4. Update narrative prompt: vary language by strength

Estimated effort: Small — field addition + prompt changes only. No scoring engine code changes needed.
