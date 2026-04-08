"""Report rendering tools -- risk assessment and sanctions alert reports.

SaveReportTool: assembles JSON risk assessment report and markdown.
RenderSanctionsAlertTool: renders sanctions alert for short-circuit path.

Both are pure formatters: same inputs always produce same output.
No LLM involvement.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

logger = logging.getLogger(__name__)

from srmf.interfaces import AssessmentStore
from srmf.snapshots import AssessmentConfigSnapshot
from srmf.tools.base import ToolBase, ToolResult
from srmf.tools.models import (
    RedFlag,
    RedFlagSource,
    ReportJson,
    SanctionsAlertData,
    SanctionsAlertInput,
    SaveReportData,
    SaveReportInput,
    SourceCitation,
    ThemeAssessment,
)


def _reconstruct_red_flag_sources(
    all_findings: dict[str, Any], themes: set[str],
) -> list[RedFlagSource]:
    """Reconstruct RedFlagSource list from findings matching the given themes.

    The LLM typically drops the sources field when passing red flags through
    save_scoring_outcome. This rebuilds it from the findings store.
    """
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


class SaveReportTool(ToolBase[SaveReportInput, SaveReportData]):
    input_model = SaveReportInput
    source_id = "store"
    name = "save_report"
    description = (
        "MANDATORY final step — call this to save the report. "
        "Assembles the JSON risk report and persists it to the store. "
        "narratives: {\"T1\": \"3 sentences...\", \"T2\": \"...\", ...} — one narrative per theme. "
        "Theme names, scores, and traffic lights are derived automatically from the framework and scoring outcome."
    )

    def __init__(self, config: AssessmentConfigSnapshot, store: AssessmentStore) -> None:
        self._config = config
        self._store = store

    async def run(self, inp: SaveReportInput) -> ToolResult[SaveReportData]:
        # 0. Read execution trace (may not exist)
        execution_trace_data = await self._store.fetch("execution_trace", "pipeline")

        # 1. Read data from store
        outcome = await self._store.scoring_outcome()
        if outcome is None:
            return self.failure(
                "No scoring outcome found. You MUST call save_scoring_outcome "
                "before save_report. Go back and save scores now."
            )

        profile = await self._store.entity_profile()
        pipe_input = await self._store.pipeline_input()

        all_findings = await self._store.fetch_all("findings")

        # Resolve supplier metadata: entity_profile preferred, pipeline_input fallback
        if profile:
            supplier_name = profile.get("legal_name", "Unknown")
            country = profile.get("registered_country", "Unknown")
        elif pipe_input:
            supplier_name = pipe_input.supplier_name
            country = pipe_input.country
        else:
            supplier_name = "Unknown"
            country = "Unknown"

        sector = pipe_input.sector if pipe_input else "Unknown"

        # 2. Build theme assessments from framework + outcome + LLM narratives
        rf = self._config.risk_framework
        theme_assessments: list[ThemeAssessment] = []
        for theme_id in rf.theme_ids():
            score = outcome.theme_scores.get(theme_id, 0.0)
            theme_assessments.append(ThemeAssessment(
                theme_id=theme_id,
                theme_name=rf.theme_name(theme_id),
                score=score,
                traffic_light=rf.traffic_light(score),
                narrative=inp.narratives.get(theme_id, "No narrative provided."),
            ))

        # Warn if narratives don't cover all scored themes
        missing_narratives = set(outcome.theme_scores.keys()) - set(inp.narratives.keys())
        if missing_narratives:
            logger.warning("Missing narratives for themes: %s", missing_narratives)

        # 3. Extract needs_review findings for REQUIRES VERIFICATION section
        needs_review = [
            f for f in all_findings.values()
            if isinstance(f, dict) and f.get("status") == "needs_review"
        ]

        # 4. Build source citations: findings first, then ensure all framework
        #    sources appear for full transparency.
        catalog = self._config.source_catalog
        seen_ids: set[str] = set()
        sources: list[SourceCitation] = []
        for f in all_findings.values():
            if not isinstance(f, dict):
                continue
            source_id = f.get("source_id", "")
            source_domain = f.get("source_domain") or ""
            key = (source_id, source_domain)
            # Deduplicate by (source_id, domain) — web sources can have many domains
            dedup_key = f"{source_id}|{source_domain}"
            if dedup_key in seen_ids:
                continue
            seen_ids.add(dedup_key)
            # Enrich from catalog when finding lacks URL/domain
            cat_entry = catalog.source(source_id) if source_id else None
            label = (cat_entry or {}).get("label", "") if cat_entry else ""
            domain = source_domain or (cat_entry or {}).get("domain") or (cat_entry or {}).get("upstream_domain") or None
            sources.append(SourceCitation(
                source_id=source_id,
                source_label=label,
                source_type=f.get("source_type", "unknown"),
                source_url=f.get("source_url"),
                source_domain=domain,
                source_tier=f.get("source_tier", 4),
            ))

        # Add all framework-referenced sources not already covered by findings
        all_framework_sources: set[str] = set()
        for theme_id in rf.theme_ids():
            all_framework_sources.update(rf.theme_data_sources(theme_id))
        # Exclude meta-categories that aren't concrete sources
        all_framework_sources -= {"web_evidence", "web", "scraped_registries", "sector_plugins"}
        for src_id in sorted(all_framework_sources):
            if any(s.source_id == src_id for s in sources):
                continue
            cat_entry = catalog.source(src_id)
            if not cat_entry:
                continue
            tier = catalog.source_tier(src_id) or 4
            domain = cat_entry.get("domain") or cat_entry.get("upstream_domain")
            sources.append(SourceCitation(
                source_id=src_id,
                source_label=cat_entry.get("label", src_id),
                source_type=cat_entry.get("kind", "unknown"),
                source_url=None,
                source_domain=domain,
                source_tier=tier,
            ))

        # Sort by tier (lower = more authoritative first)
        sources.sort(key=lambda s: s.source_tier)

        # 5. Build red_flags list from outcome (only triggered, skip malformed)
        red_flags: list[RedFlag] = []
        for rf_entry in (outcome.red_flags if outcome else []):
            try:
                flag = RedFlag.model_validate(rf_entry)
                if not flag.fired:
                    continue  # Skip dismissed flags
                # Reconstruct sources from findings if LLM didn't preserve them
                if not flag.sources and flag.themes:
                    flag.sources = _reconstruct_red_flag_sources(
                        all_findings, set(flag.themes),
                    )
                red_flags.append(flag)
            except Exception:
                # LLM may have saved incomplete red flag dicts — skip rather than crash
                logger.warning("Skipping malformed red flag: %s", rf_entry)
        edd_required = len(red_flags) > 0

        # 6. Assessment date (use input if provided, else today)
        assessment_date = inp.assessment_date or datetime.now(timezone.utc).strftime("%Y-%m-%d")

        # 7. Research gaps set for annotation
        research_gaps_set = set(outcome.research_gaps) if outcome.research_gaps else set()

        # 8. Generate markdown report
        markdown = self._build_markdown(
            supplier_name=supplier_name,
            country=country,
            sector=sector,
            assessment_date=assessment_date,
            outcome=outcome,
            theme_assessments=theme_assessments,
            red_flags=red_flags,
            edd_required=edd_required,
            edd_checklist=inp.edd_checklist,
            needs_review=needs_review,
            executive_summary=inp.executive_summary,
            key_gaps=inp.key_gaps,
            sources=sources,
            research_gaps=research_gaps_set,
            execution_trace=execution_trace_data,
        )

        # 9. Build ReportJson model
        report_json = ReportJson(
            supplier_name=supplier_name,
            supplier_country=country,
            supplier_sector=sector,
            assessment_date=assessment_date,
            composite_score=outcome.composite_score,
            traffic_light=outcome.traffic_light.upper(),
            confidence_grade=outcome.confidence_grade,
            confidence_reasoning=outcome.confidence_reasoning,
            theme_scores=outcome.theme_scores,
            theme_assessments=theme_assessments,
            red_flags=red_flags,
            edd_required=edd_required,
            edd_checklist=inp.edd_checklist,
            executive_summary=inp.executive_summary,
            key_gaps=inp.key_gaps,
            sources=sources,
            requires_verification=needs_review,
        )

        # 10. Persist report JSON and markdown separately
        report_dict = report_json.model_dump(mode="json")
        await self._store.save_report(report_dict)
        await self._store.persist("report", "markdown", markdown)

        # 11. Return result
        return self.success(SaveReportData(markdown=markdown, json_report=report_json))

    def _build_markdown(
        self,
        *,
        supplier_name: str,
        country: str,
        sector: str,
        assessment_date: str,
        outcome,
        theme_assessments: list[ThemeAssessment],
        red_flags: list[RedFlag],
        edd_required: bool,
        edd_checklist: list[str],
        needs_review: list[dict],
        executive_summary: str,
        key_gaps: list[str],
        sources: list[SourceCitation],
        research_gaps: set[str],
        execution_trace: dict[str, Any] | None = None,
    ) -> str:
        lines: list[str] = []

        # --- Header ---
        lines.append("SUPPLIER RISK REPORT")
        lines.append("=" * 52)
        lines.append(f"Supplier:    {supplier_name}")
        lines.append(f"Location:    {country}")
        lines.append(f"Sector:      {sector}")
        lines.append(f"Date:        {assessment_date}")
        lines.append("")

        # --- Overall score ---
        tl = outcome.traffic_light.upper()
        lines.append("-" * 52)
        lines.append(
            f"OVERALL: {outcome.composite_score}/100  [{tl}]  "
            f"Confidence: [{outcome.confidence_grade}]"
        )
        lines.append("-" * 52)
        lines.append("")

        # --- Theme scores table ---
        lines.append("THEME SCORES")
        for ta in theme_assessments:
            tl_label = ta.traffic_light.upper()
            gap_annotation = ""
            if ta.theme_id in research_gaps:
                gap_annotation = " -- No data available"
            lines.append(
                f"  {ta.theme_id}  {ta.theme_name:<30s} "
                f"{ta.score}/100  [{tl_label}]{gap_annotation}"
            )
        lines.append("")

        # --- Red flags / EDD ---
        lines.append("RED FLAGS / EDD")
        if edd_required:
            lines.append("  EDD Recommended?  YES")
            if edd_checklist:
                lines.append("  What to verify:")
                for item in edd_checklist:
                    lines.append(f"    - {item}")
            lines.append("")
            lines.append("  Triggered flags:")
            for rf in red_flags:
                lines.append(f"    #{rf.id}: {rf.trigger} -- {rf.evidence}")
                for src in rf.sources:
                    url_part = f" {src.source_url}" if src.source_url else ""
                    lines.append(f"      Source: {src.source_id}{url_part}")
        else:
            lines.append("  EDD Recommended?  NO")
            lines.append("  No red flags triggered.")
        lines.append("")

        # --- Requires verification ---
        lines.append("REQUIRES VERIFICATION")
        if needs_review:
            for f in needs_review:
                entity_name = ""
                raw_data = f.get("raw_data", {})
                if isinstance(raw_data, dict):
                    entity_name = raw_data.get("entity_name", "") or raw_data.get("matched_name", "")
                if not entity_name:
                    entity_name = f.get("summary", "Unknown entity")

                category = f.get("category", "")
                source_id = f.get("source_id", "")
                source_tier = f.get("source_tier", 4)
                confidence = f.get("confidence", 0.0)

                lines.append(
                    f"  - {entity_name}: Verify {category} finding"
                )
                lines.append(
                    f"    Source: {source_id} (Tier {source_tier}), "
                    f"Match score: {confidence}"
                )
        else:
            lines.append("  No findings require verification.")
        lines.append("")

        # --- Risk narrative ---
        lines.append("RISK NARRATIVE")
        for ta in theme_assessments:
            lines.append(f"  ### {ta.theme_name}")
            lines.append(f"  {ta.narrative}")
            lines.append("")

        # --- Executive summary ---
        lines.append(executive_summary)
        lines.append("")

        # --- Key gaps & next steps ---
        lines.append("KEY GAPS & NEXT STEPS")
        if key_gaps:
            for i, gap in enumerate(key_gaps, 1):
                lines.append(f"  {i}. {gap}")
        else:
            lines.append("  No significant gaps identified.")
        lines.append("")

        # --- Change alerts ---
        lines.append("CHANGE ALERTS")
        lines.append("  First scan -- no comparison")
        lines.append("")

        # --- Sources ---
        lines.append(f"SOURCES ({len(sources)} sources)")
        for s in sources:
            display_name = s.source_label or s.source_id
            unverified = " [unverified]" if s.source_tier >= 4 else ""
            url_part = f" {s.source_url}" if s.source_url else ""
            domain_part = ""
            if s.source_domain:
                domain_part = f" ({s.source_domain})"
            lines.append(
                f"  - {display_name} [Tier {s.source_tier}]"
                f"{domain_part}{url_part}{unverified}"
            )
        lines.append("")

        # --- Investigation Notes (pipeline execution trace) ---
        if execution_trace and isinstance(execution_trace, dict):
            trace_entries = execution_trace.get("trace", [])
            if trace_entries:
                lines.append("INVESTIGATION NOTES")
                # Build pipeline summary line
                node_summaries: list[str] = []
                parallel_group: list[str] = []
                parallel_nodes = {"adverse_media", "disclosure"}
                for entry in trace_entries:
                    node = entry.get("node", "?")
                    duration = entry.get("duration", 0)
                    label = f"{node} ({duration}s)"
                    events = entry.get("events", [])
                    if events:
                        label += f" [{','.join(events)}]"
                    if node in parallel_nodes:
                        parallel_group.append(label)
                    else:
                        if parallel_group:
                            node_summaries.append(" || ".join(parallel_group))
                            parallel_group = []
                        node_summaries.append(label)
                if parallel_group:
                    node_summaries.append(" || ".join(parallel_group))
                lines.append(f"  Pipeline: {' -> '.join(node_summaries)}")
                total_dur = execution_trace.get("total_duration", 0)
                lines.append(f"  Total pipeline duration: {total_dur:.1f}s")
                if execution_trace.get("short_circuited"):
                    lines.append("  NOTE: Pipeline short-circuited due to exact sanctions match")
                lines.append("")

        lines.append("=" * 52)

        return "\n".join(lines)


class RenderSanctionsAlertTool(ToolBase[SanctionsAlertInput, SanctionsAlertData]):
    """Render a sanctions alert report for the short-circuit path.

    Reads entity profile, scoring outcome, and sanctions findings from the store
    to produce a sanctions-specific alert document. No LLM needed -- pure template.
    """

    input_model = SanctionsAlertInput
    source_id = "store"
    name = "render_sanctions_alert"
    description = "Render a sanctions alert report for an exact sanctions match (short-circuit path)."

    def __init__(self, store: AssessmentStore) -> None:
        self._store = store

    async def run(self, inp: SanctionsAlertInput) -> ToolResult[SanctionsAlertData]:
        # 1. Read from store
        outcome = await self._store.scoring_outcome()
        if outcome is None:
            return self.failure(
                "No scoring outcome found. You MUST call save_scoring_outcome "
                "before render_sanctions_alert. Go back and save scores now."
            )

        profile = await self._store.entity_profile()
        pipe_input = await self._store.pipeline_input()
        all_findings = await self._store.fetch_all("findings")

        # Resolve supplier metadata
        if profile:
            supplier_name = profile.get("legal_name", "Unknown")
            country = profile.get("registered_country", "Unknown")
        elif pipe_input:
            supplier_name = pipe_input.supplier_name
            country = pipe_input.country
        else:
            supplier_name = "Unknown"
            country = "Unknown"
        sector = pipe_input.sector if pipe_input else "Unknown"

        # 2. Extract sanctions-related findings
        sanctions_findings: list[dict[str, Any]] = []
        country_findings: list[dict[str, Any]] = []
        for f in all_findings.values():
            if not isinstance(f, dict):
                continue
            source_id = f.get("source_id", "")
            indicator_ids = f.get("indicator_ids", [])
            has_t2 = any(ind.startswith("T2") for ind in indicator_ids)
            if source_id == "opensanctions" or has_t2:
                sanctions_findings.append(f)
            # Country indicators (CPI, TIP, WGI, etc.)
            if any(ind.startswith("T6") or ind.startswith("T5") for ind in indicator_ids):
                country_findings.append(f)

        # 3. Extract entity match details from the best sanctions finding
        entity_match = self._extract_entity_match(sanctions_findings)

        # 4. Extract country snapshot from findings
        country_snapshot = self._extract_country_snapshot(country_findings, all_findings)

        # 5. Assessment date
        assessment_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")

        # 6. Build sanctions lists from findings
        sanctions_lists = self._extract_sanctions_lists(sanctions_findings)

        # 7. Build markdown
        markdown = self._build_sanctions_markdown(
            supplier_name=supplier_name,
            country=country,
            sector=sector,
            assessment_date=assessment_date,
            entity_match=entity_match,
            sanctions_lists=sanctions_lists,
            country_snapshot=country_snapshot,
            outcome=outcome,
        )

        # 8. Build JSON
        json_data: dict[str, Any] = {
            "report_type": "sanctions_alert",
            "supplier_name": supplier_name,
            "supplier_country": country,
            "supplier_sector": sector,
            "assessment_date": assessment_date,
            "entity_match": entity_match,
            "sanctions_lists": sanctions_lists,
            "country_snapshot": country_snapshot,
            "composite_score": outcome.composite_score,
            "traffic_light": outcome.traffic_light.upper(),
            "edd_recommendation": (
                "Enhanced due diligence is REQUIRED. Exact sanctions match detected. "
                "Verify entity identity through independent sources before proceeding. "
                "Consult legal/compliance team. Consider transaction blocking."
            ),
        }

        # 9. Persist report JSON and markdown separately
        await self._store.save_report(json_data)
        await self._store.persist("report", "markdown", markdown)

        return self.success(SanctionsAlertData(markdown=markdown, json_data=json_data))

    def _extract_entity_match(self, sanctions_findings: list[dict[str, Any]]) -> dict[str, Any]:
        """Extract the best entity match details from sanctions findings."""
        best: dict[str, Any] = {
            "matched_name": "Unknown",
            "score": 0.0,
            "match_status": "unknown",
            "opensanctions_id": "",
            "datasets": [],
        }
        best_score = 0.0
        for f in sanctions_findings:
            raw = f.get("raw_data", {})
            if not isinstance(raw, dict):
                continue
            score = float(raw.get("score", 0) or f.get("confidence", 0))
            if score > best_score:
                best_score = score
                best = {
                    "matched_name": raw.get("matched_name", "") or raw.get("entity_name", "") or f.get("summary", "Unknown"),
                    "score": score,
                    "match_status": raw.get("match_status", "") or raw.get("match_quality", "") or f.get("status", "unknown"),
                    "opensanctions_id": raw.get("opensanctions_id", ""),
                    "datasets": raw.get("datasets", []),
                }
        return best

    def _extract_sanctions_lists(self, sanctions_findings: list[dict[str, Any]]) -> list[str]:
        """Collect unique sanctions list names from findings."""
        lists: set[str] = set()
        for f in sanctions_findings:
            raw = f.get("raw_data", {})
            if not isinstance(raw, dict):
                continue
            for ds in raw.get("datasets", []):
                lists.add(ds)
            # Also check list_name for XML-sourced findings
            list_name = raw.get("list_name", "")
            if list_name:
                lists.add(list_name)
        return sorted(lists) if lists else ["Unknown sanctions list"]

    def _extract_country_snapshot(
        self,
        country_findings: list[dict[str, Any]],
        all_findings: dict[str, Any],
    ) -> dict[str, Any]:
        """Extract CPI, TIP, and WGI data from findings."""
        snapshot: dict[str, Any] = {}
        for f_val in all_findings.values():
            if not isinstance(f_val, dict):
                continue
            raw = f_val.get("raw_data", {})
            if not isinstance(raw, dict):
                continue
            source_id = f_val.get("source_id", "")
            if source_id == "cpi" or "cpi_score" in raw:
                snapshot["cpi_score"] = raw.get("cpi_score") or raw.get("value")
            if source_id == "tip" or "tip_tier" in raw:
                snapshot["tip_tier"] = raw.get("tip_tier") or raw.get("value")
            if source_id == "worldbank_esg" or "wgi_avg" in raw:
                snapshot["wgi_avg"] = raw.get("wgi_avg")
        return snapshot

    def _build_sanctions_markdown(
        self,
        *,
        supplier_name: str,
        country: str,
        sector: str,
        assessment_date: str,
        entity_match: dict[str, Any],
        sanctions_lists: list[str],
        country_snapshot: dict[str, Any],
        outcome: Any,
    ) -> str:
        lines: list[str] = []

        # --- Header ---
        lines.append("SANCTIONS ALERT")
        lines.append("=" * 52)
        lines.append(f"Supplier:    {supplier_name}")
        lines.append(f"Location:    {country}")
        lines.append(f"Sector:      {sector}")
        lines.append(f"Date:        {assessment_date}")
        lines.append("")

        # --- Overall ---
        tl = outcome.traffic_light.upper()
        lines.append("-" * 52)
        lines.append(f"OVERALL: {outcome.composite_score}/100  [{tl}]")
        lines.append("-" * 52)
        lines.append("")

        # --- Entity Match Details ---
        lines.append("ENTITY MATCH DETAILS")
        lines.append(f"  Matched name:   {entity_match.get('matched_name', 'Unknown')}")
        lines.append(f"  Score:          {entity_match.get('score', 0)}")
        lines.append(f"  Match status:   {entity_match.get('match_status', 'unknown')}")
        os_id = entity_match.get("opensanctions_id", "")
        if os_id:
            lines.append(f"  OpenSanctions ID: {os_id}")
        lines.append(f"  Datasets:       {', '.join(entity_match.get('datasets', []))}")
        lines.append("")

        # --- Sanctions Lists ---
        lines.append("SANCTIONS LISTS")
        for sl in sanctions_lists:
            lines.append(f"  - {sl}")
        lines.append("")

        # --- OpenSanctions Link ---
        if os_id:
            lines.append("OPENSANCTIONS REFERENCE")
            lines.append(f"  https://opensanctions.org/entities/{os_id}/")
            lines.append("")

        # --- Country Risk Snapshot ---
        lines.append("COUNTRY RISK SNAPSHOT")
        cpi = country_snapshot.get("cpi_score")
        tip = country_snapshot.get("tip_tier")
        wgi = country_snapshot.get("wgi_avg")
        if cpi is not None:
            lines.append(f"  CPI Score:      {cpi}")
        if tip is not None:
            lines.append(f"  TIP Tier:       {tip}")
        if wgi is not None:
            lines.append(f"  WGI Average:    {wgi}")
        if not any([cpi, tip, wgi]):
            lines.append("  No country indicators available.")
        lines.append("")

        # --- EDD Recommendation ---
        lines.append("EDD RECOMMENDATION")
        lines.append("  Enhanced due diligence is REQUIRED.")
        lines.append("  An exact sanctions match has been detected for this entity.")
        lines.append("")
        lines.append("  Recommended verification steps:")
        lines.append("    1. Confirm entity identity through independent corporate registries")
        lines.append("    2. Verify match is not a false positive (name collision)")
        lines.append("    3. Consult legal/compliance team before any transaction")
        lines.append("    4. Check current sanctions list status (lists are updated frequently)")
        lines.append("    5. Document all verification steps for audit trail")
        lines.append("")

        # --- Assessment Metadata ---
        lines.append("ASSESSMENT METADATA")
        lines.append(f"  Date:           {assessment_date}")
        lines.append(f"  Pipeline:       SRMF v1.0 (short-circuit path)")
        lines.append(f"  Data sources:   OpenSanctions, country indices")
        lines.append("=" * 52)

        return "\n".join(lines)
