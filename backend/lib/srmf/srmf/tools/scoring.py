from __future__ import annotations

import logging
from typing import Any

from srmf.interfaces import AssessmentStore
from srmf.snapshots import AssessmentConfigSnapshot
from srmf.models import ScoringOutcome
from srmf.tools.base import ToolBase, ToolResult

logger = logging.getLogger(__name__)
from srmf.tools.models import (
    ApplyJudgmentOverridesData,
    ApplyJudgmentOverridesInput,
    AssessConfidenceData,
    AssessConfidenceInput,
    CalculateThemeScoreData,
    CalculateThemeScoreInput,
    CheckRedFlagsData,
    CheckRedFlagsInput,
    FindingRecord,
    GetScoresData,
    GetScoresInput,
    GetScoringRulesData,
    GetScoringRulesInput,
    IndicatorFired,
    JudgementalIndicator,
    RedFlag,
    RedFlagSource,
    SaveScoringOutcomeData,
    SaveScoringOutcomeInput,
    ScoreAllThemesData,
    ScoreAllThemesInput,
    ThemeScoreResult,
)

# Suffixes that identify clear/low-risk indicators
_CLEAR_SUFFIXES = ("_CLEAR", "_LOW_RISK", "_FULL_DISCLOSURE")


def _is_clear_indicator(indicator_id: str) -> bool:
    return any(indicator_id.endswith(suffix) for suffix in _CLEAR_SUFFIXES)


class GetScoringRulesTool(ToolBase[GetScoringRulesInput, GetScoringRulesData]):
    input_model = GetScoringRulesInput
    source_id = "risk_framework"
    name = "get_scoring_rules"
    description = "Get scoring rules (indicators, weights) for a theme from risk_framework.json."

    def __init__(self, config: AssessmentConfigSnapshot) -> None:
        self._config = config

    async def run(self, inp: GetScoringRulesInput) -> ToolResult[GetScoringRulesData]:
        rf = self._config.risk_framework
        if inp.theme_id not in rf.theme_ids():
            return self.failure(f"Unknown theme: {inp.theme_id}")
        return self.success(GetScoringRulesData(
            theme_id=inp.theme_id,
            theme_name=rf.theme_name(inp.theme_id),
            weight=rf.theme_weight(inp.theme_id),
            indicators=rf.indicators_for_theme(inp.theme_id),
        ))


class CalculateThemeScoreTool(ToolBase[CalculateThemeScoreInput, CalculateThemeScoreData]):
    input_model = CalculateThemeScoreInput
    source_id = "scoring_engine"
    name = "calculate_theme_score"
    description = (
        "Calculate the score for a single theme. Returns judgemental indicators "
        "for the LLM to decide."
    )

    def __init__(self, config: AssessmentConfigSnapshot, store: AssessmentStore) -> None:
        self._config = config
        self._store = store
        self._resolved: dict[str, CalculateThemeScoreData] = {}

    async def run(self, inp: CalculateThemeScoreInput) -> ToolResult[CalculateThemeScoreData]:
        # Return cached result if theme was fully resolved and no new overrides
        if inp.theme_id in self._resolved and not inp.judgement_overrides:
            return self.success(self._resolved[inp.theme_id])

        rf = self._config.risk_framework
        catalog = self._config.source_catalog

        if inp.theme_id not in rf.theme_ids():
            return self.failure(f"Unknown theme: {inp.theme_id}")

        # Parse findings
        findings: list[FindingRecord] = []
        for f_dict in inp.findings:
            findings.append(FindingRecord.model_validate(f_dict))

        indicators = rf.indicators_for_theme(inp.theme_id)
        data_sources = rf.theme_data_sources(inp.theme_id)

        # Build indicator_id -> list of matching findings
        indicator_findings: dict[str, list[FindingRecord]] = {}
        for indicator in indicators:
            ind_id = indicator["id"]
            indicator_findings[ind_id] = [
                f for f in findings if ind_id in f.indicator_ids
            ]

        # Check if any evidence exists for the theme (for clear gating + research gaps)
        has_any_findings = len(findings) > 0
        has_evidence_from_sources = any(
            f.source_id in data_sources for f in findings
        )

        # Track fired indicators and judgemental indicators
        fired: list[IndicatorFired] = []
        needs_judgment: list[JudgementalIndicator] = []
        research_gaps: list[str] = []

        # First pass: score non-clear indicators
        non_clear_fired_ids: set[str] = set()

        for indicator in indicators:
            ind_id = indicator["id"]
            scoring = indicator["scoring"]
            scoring_type = scoring["type"]
            evaluation = indicator["evaluation"]

            if _is_clear_indicator(ind_id):
                continue  # Handle clear indicators after

            matched = indicator_findings.get(ind_id, [])
            if not matched:
                continue

            # Filter findings for scoring
            # Negative findings fire absence-based indicators (T1_NO_LEI, T1_NO_REGISTRY, T7_NO_*)
            # but NOT positive-risk indicators (T2_EXACT_MATCH, T5_CORRUPTION, etc.)
            is_absence_indicator = any(
                ind_id.startswith(prefix) for prefix in ("T1_NO_", "T7_NO_")
            )
            if is_absence_indicator:
                scorable = [f for f in matched if f.status in ("confirmed", "alleged", "negative")]
            else:
                scorable = [f for f in matched if f.status in ("confirmed", "alleged")]
            needs_review_findings = [f for f in matched if f.status == "needs_review"]

            # If all findings are negative, skip scoring but evidence counts
            if not scorable and not needs_review_findings:
                continue

            # If only needs_review findings exist (no confirmed/alleged),
            # push to judgment — unless an override already exists (from
            # apply_judgment_overrides re-running this calculation).
            if needs_review_findings and not scorable:
                override = inp.judgement_overrides.get(ind_id)
                if override:
                    # Override exists: apply it instead of re-pushing to judgment.
                    pts = float(override["points"])
                    reasoning = override.get("reasoning", "")
                    scoring_type = scoring.get("type", "fixed")
                    if scoring_type == "fixed":
                        cap = scoring.get("points", 0)
                    else:
                        cap = max(scoring.get("points_range", [0, 0]))
                    pts = max(0.0, min(pts, float(cap)))
                    if pts > 0:
                        fired.append(IndicatorFired(
                            id=ind_id,
                            points=pts,
                            evaluation="judgemental",
                            description=indicator["description"],
                            reasoning=reasoning,
                        ))
                        non_clear_fired_ids.add(ind_id)
                    continue

                scoring_type = scoring.get("type", "fixed")
                if scoring_type == "fixed":
                    fixed_pts = scoring.get("points", 0)
                    points_range = [0, fixed_pts]
                else:
                    points_range = scoring.get("points_range", [0, 0])
                needs_judgment.append(JudgementalIndicator(
                    id=ind_id,
                    description=indicator["description"],
                    points_range=points_range if isinstance(points_range, list) else [points_range, points_range],
                    relevant_findings=[f.summary for f in matched],
                    scoring_guidance=indicator.get("scoring_guidance", ""),
                ))
                continue

            # Judgemental indicator handling
            if evaluation == "judgemental":
                # Check if override provided
                override = inp.judgement_overrides.get(ind_id)
                if override:
                    pts = float(override["points"])
                    reasoning = override.get("reasoning", "")
                    # LLM says "does not fire" — respect the judgment
                    if pts == 0:
                        continue
                    # Clamp to configured bounds
                    scoring_type = scoring.get("type", "fixed")
                    if scoring_type == "fixed":
                        allowed = scoring.get("points", 0)
                        if pts != allowed:
                            logger.warning("Override %s: clamped %.1f to fixed %d", ind_id, pts, allowed)
                            pts = allowed
                    else:
                        lo, hi = scoring.get("points_range", [0, 0])
                        if pts < lo or pts > hi:
                            logger.warning("Override %s: clamped %.1f to [%d, %d]", ind_id, pts, lo, hi)
                            pts = max(lo, min(hi, pts))
                    # Apply tier 4 multiplier to override too
                    best_finding = _best_finding(scorable) if scorable else None
                    if best_finding and best_finding.source_tier == 4:
                        pts = round(pts * catalog.entity_multiplier(4))
                    fired.append(IndicatorFired(
                        id=ind_id,
                        points=pts,
                        evaluation="judgemental",
                        description=indicator["description"],
                        reasoning=reasoning,
                    ))
                    non_clear_fired_ids.add(ind_id)
                else:
                    # Defer to needs_judgment
                    scoring_type = scoring.get("type", "fixed")
                    if scoring_type == "fixed":
                        fixed_pts = scoring.get("points", 0)
                        points_range = [0, fixed_pts]
                    else:
                        points_range = scoring.get("points_range", [0, 0])
                    needs_judgment.append(JudgementalIndicator(
                        id=ind_id,
                        description=indicator["description"],
                        points_range=points_range if isinstance(points_range, list) else [points_range, points_range],
                        relevant_findings=[f.summary for f in matched],
                        scoring_guidance=indicator.get("scoring_guidance", ""),
                    ))
                continue

            # Deterministic scoring
            # Dedup: keep best finding (lowest tier, highest confidence)
            best = _best_finding(scorable)
            if best is None:
                continue

            points = _score_deterministic(scoring_type, scoring, indicator, best, rf)

            # Apply tier 4 multiplier
            if best.source_tier == 4:
                points = round(points * catalog.entity_multiplier(4))

            fired.append(IndicatorFired(
                id=ind_id,
                points=points,
                evaluation="deterministic",
                description=indicator["description"],
            ))
            non_clear_fired_ids.add(ind_id)

        # Second pass: handle clear indicators
        for indicator in indicators:
            ind_id = indicator["id"]
            if not _is_clear_indicator(ind_id):
                continue

            scoring = indicator["scoring"]

            # Gate 1: evidence exists from relevant data sources
            if not has_evidence_from_sources:
                continue

            # Gate 2: no higher-risk (non-clear) indicator fired
            if non_clear_fired_ids:
                continue

            # Clear indicator fires -- range type gives low points
            scoring_type = scoring["type"]
            if scoring_type == "range":
                # Clear means low risk -> minimum points
                range_min = scoring["points_range"][0]
                points = range_min
            elif scoring_type == "fixed":
                points = scoring["points"]
            else:
                points = 0

            fired.append(IndicatorFired(
                id=ind_id,
                points=points,
                evaluation="deterministic",
                description=indicator["description"],
            ))

        # Compute total score
        total = sum(i.points for i in fired)

        # Apply mitigating cap if applicable
        if rf.has_mitigating_cap(inp.theme_id) and fired:
            non_mitigating_sum = sum(
                i.points for i in fired
                if not rf.is_mitigating(i.id)
            )
            mitigating_sum = sum(
                i.points for i in fired
                if rf.is_mitigating(i.id)
            )
            raw_total = non_mitigating_sum + mitigating_sum
            total = max(0, raw_total)

        # Cap and floor
        total = max(rf.score_floor, min(rf.score_cap, total))

        # Traffic light
        traffic_light = rf.traffic_light(total)

        # Research gaps
        if not has_any_findings:
            research_gaps.append(inp.theme_id)

        result = CalculateThemeScoreData(
            score=total,
            indicators_fired=fired,
            needs_judgment=needs_judgment,
            traffic_light=traffic_light,
            research_gaps=research_gaps,
        )
        # Cache fully resolved themes to prevent regression on re-calls
        if not needs_judgment:
            self._resolved[inp.theme_id] = result
        return self.success(result)


def _best_finding(findings: list[FindingRecord]) -> FindingRecord | None:
    """Select best finding: primary sort by lowest source_tier, tiebreak highest confidence."""
    if not findings:
        return None
    return min(findings, key=lambda f: (f.source_tier, -f.confidence))


def _score_deterministic(
    scoring_type: str,
    scoring: dict,
    indicator: dict,
    finding: FindingRecord,
    rf,
) -> float:
    """Score a deterministic indicator based on type dispatch."""
    if scoring_type == "fixed":
        return scoring["points"]

    elif scoring_type == "ordinal":
        raw_data_key = indicator.get("raw_data_key", "")
        raw_value = finding.raw_data.get(raw_data_key, "")
        ordinal_map = scoring.get("ordinal_map", {})
        return ordinal_map.get(str(raw_value), 0)

    elif scoring_type == "range":
        return _score_range(scoring, indicator, finding, rf)

    elif scoring_type == "continuous":
        return _score_continuous(scoring, indicator, finding)

    return 0


def _safe_float(value: Any) -> float | None:
    """Convert a value to float, returning None for non-numeric strings."""
    try:
        return float(value)
    except (ValueError, TypeError):
        return None


def _score_range(
    scoring: dict,
    indicator: dict,
    finding: FindingRecord,
    rf,
) -> float:
    """Score a range-type deterministic indicator with normalization."""
    raw_data_key = indicator.get("raw_data_key", "")
    raw_value = finding.raw_data.get(raw_data_key)
    if raw_value is None:
        return 0

    raw_value = _safe_float(raw_value)
    if raw_value is None:
        return 0
    range_min, range_max = scoring["points_range"]

    # Get scale from interpretation_rules
    interp_key = indicator.get("interpretation_key", "")
    if not interp_key:
        return 0

    interp = rf.interpretation(interp_key)
    scale = interp.get("scale")
    if not scale:
        return 0

    scale_min, scale_max = scale

    # Infer normalization direction from thresholds
    thresholds = interp.get("thresholds", {})
    descending = _thresholds_descending(thresholds)

    if descending:
        # Higher raw value = better = invert
        risk_position = (scale_max - raw_value) / (scale_max - scale_min)
    else:
        # Higher raw value = worse = direct
        risk_position = (raw_value - scale_min) / (scale_max - scale_min)

    # Clamp
    risk_position = max(0.0, min(1.0, risk_position))

    points = round(range_min + (risk_position * (range_max - range_min)))
    points = max(range_min, min(range_max, points))

    return points


def _score_continuous(
    scoring: dict,
    indicator: dict,
    finding: FindingRecord,
) -> float:
    """Score a continuous-type indicator with linear interpolation."""
    raw_data_key = indicator.get("raw_data_key", "")
    raw_value = finding.raw_data.get(raw_data_key)
    if raw_value is None:
        return 0

    raw_value = _safe_float(raw_value)
    if raw_value is None:
        return 0
    scale_min, scale_max = scoring["scale"]
    range_min, range_max = scoring["points_range"]
    direction = scoring.get("direction", "higher_worse")

    if direction == "higher_worse":
        risk_position = (raw_value - scale_min) / (scale_max - scale_min)
    else:
        risk_position = (scale_max - raw_value) / (scale_max - scale_min)

    risk_position = max(0.0, min(1.0, risk_position))
    points = round(range_min + (risk_position * (range_max - range_min)))
    points = max(range_min, min(range_max, points))

    return points


def _thresholds_descending(thresholds: dict) -> bool:
    """Check if thresholds are numerically descending (higher raw = better)."""
    if not thresholds:
        return False
    # Extract only numeric values
    numeric_vals = []
    for v in thresholds.values():
        if isinstance(v, (int, float)):
            numeric_vals.append(v)
    if len(numeric_vals) < 2:
        return False
    # Check if first numeric > last numeric (descending order = higher raw is better)
    return numeric_vals[0] > numeric_vals[-1]


class AssessConfidenceTool(ToolBase[AssessConfidenceInput, AssessConfidenceData]):
    input_model = AssessConfidenceInput
    source_id = "confidence"
    name = "assess_confidence"
    description = "Assess confidence grade (A/B/C) based on source count and tier distribution."

    def __init__(self, config: AssessmentConfigSnapshot, store: AssessmentStore) -> None:
        self._config = config
        self._store = store

    async def run(self, inp: AssessConfidenceInput) -> ToolResult[AssessConfidenceData]:
        catalog = self._config.source_catalog

        # 1. Read all findings from store
        all_findings = await self._store.fetch_all("findings")

        # 2. Count unique usable sources
        #    API/curated: (source_id, "") -- same source_id counts once
        #    Web: (source_id, source_domain) -- different domains count separately
        source_set: set[tuple[str, str]] = set()
        for f in all_findings.values():
            src_type = f.get("source_type", "")
            src_id = f.get("source_id", "")
            src_domain = f.get("source_domain") or ""
            if src_type in ("web_search", "web_scrape"):
                source_set.add((src_id, src_domain))
            else:
                source_set.add((src_id, ""))

        total = len(source_set)

        # 3. Count tier 1-2 sources
        tier1_2 = 0
        for src_id, domain in source_set:
            tier = catalog.source_tier(src_id)
            if tier is None and domain:
                tier = catalog.domain_tier(domain)
            if tier is not None and tier <= 2:
                tier1_2 += 1

        # 4. Determine base grade
        if total >= 6 and tier1_2 >= 3:
            grade = "A"
        elif total >= 3:
            grade = "B"
        else:
            grade = "C"

        # 5. Apply floor overrides (can only LOWER)
        floor_explanation = ""
        if total < 6 and grade == "A":
            grade = "B"
            floor_explanation = " Floor applied: <6 sources, capped at B."
        if total < 3:
            grade = "C"
            if not floor_explanation:
                floor_explanation = " Floor applied: <3 sources, forced C."

        failed_explanation = ""
        for src_id in inp.failed_sources:
            src_tier = catalog.source_tier(src_id)
            if src_tier == 1:
                grade = "C"
                failed_explanation = f" Failed tier 1 source: {src_id}; forced C."
                break

        if inp.failed_sources and not failed_explanation:
            failed_explanation = f" Failed sources: {', '.join(inp.failed_sources)}."

        # 6. Build reasoning string
        reasoning = (
            f"Grade {grade}: {total} sources ({tier1_2} tier 1-2)."
            f"{floor_explanation}{failed_explanation}"
        )

        return self.success(AssessConfidenceData(
            grade=grade,
            total_sources=total,
            tier1_2_sources=tier1_2,
            failed_sources=inp.failed_sources,
            reasoning=reasoning,
        ))


def _extract_red_flag_sources(
    all_findings: dict[str, Any], indicator_ids: set[str],
) -> list[RedFlagSource]:
    """Find findings whose indicator_ids overlap with the given set."""
    sources: list[RedFlagSource] = []
    seen: set[str] = set()
    for f in all_findings.values():
        if not isinstance(f, dict):
            continue
        f_indicators = set(f.get("indicator_ids", []))
        if f_indicators & indicator_ids:
            fid = f.get("finding_id", "")
            if fid in seen:
                continue
            seen.add(fid)
            sources.append(RedFlagSource(
                finding_id=fid,
                source_id=f.get("source_id", ""),
                source_url=f.get("source_url"),
            ))
    return sources


def _extract_red_flag_sources_by_theme(
    all_findings: dict[str, Any], themes: set[str],
) -> list[RedFlagSource]:
    """Find findings whose theme_tags overlap with the given themes."""
    sources: list[RedFlagSource] = []
    seen: set[str] = set()
    for f in all_findings.values():
        if not isinstance(f, dict):
            continue
        f_themes = set(f.get("theme_tags", []))
        if f_themes & themes:
            fid = f.get("finding_id", "")
            if fid in seen:
                continue
            seen.add(fid)
            sources.append(RedFlagSource(
                finding_id=fid,
                source_id=f.get("source_id", ""),
                source_url=f.get("source_url"),
            ))
    return sources


class CheckRedFlagsTool(ToolBase[CheckRedFlagsInput, CheckRedFlagsData]):
    input_model = CheckRedFlagsInput
    source_id = "red_flags"
    name = "check_red_flags"
    description = "Evaluate all 11 red flag triggers against findings and entity profile."

    def __init__(self, config: AssessmentConfigSnapshot, store: AssessmentStore) -> None:
        self._config = config
        self._store = store

    async def run(self, inp: CheckRedFlagsInput) -> ToolResult[CheckRedFlagsData]:
        rf = self._config.risk_framework
        all_findings = await self._store.fetch_all("findings")

        triggers = rf.red_flag_triggers()

        # Build flat set of all indicators that fired across all themes.
        # Read from store (authoritative) and merge with any agent-provided values.
        fired_set: set[str] = set()
        for theme_id in rf.theme_ids():
            stored = await self._store.fetch("computed_indicators", theme_id)
            if stored:
                for ind in stored:
                    if isinstance(ind, str):
                        fired_set.add(ind)
                    elif isinstance(ind, dict):
                        fired_set.add(ind.get("id") or ind.get("indicator_id", ""))
        # Also accept agent-provided indicators (backward compat)
        for inds in inp.indicators_fired.values():
            for ind in inds:
                if isinstance(ind, str):
                    fired_set.add(ind)
                elif isinstance(ind, dict):
                    fired_set.add(ind.get("id") or ind.get("indicator_id", ""))

        red_flags: list[RedFlag] = []
        needs_judgment: list[dict] = []
        missing_fields: dict[int, list[str]] = {}

        for trigger in triggers:
            trigger_id = trigger["id"]
            evaluation = trigger.get("evaluation", "judgemental")

            # Skip manual triggers
            if evaluation == "manual":
                continue

            # Check for judgement override
            override = inp.judgement_overrides.get(trigger_id)

            if evaluation == "deterministic":
                indicator_ids = trigger.get("indicator_ids", [])
                matched_ids = [iid for iid in indicator_ids if iid in fired_set]

                # If override dismisses it, skip
                if override and not override.get("triggered", True):
                    continue

                if matched_ids:
                    # Find findings that fired these indicators
                    matched_set = set(matched_ids)
                    rf_sources = _extract_red_flag_sources(all_findings, matched_set)
                    red_flags.append(RedFlag(
                        id=trigger_id,
                        trigger=trigger["trigger"],
                        themes=trigger.get("themes", []),
                        evidence=trigger["trigger"],
                        sources=rf_sources,
                    ))

            elif evaluation == "judgemental":
                if override:
                    if override.get("triggered", False):
                        evidence = (override.get("evidence") or "").strip()
                        reasoning = (override.get("reasoning") or "").strip()
                        missing = []
                        if not evidence:
                            missing.append("evidence")
                        if not reasoning:
                            missing.append("reasoning")
                        if missing:
                            missing_fields[trigger_id] = missing
                            continue
                        # Agent confirmed -- add to red_flags with LLM evidence + reasoning
                        # Extract sources from findings in trigger's themes
                        trigger_themes = set(trigger.get("themes", []))
                        rf_sources = _extract_red_flag_sources_by_theme(all_findings, trigger_themes)
                        red_flags.append(RedFlag(
                            id=trigger_id,
                            trigger=trigger["trigger"],
                            themes=trigger.get("themes", []),
                            evidence=evidence,
                            reasoning=reasoning,
                            sources=rf_sources,
                        ))
                    # else: agent dismissed -- skip entirely
                else:
                    # Pass 1: collect relevant findings from trigger's themes
                    trigger_themes = set(trigger.get("themes", []))
                    relevant_findings: list[dict] = []
                    for f in all_findings.values():
                        f_themes = set(f.get("theme_tags", []))
                        if f_themes & trigger_themes:
                            relevant_findings.append({
                                "finding_id": f.get("finding_id", ""),
                                "summary": f.get("summary", ""),
                                "source_id": f.get("source_id", ""),
                                "source_tier": f.get("source_tier", 4),
                            })

                    if relevant_findings:
                        needs_judgment.append({
                            "id": trigger_id,
                            "trigger": trigger["trigger"],
                            "themes": trigger.get("themes", []),
                            "relevant_findings": relevant_findings,
                        })

        if missing_fields:
            parts = []
            for tid, fields in missing_fields.items():
                parts.append(f"#{tid} missing {', '.join(fields)}")
            return self.failure(
                f"Red flag override(s) {'; '.join(parts)}. "
                f"Re-call with both 'evidence' (factual basis — what happened, with dates, "
                f"names, and sources; no internal indicator IDs) and 'reasoning' (why this "
                f"evidence meets the trigger criteria) for each triggered flag."
            )

        return self.success(CheckRedFlagsData(
            red_flags=red_flags,
            total_triggered=len(red_flags),
            needs_judgment=needs_judgment,
        ))


class SaveScoringOutcomeTool(ToolBase[SaveScoringOutcomeInput, SaveScoringOutcomeData]):
    input_model = SaveScoringOutcomeInput
    source_id = "store"
    name = "save_scoring_outcome"
    description = (
        "Persist theme scores, composite score, confidence grade, and red flags. "
        "Fired indicators are read automatically from the scoring store — do NOT pass them."
    )

    def __init__(self, config: AssessmentConfigSnapshot, store: AssessmentStore) -> None:
        self._config = config
        self._store = store

    async def run(self, inp: SaveScoringOutcomeInput) -> ToolResult[SaveScoringOutcomeData]:
        rf = self._config.risk_framework

        # Reject incomplete theme sets — all themes must be provided
        expected = set(rf.theme_ids())
        provided = set(inp.theme_scores.keys())
        missing = expected - provided
        if missing:
            return self.failure(
                f"theme_scores is missing themes: {', '.join(sorted(missing))}. "
                f"You must provide scores for all {len(expected)} themes "
                f"({', '.join(sorted(expected))}). Use the scores from "
                f"score_all_themes for themes that had no judgement overrides."
            )

        # Compute composite score from theme_scores
        composite = 0.0
        for theme_id in rf.theme_ids():
            score = inp.theme_scores.get(theme_id, 0.0)
            weight = rf.theme_weight(theme_id)
            composite += score * weight
        composite = round(composite)

        # Assign traffic light
        traffic_light = rf.traffic_light(composite)

        # Read authoritative indicators from store (written by score_all_themes / apply_judgment_overrides)
        indicators_fired: dict[str, list[dict[str, Any]]] = {}
        has_any = False
        for theme_id in rf.theme_ids():
            stored = await self._store.fetch("computed_indicators", theme_id)
            if stored is not None:
                indicators_fired[theme_id] = stored
                has_any = True

        if not has_any:
            return self.failure(
                "No computed indicators found in the store. "
                "Call score_all_themes (and apply_judgment_overrides if needed) before saving."
            )

        # Validate red flags through RedFlag model and rebuild sources from findings
        all_findings = await self._store.fetch_all("findings")
        validated_flags: list[dict[str, Any]] = []
        for raw_rf in inp.red_flags:
            flag = RedFlag.model_validate(raw_rf)
            # Rebuild sources from findings — LLM-provided sources are unreliable
            trigger_themes = set(flag.themes)
            flag.sources = _extract_red_flag_sources_by_theme(all_findings, trigger_themes)
            validated_flags.append(flag.model_dump(mode="json"))

        # Build ScoringOutcome
        outcome = ScoringOutcome(
            theme_scores=inp.theme_scores,
            composite_score=composite,
            traffic_light=traffic_light,
            confidence_grade=inp.confidence_grade,
            confidence_reasoning=inp.confidence_reasoning,
            red_flags=validated_flags,
            research_gaps=inp.research_gaps,
            judgement_reasoning=inp.judgement_reasoning,
            indicators_fired=indicators_fired,
        )

        # Persist
        await self._store.save_scoring_outcome(outcome)

        return self.success(SaveScoringOutcomeData(
            saved=True,
            composite_score=composite,
            theme_scores=inp.theme_scores,
        ))


class ScoreAllThemesTool(ToolBase[ScoreAllThemesInput, ScoreAllThemesData]):
    input_model = ScoreAllThemesInput
    source_id = "scoring_engine"
    name = "score_all_themes"
    description = (
        "Score ALL themes at once. Reads findings from store, computes deterministic "
        "scores for every theme, returns results plus any judgemental indicators that "
        "need LLM decision. Call this ONCE instead of per-theme scoring."
    )

    def __init__(self, config: AssessmentConfigSnapshot, store: AssessmentStore) -> None:
        self._config = config
        self._store = store
        self._calc = CalculateThemeScoreTool(config=config, store=store)
        self._last_results: list[ThemeScoreResult] = []

    async def run(self, inp: ScoreAllThemesInput) -> ToolResult[ScoreAllThemesData]:
        # Clear inner cache so we always score from current findings
        self._calc._resolved.clear()
        rf = self._config.risk_framework
        all_findings_raw = await self._store.fetch_all("findings")
        findings_list = [
            FindingRecord.model_validate(f) for f in all_findings_raw.values()
        ]

        theme_results: list[ThemeScoreResult] = []
        all_judgment: list[JudgementalIndicator] = []
        theme_scores: dict[str, float] = {}

        for theme_id in rf.theme_ids():
            calc_input = CalculateThemeScoreInput(
                theme_id=theme_id,
                findings=[f.model_dump(mode="json") for f in findings_list],
            )
            result = await self._calc.run(calc_input)
            if not result.ok or result.data is None:
                theme_scores[theme_id] = 0.0
                theme_results.append(ThemeScoreResult(
                    theme_id=theme_id,
                    theme_name=rf.theme_name(theme_id),
                    score=0.0,
                    traffic_light="green",
                ))
                await self._store.persist("computed_indicators", theme_id, [])
                continue

            data = result.data
            theme_scores[theme_id] = data.score
            theme_results.append(ThemeScoreResult(
                theme_id=theme_id,
                theme_name=rf.theme_name(theme_id),
                score=data.score,
                traffic_light=data.traffic_light,
                indicators_fired=data.indicators_fired,
                research_gaps=data.research_gaps,
            ))
            all_judgment.extend(data.needs_judgment)
            await self._store.persist(
                "computed_indicators", theme_id,
                [ind.model_dump(mode="json") for ind in data.indicators_fired],
            )

        self._last_results = theme_results

        if all_judgment:
            next_step = (
                "Next: call apply_judgment_overrides with a points decision and "
                "reasoning for EVERY indicator in judgment_needed. "
                "Do NOT call it with empty overrides."
            )
        else:
            next_step = (
                "No judgemental indicators. Proceed directly to "
                "assess_confidence, then check_red_flags, then save_scoring_outcome."
            )

        return self.success(ScoreAllThemesData(
            theme_results=theme_results,
            judgment_needed=all_judgment,
            theme_scores=theme_scores,
            next_step=next_step,
        ))


class ApplyJudgmentOverridesTool(ToolBase[ApplyJudgmentOverridesInput, ApplyJudgmentOverridesData]):
    input_model = ApplyJudgmentOverridesInput
    source_id = "scoring_engine"
    name = "apply_judgment_overrides"
    description = (
        "Re-score themes with your judgemental indicator decisions. "
        "Pass overrides as {indicator_id: {points: N, reasoning: '...'}} "
        "for EVERY indicator in judgment_needed. Each override MUST include "
        "non-empty reasoning. Returns the full merged theme_scores (all 7 themes)."
    )

    def __init__(self, config: AssessmentConfigSnapshot, store: AssessmentStore) -> None:
        self._config = config
        self._store = store
        self._calc = CalculateThemeScoreTool(config=config, store=store)

    async def run(self, inp: ApplyJudgmentOverridesInput) -> ToolResult[ApplyJudgmentOverridesData]:
        rf = self._config.risk_framework

        # Validate all indicator IDs exist in the framework
        all_indicator_ids: set[str] = set()
        for theme_id in rf.theme_ids():
            for ind in rf.indicators_for_theme(theme_id):
                all_indicator_ids.add(ind["id"])
        unknown = set(inp.overrides.keys()) - all_indicator_ids
        if unknown:
            return self.failure(
                f"Unknown indicator ID(s): {', '.join(sorted(unknown))}. "
                f"Check spelling against the framework."
            )

        all_findings_raw = await self._store.fetch_all("findings")
        findings_list = [
            FindingRecord.model_validate(f) for f in all_findings_raw.values()
        ]

        # Determine which themes are affected by overrides
        affected_themes: set[str] = set()
        for ind_id in inp.overrides:
            for theme_id in rf.theme_ids():
                indicators = rf.indicators_for_theme(theme_id)
                if any(i["id"] == ind_id for i in indicators):
                    affected_themes.add(theme_id)

        theme_results: list[ThemeScoreResult] = []
        theme_scores: dict[str, float] = {}

        for theme_id in rf.theme_ids():
            if theme_id in affected_themes:
                # Re-score affected themes with judgement overrides applied
                calc_input = CalculateThemeScoreInput(
                    theme_id=theme_id,
                    findings=[f.model_dump(mode="json") for f in findings_list],
                    judgement_overrides=inp.overrides,
                )
                result = await self._calc.run(calc_input)
                if result.ok and result.data is not None:
                    theme_scores[theme_id] = result.data.score
                    theme_results.append(ThemeScoreResult(
                        theme_id=theme_id,
                        theme_name=rf.theme_name(theme_id),
                        score=result.data.score,
                        traffic_light=result.data.traffic_light,
                        indicators_fired=result.data.indicators_fired,
                        research_gaps=result.data.research_gaps,
                    ))
                    await self._store.persist(
                        "computed_indicators", theme_id,
                        [ind.model_dump(mode="json") for ind in result.data.indicators_fired],
                    )
                else:
                    theme_scores[theme_id] = 0.0
                    await self._store.persist("computed_indicators", theme_id, [])
            else:
                # Unaffected themes: read existing score from computed_indicators
                stored = await self._store.fetch("computed_indicators", theme_id)
                if stored is not None:
                    existing_score = sum(
                        ind.get("points", 0.0) for ind in stored
                    )
                    theme_scores[theme_id] = existing_score
                else:
                    theme_scores[theme_id] = 0.0

        return self.success(ApplyJudgmentOverridesData(
            theme_scores=theme_scores,
            theme_results=theme_results,
        ))


class GetScoresTool(ToolBase[GetScoresInput, GetScoresData]):
    input_model = GetScoresInput
    source_id = "store"
    name = "get_scores"
    description = "Get all persisted scoring outputs: theme scores, composite, confidence, red flags."

    def __init__(self, store: AssessmentStore) -> None:
        self._store = store

    async def run(self, inp: GetScoresInput) -> ToolResult[GetScoresData]:
        outcome = await self._store.scoring_outcome()
        if outcome is None:
            return self.failure(
                "No scoring outcome saved yet. You MUST call save_scoring_outcome "
                "with theme_scores, confidence_grade, red_flags, and indicators_fired "
                "BEFORE generating the report. Do NOT proceed without saved scores."
            )

        return self.success(GetScoresData(
            theme_scores=outcome.theme_scores,
            composite_score=outcome.composite_score,
            confidence_grade=outcome.confidence_grade,
            confidence_reasoning=outcome.confidence_reasoning,
            red_flags=[
                RedFlag.model_validate(rf)
                for rf in outcome.red_flags
                if not isinstance(rf, dict) or rf.get("fired", True)
            ],
            judgement_reasoning=outcome.judgement_reasoning,
            indicators_fired=outcome.indicators_fired,
            research_gaps=outcome.research_gaps,
        ))
