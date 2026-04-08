"""Screening match disposition tool.

Forces the identity agent to explicitly resolve each needs_review screening
match. When a match is confirmed as a subsidiary, the tool auto-adds it to
the entity profile using the exact OpenSanctions name (not a translated or
web-sourced variant), ensuring the post-agent subsidiary screening can
re-query OpenSanctions with the correct name.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from srmf.interfaces import AssessmentStore
from srmf.tools.base import ToolBase, ToolResult
from srmf.tools.models import (
    ResolveScreeningMatchInput,
    ResolveScreeningMatchData,
)

logger = logging.getLogger(__name__)


class ResolveScreeningMatchTool(
    ToolBase[ResolveScreeningMatchInput, ResolveScreeningMatchData],
):
    input_model = ResolveScreeningMatchInput
    source_id = "store"
    name = "resolve_screening_match"
    description = (
        "Resolve a needs_review screening match. REQUIRED for every needs_review "
        "match before you stop. disposition: confirmed_subsidiary (match is a "
        "subsidiary of the assessed entity), confirmed_same_entity (match IS the "
        "assessed entity), rejected (match is unrelated), unresolved (cannot determine)."
    )

    def __init__(self, store: AssessmentStore, supplier_country: str = "") -> None:
        self._store = store
        self._supplier_country = supplier_country

    async def run(
        self, inp: ResolveScreeningMatchInput,
    ) -> ToolResult[ResolveScreeningMatchData]:
        entity_id = inp.opensanctions_id

        # Find the matching screening entry in entity_profile
        profile = await self._store.entity_profile() or {}
        screening = profile.get("screening") or {}
        matches = screening.get("matches", [])

        target = None
        for m in matches:
            if m.get("opensanctions_id") == entity_id:
                target = m
                break

        if target is None:
            return self.failure(
                f"No screening match with opensanctions_id={entity_id}. "
                f"Available IDs: {[m.get('opensanctions_id') for m in matches]}"
            )

        if target.get("match_status") != "needs_review":
            return self.success(ResolveScreeningMatchData(
                resolved=True,
                opensanctions_id=entity_id,
                disposition=inp.disposition,
                subsidiary_added=False,
                finding_updated=False,
            ))

        subsidiary_added = False
        finding_updated = False
        matched_name = target.get("name", "")

        if inp.disposition == "confirmed_subsidiary":
            # Auto-add subsidiary using the EXACT OpenSanctions name
            subsidiaries = profile.get("subsidiaries", [])
            already_present = any(
                s.get("name") == matched_name for s in subsidiaries
            )
            if not already_present:
                subsidiaries.append({
                    "name": matched_name,
                    "entity_type": "Subsidiary",
                    "country": self._supplier_country or profile.get("hq_country", ""),
                    "address": "",
                    "officers": [],
                    "source": "opensanctions_disposition",
                })
                profile["subsidiaries"] = subsidiaries
                subsidiary_added = True

            # Update match status to confirmed
            target["match_status"] = "confirmed"
            self._recompute_screening_counts(screening)
            await self._store.save_entity_profile(profile)

            # Update the corresponding finding if it exists
            finding_updated = await self._update_finding(entity_id, "confirmed")

        elif inp.disposition == "confirmed_same_entity":
            target["match_status"] = "confirmed"
            self._recompute_screening_counts(screening)
            await self._store.save_entity_profile(profile)
            finding_updated = await self._update_finding(entity_id, "confirmed")

        elif inp.disposition == "rejected":
            target["match_status"] = "rejected"
            self._recompute_screening_counts(screening)
            await self._store.save_entity_profile(profile)
            finding_updated = await self._update_finding(entity_id, "rejected")

        else:  # unresolved
            pass  # leave as needs_review

        # Persist the disposition record for audit trail
        await self._store.persist("screening_dispositions", entity_id, {
            "opensanctions_id": entity_id,
            "matched_name": matched_name,
            "disposition": inp.disposition,
            "reasoning": inp.reasoning,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })

        logger.info(
            "Screening match %s (%s) dispositioned as %s: %s",
            entity_id, matched_name, inp.disposition, inp.reasoning,
        )

        return self.success(ResolveScreeningMatchData(
            resolved=True,
            opensanctions_id=entity_id,
            disposition=inp.disposition,
            subsidiary_added=subsidiary_added,
            finding_updated=finding_updated,
        ))

    async def _update_finding(self, entity_id: str, new_status: str) -> bool:
        """Update all opensanctions findings matching this entity ID."""
        all_findings = await self._store.fetch_all("findings")
        updated = False
        for fid, finding in all_findings.items():
            raw = finding.get("raw_data", {})
            if raw.get("opensanctions_id") == entity_id:
                finding["status"] = new_status
                await self._store.persist("findings", fid, finding)
                updated = True
        return updated

    @staticmethod
    def _recompute_screening_counts(screening: dict) -> None:
        """Recompute confirmed_count, review_count, needs_human_review."""
        matches = screening.get("matches", [])
        confirmed = sum(1 for m in matches if m.get("match_status") == "confirmed")
        review = sum(1 for m in matches if m.get("match_status") == "needs_review")
        screening["confirmed_count"] = confirmed
        screening["review_count"] = review
        screening["needs_human_review"] = review > 0
