"""Shared context utilities for agent sub-modules.

Provides build_findings_summary() used by all sub-agents to inject
existing store state into their prompts, and build_identity_task_list()
to generate a structured checklist for the identity agent.
"""
from __future__ import annotations

from typing import Any


async def build_findings_summary(assessment_store: Any) -> str:
    """Build a compact summary (~200 tokens) of existing findings and entity profile.

    Used by identity, adverse_media, disclosure, and gap_filler agents to
    understand what data is already available before starting their work.

    Args:
        assessment_store: AssessmentStore instance (typed as Any to avoid import cycle).
    """
    findings = await assessment_store.fetch_all("findings")
    profile = await assessment_store.entity_profile()

    if not findings and not profile:
        return ""

    parts: list[str] = []

    # Entity resolution status
    if profile:
        depth = profile.get("resolution_depth", "unknown")
        lei = profile.get("lei")
        legal = profile.get("legal_name", "")
        if lei:
            parts.append(f"Entity resolved: {legal} (LEI: {lei}, depth: {depth})")
        else:
            parts.append(f"Entity resolved: {legal} (depth: {depth})")

        # Screening summary
        screening = profile.get("screening")
        if screening:
            confirmed = screening.get("confirmed_count", 0)
            review = screening.get("review_count", 0)
            parts.append(f"Screening: {confirmed} confirmed hits, {review} review")
        sanctions = profile.get("sanctions_hits", [])
        pep = profile.get("pep_hits", [])
        if sanctions:
            parts.append(f"Sanctions hits: {len(sanctions)}")
        if pep:
            parts.append(f"PEP hits: {len(pep)}")

    # Per-theme finding counts
    theme_counts: dict[str, int] = {}
    for fid, finding in findings.items():
        for tag in finding.get("theme_tags", []):
            theme_counts[tag] = theme_counts.get(tag, 0) + 1
    if theme_counts:
        counts_str = ", ".join(f"{t}: {c}" for t, c in sorted(theme_counts.items()))
        parts.append(f"Findings by theme: {counts_str}")

    return "\n".join(parts)


async def build_identity_task_list(assessment_store: Any, supplier_name: str) -> str:
    """Build a structured checklist for the identity agent's user message.

    Dynamically generates numbered tasks from pre-compute results so the
    agent has an explicit list to work through rather than inferring tasks
    from prose.
    """
    profile = await assessment_store.entity_profile() or {}
    screening = profile.get("screening") or {}
    matches = screening.get("matches", [])

    tasks: list[str] = []
    task_num = 0

    # Task group: resolve needs_review matches
    review_matches = [
        m for m in matches if m.get("match_status") == "needs_review"
    ]
    if review_matches:
        for m in review_matches:
            task_num += 1
            entity_id = m.get("opensanctions_id", "?")
            name = m.get("name", "?")
            score = m.get("score", 0)
            topics = m.get("topics", [])
            datasets = m.get("datasets", [])
            tasks.append(
                f"{task_num}. RESOLVE SCREENING MATCH (REQUIRED):\n"
                f"   Entity: \"{name}\" (ID: {entity_id}, score: {score:.2f})\n"
                f"   Topics: {', '.join(topics)}\n"
                f"   Datasets: {', '.join(datasets)}\n"
                f"   -> Research whether this is a subsidiary or related entity of {supplier_name}\n"
                f"   -> Call resolve_screening_match with opensanctions_id=\"{entity_id}\"\n"
                f"      and the appropriate disposition"
            )

    # Standard tasks
    task_num += 1
    tasks.append(
        f"{task_num}. DISCOVER DIRECTORS & BENEFICIAL OWNERS:\n"
        f"   -> Search for board members, key executives\n"
        f"   -> Identify BOs with >= 10% ownership"
    )

    task_num += 1
    tasks.append(
        f"{task_num}. SCREEN ALL DISCOVERED PERSONS:\n"
        f"   -> Use opensanctions_batch_match (one call, up to 20 persons)"
    )

    task_num += 1
    tasks.append(
        f"{task_num}. SAVE ENTITY PROFILE:\n"
        f"   -> Include all subsidiaries, directors, BOs, screening results\n"
        f"   -> Must be called after all other tasks are complete"
    )

    header = f"TASK LIST -- complete ALL tasks before stopping ({task_num} total):"
    return header + "\n\n" + "\n\n".join(tasks)


async def build_adverse_media_task_list(
    assessment_store: Any, supplier_name: str,
) -> str:
    """Build a structured checklist for the adverse media agent's user message.

    Generates numbered tasks per in-scope indicator (T3_ALLEGATION,
    T4_INCIDENT, T5_CORRUPTION) with an explicit save_finding reminder
    after each search step and a mandatory final save check.
    """
    findings = await assessment_store.fetch_all("findings")

    # Check which indicators already have findings from earlier agents
    existing_indicators: set[str] = set()
    for _fid, finding in findings.items():
        for ind in finding.get("indicator_ids", []):
            existing_indicators.add(ind)

    tasks: list[str] = []
    task_num = 0

    task_num += 1
    tasks.append(
        f"{task_num}. REVIEW EXISTING FINDINGS:\n"
        f"   -> Call get_findings(summary_only=False) to see what previous agents collected\n"
        f"   -> Do NOT repeat searches for evidence already in the store"
    )

    # Per-indicator search tasks
    indicators = [
        ("T3_ALLEGATION", "Labor & forced labor allegations",
         f'"{supplier_name}" forced labor OR child labor OR worker rights violation'),
        ("T4_INCIDENT", "Environmental incidents",
         f'"{supplier_name}" pollution OR spill OR explosion OR environmental violation'),
        ("T5_CORRUPTION", "Corruption & bribery allegations",
         f'"{supplier_name}" corruption OR bribery OR fraud OR embezzlement'),
    ]

    for indicator_id, label, example_query in indicators:
        task_num += 1
        already = indicator_id in existing_indicators
        note = " (NOTE: existing findings may already cover this -- check first)" if already else ""
        tasks.append(
            f"{task_num}. SEARCH: {label} ({indicator_id}){note}:\n"
            f"   -> Search and summarize relevant sources\n"
            f"   -> Example query: {example_query}\n"
            f"   -> After summarize returns, call save_finding for each relevant result\n"
            f"      with indicator_ids=[\"{indicator_id}\"] -- scoring groups by indicator_ids,\n"
            f"      findings without indicator_ids are invisible to theme scoring\n"
            f"   -> If no evidence found, call save_finding with status=\"negative\"\n"
            f"      and indicator_ids=[\"{indicator_id}\"]"
        )

    task_num += 1
    tasks.append(
        f"{task_num}. VERIFY ALL EVIDENCE IS SAVED:\n"
        f"   -> Before stopping, confirm you called save_finding for every\n"
        f"      piece of evidence (positive or negative) you discovered\n"
        f"   -> Unsaved findings are invisible to the scoring agent"
    )

    header = f"TASK LIST -- complete ALL tasks before stopping ({task_num} total):"
    return header + "\n\n" + "\n\n".join(tasks)


async def build_scoring_task_list(assessment_store: Any, supplier_name: str) -> str:
    """Build a structured checklist for the scoring agent's user message.

    Enumerates the fixed scoring sequence as numbered tasks and summarizes
    available findings per theme so the agent knows what evidence exists.
    """
    findings = await assessment_store.fetch_all("findings")

    # Summarize findings per theme
    theme_counts: dict[str, int] = {}
    needs_review_findings: list[str] = []
    for fid, finding in findings.items():
        for tag in finding.get("theme_tags", []):
            theme_counts[tag] = theme_counts.get(tag, 0) + 1
        if finding.get("status") == "needs_review":
            needs_review_findings.append(
                f"{fid}: {finding.get('summary', '?')[:80]}"
            )

    findings_summary = ", ".join(
        f"{t}: {c}" for t, c in sorted(theme_counts.items())
    ) or "none"

    tasks: list[str] = []

    tasks.append(
        f"1. REVIEW FINDINGS:\n"
        f"   -> Call get_findings(summary_only=True)\n"
        f"   -> Available findings by theme: {findings_summary}\n"
        f"   -> Total findings: {len(findings)}"
    )

    tasks.append(
        f"2. SCORE ALL THEMES:\n"
        f"   -> Call score_all_themes()\n"
        f"   -> Returns: theme_scores, theme_results, and judgment_needed list"
    )

    tasks.append(
        f"3. APPLY JUDGMENT OVERRIDES (if judgment_needed is non-empty):\n"
        f"   -> Call apply_judgment_overrides with points + reasoning for EVERY indicator\n"
        f"   -> If judgment_needed is empty, skip this step"
    )

    tasks.append(
        f"4. ASSESS CONFIDENCE:\n"
        f"   -> Call assess_confidence()"
    )

    tasks.append(
        f"5. CHECK RED FLAGS:\n"
        f"   -> Call check_red_flags()\n"
        f"   -> If the result has needs_judgment items: re-call check_red_flags with\n"
        f"      judgement_overrides={{trigger_id: {{\"triggered\": true/false,\n"
        f"      \"evidence\": \"...\", \"reasoning\": \"...\"}}}}\n"
        f"      for each needs_judgment trigger"
    )

    tasks.append(
        f"6. SAVE SCORING OUTCOME (MANDATORY -- do NOT skip):\n"
        f"   -> Call save_scoring_outcome with theme_scores, confidence_grade,\n"
        f"      red_flags, and research_gaps\n"
        f"   -> If you stop without calling this, ALL scoring work is lost\n"
        f"   -> Do NOT output a text summary -- call the tool"
    )

    if needs_review_findings:
        note = (
            f"\nNOTE: {len(needs_review_findings)} finding(s) have status=needs_review. "
            f"Review these carefully during judgment:\n"
        )
        for f in needs_review_findings[:5]:
            note += f"   - {f}\n"
    else:
        note = ""

    header = f"TASK LIST -- complete ALL 6 steps in order for {supplier_name}:"
    return header + "\n\n" + "\n\n".join(tasks) + note
