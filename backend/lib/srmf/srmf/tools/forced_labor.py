from __future__ import annotations

import json
from pathlib import Path

import pycountry

from srmf.interfaces import ReferenceDataProvider
from srmf.settings import PathSettings
from srmf.tools.base import ToolBase, ToolResult
from srmf.tools.models import (
    CheckForcedLaborData,
    CheckForcedLaborInput,
    CheckUflpaData,
    CheckUflpaInput,
    MatchedGood,
)

_CONFIG_DIR = PathSettings().config_dir
_sector_mapping_cache: dict[str, dict[str, list[str]]] = {}


def _load_sector_mapping(config_dir: Path | None = None) -> dict[str, list[str]]:
    resolved = config_dir or _CONFIG_DIR
    key = str(resolved)
    if key not in _sector_mapping_cache:
        path = resolved / "sector_goods_mapping.json"
        with open(path) as f:
            _sector_mapping_cache[key] = json.load(f)
    return _sector_mapping_cache[key]


class CheckForcedLaborTool(ToolBase[CheckForcedLaborInput, CheckForcedLaborData]):
    input_model = CheckForcedLaborInput
    source_id = "ilab"
    name = "check_forced_labor"
    description = (
        "Check DOL ILAB list for forced/child labor goods by country and sector."
    )

    def __init__(self, ref_data: ReferenceDataProvider) -> None:
        self._ref_data = ref_data

    async def run(self, inp: CheckForcedLaborInput) -> ToolResult[CheckForcedLaborData]:
        # 1. Convert ISO-2 to country name
        c = pycountry.countries.get(alpha_2=inp.country.upper())
        if c is None:
            return self.failure(f"Invalid ISO-2 country code: {inp.country}")
        country_name = getattr(c, "common_name", None) or c.name

        # 2. Get ILAB data for this country
        ilab = await self._ref_data.ilab()
        country_goods = ilab.search(country_name)

        if not country_goods:
            return self.success(CheckForcedLaborData(ilab_match=False))

        # 3. Load sector mapping and filter
        mapping = _load_sector_mapping()
        allowed = set(g.lower() for g in mapping.get(inp.sector.lower(), []))

        if not allowed:
            return self.success(CheckForcedLaborData(ilab_match=False))

        # 4. Filter goods by sector
        matched = [g for g in country_goods if g["good"].lower() in allowed]

        if not matched:
            return self.success(CheckForcedLaborData(ilab_match=False))

        # 5. Build MatchedGood list
        matched_goods = [
            MatchedGood(
                good=g["good"],
                child_labor=g.get("child_labor", False),
                forced_labor=g.get("forced_labor", False),
            )
            for g in matched
        ]

        # 6. Aggregate flags
        child_labor = any(g.child_labor for g in matched_goods)
        forced_labor = any(g.forced_labor for g in matched_goods)

        return self.success(
            CheckForcedLaborData(
                ilab_match=True,
                matched_goods=matched_goods,
                child_labor=child_labor,
                forced_labor=forced_labor,
            )
        )


class CheckUflpaTool(ToolBase[CheckUflpaInput, CheckUflpaData]):
    input_model = CheckUflpaInput
    source_id = "uflpa"
    name = "check_uflpa"
    description = "Check an entity name against the UFLPA Entity List using fuzzy matching."

    def __init__(self, ref_data: ReferenceDataProvider) -> None:
        self._ref_data = ref_data

    async def run(self, inp: CheckUflpaInput) -> ToolResult[CheckUflpaData]:
        try:
            from thefuzz import fuzz

            uflpa = await self._ref_data.uflpa()
            best_score = 0
            best_entity = None

            for entry_name, entity in uflpa.names():
                score = fuzz.token_sort_ratio(inp.name.lower(), entry_name.lower())
                if score > best_score:
                    best_score = score
                    best_entity = entity

            if best_score >= 80:
                match_status = "confirmed" if best_score >= 90 else "needs_review"
                return self.success(CheckUflpaData(
                    found=True,
                    matched_entity=best_entity["name"],
                    score=best_score,
                    basis=best_entity.get("basis"),
                    match_status=match_status,
                ))
            return self.success(CheckUflpaData(found=False))
        except Exception as e:
            return self.failure(str(e))
