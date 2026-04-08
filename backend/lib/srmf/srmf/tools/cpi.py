from __future__ import annotations

from srmf.entity import country_iso3
from srmf.interfaces import ReferenceDataProvider
from srmf.tools.base import ToolBase, ToolResult
from srmf.tools.models import CpiLookupData, CpiLookupInput


class CpiLookupTool(ToolBase[CpiLookupInput, CpiLookupData]):
    input_model = CpiLookupInput
    source_id = "cpi"
    name = "cpi_lookup"
    description = "Look up the latest CPI (Corruption Perceptions Index) score for a country."

    _INDICATOR_HINTS = ["T5_CPI_INVERT", "T6_CPI"]

    def __init__(self, ref_data: ReferenceDataProvider) -> None:
        self._ref_data = ref_data

    async def run(self, inp: CpiLookupInput) -> ToolResult[CpiLookupData]:
        try:
            code = inp.country_iso2.strip()
            if len(code) != 2 or not code.isalpha():
                return self.failure(
                    f"Invalid ISO-2 country code: {inp.country_iso2}"
                )

            iso3 = country_iso3(code)
            if iso3 is None:
                # Valid-looking 2-letter code but not a recognized country
                return self.success(
                    CpiLookupData(
                        found=False,
                        indicator_hints=self._INDICATOR_HINTS,
                    )
                )

            cpi = await self._ref_data.cpi()
            record = cpi.latest(iso3.upper())

            if not record:
                return self.success(
                    CpiLookupData(
                        found=False,
                        indicator_hints=self._INDICATOR_HINTS,
                    )
                )

            return self.success(
                CpiLookupData(
                    found=True,
                    cpi_score=record.get("score"),
                    rank=record.get("rank"),
                    year=record.get("year"),
                    country=record.get("country"),
                    indicator_hints=self._INDICATOR_HINTS,
                )
            )
        except Exception as e:
            return self.failure(str(e))
