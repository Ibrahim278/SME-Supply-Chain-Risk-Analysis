from __future__ import annotations

import pycountry

from srmf.interfaces import ReferenceDataProvider
from srmf.tools.base import ToolBase, ToolResult
from srmf.tools.models import (
    CountryIndexEntry,
    CountryIndicesData,
    CountryIndicesInput,
    WorldbankEsgData,
    WorldbankEsgInput,
)


class CountryIndicesTool(ToolBase[CountryIndicesInput, CountryIndicesData]):
    input_model = CountryIndicesInput
    source_id = "country_indices"
    name = "country_indices"
    description = (
        "Look up country-level risk indices (EPI, ITUC, GSI, TIP) by ISO-2 code."
    )

    _INDICATOR_HINTS = ["T4_LOW_EPI", "T6_ITUC", "T6_GSI", "T3_TIP"]

    def __init__(self, ref_data: ReferenceDataProvider) -> None:
        self._ref_data = ref_data

    async def run(self, inp: CountryIndicesInput) -> ToolResult[CountryIndicesData]:
        try:
            iso2 = inp.country_iso2.strip().upper()
            if len(iso2) != 2 or not iso2.isalpha() or pycountry.countries.get(alpha_2=iso2) is None:
                return self.failure(f"Invalid ISO-2 country code: {inp.country_iso2}")

            epi_idx = await self._ref_data.epi()
            ituc_idx = await self._ref_data.ituc()
            gsi_idx = await self._ref_data.gsi()
            tip_idx = await self._ref_data.tip()

            # EPI
            epi_val = epi_idx.score(iso2)
            epi_entry = CountryIndexEntry(value=epi_val, year=epi_idx.year) if epi_val is not None else None

            # ITUC
            ituc_val = ituc_idx.rating(iso2)
            ituc_entry = CountryIndexEntry(value=ituc_val, year=ituc_idx.year) if ituc_val is not None else None

            # GSI
            gsi_val = gsi_idx.prevalence(iso2)
            gsi_entry = CountryIndexEntry(value=gsi_val, year=gsi_idx.year) if gsi_val is not None else None

            # GSI govt_response
            gsi_country = gsi_idx.country(iso2)
            gsi_govt_response = gsi_country.get("govt_response_total") if gsi_country else None

            # TIP
            tip_val = tip_idx.tier(iso2)
            tip_entry = CountryIndexEntry(value=tip_val, year=tip_idx.year) if tip_val is not None else None

            return self.success(
                CountryIndicesData(
                    epi=epi_entry,
                    ituc=ituc_entry,
                    gsi=gsi_entry,
                    tip=tip_entry,
                    gsi_govt_response=gsi_govt_response,
                    indicator_hints=self._INDICATOR_HINTS,
                )
            )
        except Exception as e:
            return self.failure(str(e))


class WorldbankEsgTool(ToolBase[WorldbankEsgInput, WorldbankEsgData]):
    input_model = WorldbankEsgInput
    source_id = "worldbank_esg"
    name = "worldbank_esg"
    description = (
        "Fetch World Bank WGI governance indicators and child labor rate for a country."
    )

    _INDICATOR_HINTS = ["T5_WGI_LOW", "T6_CHILD_LABOR"]

    def __init__(self, ref_data: ReferenceDataProvider) -> None:
        self._ref_data = ref_data

    async def run(self, inp: WorldbankEsgInput) -> ToolResult[WorldbankEsgData]:
        try:
            iso2 = inp.country_iso2.strip().upper()
            if len(iso2) != 2 or not iso2.isalpha() or pycountry.countries.get(alpha_2=iso2) is None:
                return self.failure(f"Invalid ISO-2 country code: {inp.country_iso2}")

            wgi_idx = await self._ref_data.wgi()
            cl_idx = await self._ref_data.child_labor()

            wgi_data = wgi_idx.country(iso2)
            cl_data = cl_idx.country(iso2)

            # WGI processing
            wgi_indicators: dict[str, float] = {}
            wgi_avg: float | None = None
            wgi_year: int | None = None
            wgi_indicator_count: int | None = None

            if wgi_data is not None:
                wgi_year = wgi_data.get("latest_year")
                latest_vals = wgi_idx.latest_values(iso2)
                if latest_vals:
                    wgi_indicators = latest_vals
                    wgi_indicator_count = len(latest_vals)
                    # Use stored average for complete data, compute for partial
                    if wgi_indicator_count == 6:
                        wgi_avg = wgi_idx.wgi_avg(iso2)
                    else:
                        wgi_avg = sum(latest_vals.values()) / len(latest_vals)
                else:
                    wgi_indicator_count = 0
                    wgi_avg = wgi_data.get("wgi_avg")

            # Child labor processing
            child_labor_rate: float | None = None
            child_labor_year: int | None = None

            if cl_data is not None:
                child_labor_rate = cl_idx.rate(iso2)
                child_labor_year = cl_idx.latest_year(iso2)

            return self.success(
                WorldbankEsgData(
                    wgi_indicators=wgi_indicators,
                    wgi_avg=wgi_avg,
                    wgi_year=wgi_year,
                    wgi_indicator_count=wgi_indicator_count,
                    child_labor_rate=child_labor_rate,
                    child_labor_year=child_labor_year,
                    indicator_hints=self._INDICATOR_HINTS,
                )
            )
        except Exception as e:
            return self.failure(str(e))
