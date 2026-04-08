"""Sanctions and PEP screening orchestrator.

Wraps OpenSanctionsMatchTool (primary) and ScreenSanctionsFilesTool (XML fallback)
into a single screen_entity entry point with config-driven dataset routing,
score classification, fuzzy match capping, PEP screening, and parallel
person screening.
"""
from __future__ import annotations

import asyncio
import logging

import httpx

from srmf.tools.base import ToolBase, ToolResult
from srmf.tools.entity_config import (
    EntityResolutionConfig,
    FrameworkIndicators,
    load_entity_resolution_config,
    load_framework_indicators,
    load_screening_config,
)
from srmf.tools.models import (
    ScreenEntityData,
    ScreenEntityInput,
    ScreenEntityMatch,
    ScreenEntitySummary,
    ScreenSanctionsFilesInput,
    OpenSanctionsMatchInput,
)
from srmf.tools.sanctions_files import ScreenSanctionsFilesTool
from srmf.tools.opensanctions import OpenSanctionsMatchTool

logger = logging.getLogger(__name__)


def resolve_indicator(dataset: str, routing: dict[str, str]) -> str | None:
    """Map an OpenSanctions dataset name to a framework indicator ID.

    Tries exact match first, then pattern match (prefix*suffix).
    Returns None for unknown datasets (caller should log + skip).
    """
    # 1. Exact match
    if dataset in routing:
        return routing[dataset]
    # 2. Pattern match
    for pattern, indicator in routing.items():
        if "*" not in pattern:
            continue
        prefix, _, suffix = pattern.partition("*")
        if dataset.startswith(prefix) and dataset.endswith(suffix):
            return indicator
    # 3. Unknown
    return None


def classify_match(
    score_pct: float, indicator: str, config, framework: FrameworkIndicators,
    er_config: EntityResolutionConfig | None = None,
) -> tuple[str, str] | None:
    """Classify a match score into quality tier and specific indicator.

    Returns (match_quality, resolved_indicator) or None if below discard threshold.
    - match_quality: "confirmed" | "needs_review"
    - resolved_indicator: For the sanctions base indicator, refined via
      framework.sanctions_refinement_map. All other indicators preserved as-is.
    """
    er_config = er_config or load_entity_resolution_config()

    # Select thresholds based on indicator type (PEP uses stricter thresholds)
    if indicator in framework.pep_indicators:
        thresholds = config.pep_thresholds
    else:
        thresholds = er_config.thresholds

    if score_pct < thresholds.discard_below:
        return None  # discard

    if score_pct >= thresholds.confirmed:
        quality = "confirmed"
    else:
        quality = "needs_review"

    # Only the sanctions base indicator gets refined to score-based sub-indicators.
    # BIS, MDB, etc. stay as-is to preserve distinct indicator identity.
    if indicator == framework.sanctions_base_indicator:
        if score_pct >= 99:
            resolved = framework.sanctions_refinement_map["exact"]
        elif score_pct >= er_config.thresholds.confirmed:
            resolved = framework.sanctions_refinement_map["fuzzy_high"]
        else:
            resolved = framework.sanctions_refinement_map["fuzzy_partial"]
    else:
        resolved = indicator

    return (quality, resolved)


class ScreenEntityTool(ToolBase[ScreenEntityInput, ScreenEntityData]):
    input_model = ScreenEntityInput
    source_id = "screening"
    name = "screen_entity"
    description = (
        "Screen entity and persons against sanctions lists and PEP datasets. "
        "Uses OpenSanctions as primary source with XML fallback."
    )

    def __init__(self, client: httpx.AsyncClient, ref_data=None) -> None:
        self._client = client
        self._opensanctions = OpenSanctionsMatchTool(client)
        self._xml = ScreenSanctionsFilesTool()  # No args -- uses module-level index
        self._ref_data = ref_data  # Optional ReferenceDataProvider: needed for UFLPA curated fallback

    async def run(self, inp: ScreenEntityInput) -> ToolResult[ScreenEntityData]:
        try:
            return await self._screen(inp)
        except Exception as exc:
            return self.failure(f"Screening failed: {exc}")

    async def _screen(self, inp: ScreenEntityInput) -> ToolResult[ScreenEntityData]:
        config = load_screening_config()
        framework = load_framework_indicators()
        all_matches: list[ScreenEntityMatch] = []
        failed_sources: list[str] = []
        source_used = ""

        # 1. Screen primary entity via OpenSanctions
        opensanctions_ok = False
        opensanctions_result = await self._screen_via_opensanctions(
            inp.name, inp.schema_, inp.country, config, framework, role=""
        )
        if opensanctions_result is not None:
            opensanctions_ok = True
            all_matches.extend(opensanctions_result)
            source_used = "opensanctions"

        # 2. If OpenSanctions failed, try XML fallback
        if not opensanctions_ok:
            logger.warning("OpenSanctions unavailable, falling back to XML screening")
            xml_result = await self._screen_via_xml(inp.name, inp.schema_, config, framework)
            if xml_result is not None:
                all_matches.extend(xml_result)
                source_used = "xml_fallback"
            else:
                failed_sources.append("opensanctions")
                failed_sources.append("sanctions_xml")
                return self.failure(
                    "Both OpenSanctions and XML sanctions screening failed. "
                    "Cannot complete sanctions check."
                )

            # 2b. UFLPA curated fallback -- only when OpenSanctions was unavailable
            if self._ref_data is not None:
                try:
                    from srmf.tools.forced_labor import CheckUflpaTool
                    from srmf.tools.models import CheckUflpaInput
                    uflpa_tool = CheckUflpaTool(self._ref_data)
                    uflpa_result = await uflpa_tool.run(CheckUflpaInput(name=inp.name))
                    if uflpa_result.ok and uflpa_result.data and uflpa_result.data.found:
                        uflpa_data = uflpa_result.data
                        uflpa_indicator = resolve_indicator("us_dhs_uflpa", config.dataset_routing)
                        if uflpa_indicator is not None:
                            all_matches.append(ScreenEntityMatch(
                                source_entity_id="",
                                matched_name=uflpa_data.matched_entity or "",
                                query_name=inp.name,
                                score=float(uflpa_data.score or 0),
                                indicator=uflpa_indicator,
                                match_quality=uflpa_data.match_status or "needs_review",
                                source_id="uflpa_curated",
                                datasets=["uflpa"],
                                role="",
                            ))
                except Exception as exc:
                    logger.warning("UFLPA curated fallback failed: %s", exc)

        # 3. Screen persons in parallel (if provided)
        persons_screened = 0
        persons_failed = 0
        if inp.persons:
            person_matches, p_screened, p_failed = await self._screen_persons(
                inp.persons, inp.country, config, framework
            )
            all_matches.extend(person_matches)
            persons_screened = p_screened
            persons_failed = p_failed
            if p_failed > 0:
                failed_sources.append(f"person_screening({p_failed}_failed)")

        # 4. Apply fuzzy cap (1 per indicator for needs_review sanctions)
        all_matches = self._apply_fuzzy_cap(all_matches, config, framework)

        # 5. Dedup across sources
        all_matches = self._dedup_matches(all_matches, config)

        # 6. Build summary
        summary = self._build_summary(all_matches, persons_screened, persons_failed, framework)

        return self.success(ScreenEntityData(
            matches=all_matches,
            summary=summary,
            failed_sources=failed_sources,
            source_used=source_used,
        ))

    async def _screen_via_opensanctions(
        self, name: str, schema: str, country: str, config,
        framework: FrameworkIndicators, role: str = "",
    ) -> list[ScreenEntityMatch] | None:
        """Screen a single name via OpenSanctions. Returns None on OpenSanctions failure."""
        try:
            opensanctions_inp = OpenSanctionsMatchInput(name=name, schema_=schema, country=country)
            result = await self._opensanctions.run(opensanctions_inp)
        except Exception as exc:
            logger.error("OpenSanctions call failed: %s", exc)
            return None

        if not result.ok:
            logger.warning("OpenSanctions returned error: %s", result.error)
            return None

        if result.data is None:
            logger.warning("OpenSanctions returned ok=True but data is None")
            return None

        matches: list[ScreenEntityMatch] = []
        routing = config.dataset_routing

        for ym in result.data.matches:
            score_pct = ym.score * 100  # OpenSanctions returns 0.0-1.0

            # Group datasets by resolved indicator to emit one match per distinct indicator
            indicator_datasets: dict[str, list[str]] = {}
            for dataset in ym.datasets:
                indicator = resolve_indicator(dataset, routing)
                if indicator is None:
                    logger.warning("Unknown dataset '%s', skipping", dataset)
                    continue
                indicator_datasets.setdefault(indicator, []).append(dataset)

            # Emit one match per distinct indicator
            for indicator, ds_list in indicator_datasets.items():
                classification = classify_match(score_pct, indicator, config, framework)
                if classification is None:
                    continue  # below discard threshold

                quality, resolved_indicator = classification

                matches.append(ScreenEntityMatch(
                    source_entity_id=ym.opensanctions_id,
                    matched_name=ym.name,
                    query_name=name,
                    score=score_pct,
                    indicator=resolved_indicator,
                    match_quality=quality,
                    source_id="opensanctions",
                    datasets=ds_list,
                    role=role,
                ))

        return matches

    async def _screen_via_xml(
        self, name: str, schema: str, config, framework: FrameworkIndicators,
    ) -> list[ScreenEntityMatch] | None:
        """Screen via XML fallback. Returns None on failure."""
        entity_type = "Entity" if schema == "LegalEntity" else "Individual"
        xml_inp = ScreenSanctionsFilesInput(name=name, entity_type=entity_type)

        try:
            result = await self._xml.run(xml_inp)
        except Exception as exc:
            logger.error("XML screening failed: %s", exc)
            return None

        if not result.ok or result.data is None:
            return None

        matches: list[ScreenEntityMatch] = []
        # Route each XML list via config-driven xml_list_routing
        for list_key, routed_indicator in config.xml_list_routing.items():
            source_id = f"{list_key}_xml"
            list_matches = getattr(result.data, list_key, [])
            for sm in list_matches:
                # Classify using the score directly (XML scores are already 0-100)
                classification = classify_match(sm.score, routed_indicator, config, framework)
                if classification is None:
                    continue
                quality, resolved_indicator = classification

                matches.append(ScreenEntityMatch(
                    source_entity_id="",  # XML doesn't always have stable IDs
                    matched_name=sm.matched_name,
                    query_name=name,
                    score=sm.score,
                    indicator=resolved_indicator,
                    match_quality=quality,
                    source_id=source_id,
                    datasets=[list_key],
                    role="",
                ))

        return matches

    async def _screen_persons(
        self, persons, entity_country: str, config,
        framework: FrameworkIndicators,
    ) -> tuple[list[ScreenEntityMatch], int, int]:
        """Screen all persons in parallel. Returns (matches, screened_count, failed_count).

        Each person is screened via OpenSanctions first. If OpenSanctions fails for a person,
        falls back to XML screening for that person (same pattern as primary entity).
        """
        async def _screen_one(person) -> tuple[list[ScreenEntityMatch] | None, str]:
            country = person.country if person.country else entity_country
            # Try OpenSanctions first
            result = await self._screen_via_opensanctions(
                person.name, "Person", country, config, framework, role=person.role,
            )
            if result is not None:
                return result, "opensanctions"
            # OpenSanctions failed for this person -- try XML fallback
            logger.warning("OpenSanctions failed for person '%s', trying XML fallback", person.name)
            xml_result = await self._screen_via_xml(person.name, "Person", config, framework)
            if xml_result is not None:
                # Stamp role onto XML matches (XML path doesn't set role)
                stamped = []
                for m in xml_result:
                    stamped.append(ScreenEntityMatch(
                        source_entity_id=m.source_entity_id,
                        matched_name=m.matched_name,
                        query_name=m.query_name,
                        score=m.score,
                        indicator=m.indicator,
                        match_quality=m.match_quality,
                        source_id=m.source_id,
                        datasets=m.datasets,
                        role=person.role,
                    ))
                return stamped, "xml_fallback"
            # Both failed
            return None, "both_failed"

        results = await asyncio.gather(
            *[_screen_one(p) for p in persons],
            return_exceptions=True,
        )

        all_person_matches: list[ScreenEntityMatch] = []
        screened = 0
        failed = 0
        for i, res in enumerate(results):
            if isinstance(res, Exception):
                logger.error("Person screening failed for %s: %s", persons[i].name, res)
                failed += 1
            else:
                matches, source = res
                if matches is None:
                    logger.warning(
                        "Person screening returned None for %s (both OpenSanctions and XML failed)",
                        persons[i].name,
                    )
                    failed += 1
                else:
                    all_person_matches.extend(matches)
                    screened += 1

        return all_person_matches, screened, failed

    def _apply_fuzzy_cap(
        self, matches: list[ScreenEntityMatch], config,
        framework: FrameworkIndicators,
    ) -> list[ScreenEntityMatch]:
        """Cap needs_review matches to 1 per indicator (best score wins).

        Cap applies only to sanctions-family indicators, NOT to PEPs or INTERPOL.
        Groups by indicator (the stable key), not by dataset or source_id.
        """
        sanctions_indicators = framework.sanctions_family_indicators

        confirmed = [m for m in matches if m.match_quality == "confirmed"]
        review = [m for m in matches if m.match_quality == "needs_review"]
        non_sanctions_review = [m for m in review if m.indicator not in sanctions_indicators]
        sanctions_review = [m for m in review if m.indicator in sanctions_indicators]

        # Group sanctions review by indicator (stable key)
        best_per_indicator: dict[str, ScreenEntityMatch] = {}
        for m in sanctions_review:
            if m.indicator not in best_per_indicator or m.score > best_per_indicator[m.indicator].score:
                best_per_indicator[m.indicator] = m

        return confirmed + non_sanctions_review + list(best_per_indicator.values())

    def _dedup_matches(
        self, matches: list[ScreenEntityMatch], config,
    ) -> list[ScreenEntityMatch]:
        """Remove duplicate matches (same entity across OpenSanctions and XML sources).

        Dedup key depends on config.sanctions_dedup:
        - "per_list": dedup within each list (same matched_name + same indicator + same dataset)
        - "merged": dedup across lists (same matched_name + same indicator regardless of dataset)
        """
        if config.sanctions_dedup == "merged":
            seen: set[str] = set()
            deduped: list[ScreenEntityMatch] = []
            for m in matches:
                key = f"{m.query_name}|{m.matched_name}|{m.indicator}"
                if key not in seen:
                    seen.add(key)
                    deduped.append(m)
            return deduped
        else:  # per_list (default)
            seen_keys: set[str] = set()
            deduped_list: list[ScreenEntityMatch] = []
            for m in matches:
                ds = m.datasets[0] if m.datasets else ""
                key = f"{m.query_name}|{m.matched_name}|{ds}|{m.indicator}"
                if key not in seen_keys:
                    seen_keys.add(key)
                    deduped_list.append(m)
            return deduped_list

    def _build_summary(
        self, matches: list[ScreenEntityMatch], persons_screened: int,
        persons_failed: int, framework: FrameworkIndicators,
    ) -> ScreenEntitySummary:
        confirmed = [m for m in matches if m.match_quality == "confirmed"]
        review = [m for m in matches if m.match_quality == "needs_review"]

        sanctions_indicators = framework.sanctions_family_indicators

        # any_sanctions_hit: True if ANY sanctions match exists (confirmed OR needs_review)
        any_sanctions = any(m.indicator in sanctions_indicators for m in matches)
        # any_sanctions_confirmed: True only if a CONFIRMED sanctions match exists
        any_sanctions_confirmed = any(
            m.indicator in sanctions_indicators for m in confirmed
        )
        pep_hit = any(
            m.indicator in framework.pep_indicators and m.match_quality == "confirmed"
            for m in matches
        )
        interpol_hit = any(
            m.indicator in framework.interpol_indicators and m.match_quality == "confirmed"
            for m in matches
        )

        return ScreenEntitySummary(
            any_sanctions_hit=any_sanctions,
            any_sanctions_confirmed=any_sanctions_confirmed,
            confirmed_count=len(confirmed),
            review_count=len(review),
            pep_hit=pep_hit,
            interpol_hit=interpol_hit,
            persons_screened=persons_screened,
            persons_failed=persons_failed,
        )
