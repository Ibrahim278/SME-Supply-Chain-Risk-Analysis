"""File-based ReferenceDataProvider implementation.

Loads all 11 reference data sources from disk (curated JSON files, CSV files,
and sanctions XML paths).
"""
from __future__ import annotations

import asyncio
import csv
import json
from pathlib import Path
from typing import Any

from srmf.snapshots import ReferenceDataSnapshot, compute_snapshot_id
from srmf.models import (
    ChildLaborIndex,
    CpiData,
    EpiIndex,
    GsiIndex,
    IlabData,
    ItucIndex,
    ModernSlaveryUkData,
    TipIndex,
    UflpaData,
    WgiIndex,
)

_SANCTIONS_FILENAMES: dict[str, str] = {
    "ofac": "sdn_advanced.xml",
    "un": "consolidatedLegacyByPRN.xml",
    "eu": "eu_sanctions.xml",
    "uk": "uk_sanctions.xml",
}


class FileReferenceDataProvider:
    """Loads reference data from curated JSON/CSV files on disk.

    Satisfies the ReferenceDataProvider Protocol via structural subtyping.
    Results are cached after first load.
    """

    def __init__(self, data_dir: Path) -> None:
        self._data_dir = data_dir
        self._cache: dict[str, Any] = {}

    async def _load_json(self, path: Path) -> dict | list:
        text = await asyncio.to_thread(path.read_text)
        return json.loads(text)

    async def _acached(self, key: str, factory) -> Any:
        if key not in self._cache:
            self._cache[key] = await factory()
        return self._cache[key]

    async def cpi(self) -> CpiData:
        async def _factory() -> CpiData:
            return CpiData(await self._load_json(self._data_dir / "curated" / "cpi_data.json"))

        return await self._acached("cpi", _factory)

    async def ilab(self) -> IlabData:
        async def _factory() -> IlabData:
            return IlabData(await self._load_json(self._data_dir / "curated" / "ilab_goods.json"))

        return await self._acached("ilab", _factory)

    async def tip(self) -> TipIndex:
        async def _factory() -> TipIndex:
            return TipIndex(await self._load_json(self._data_dir / "curated" / "tip_tiers.json"))

        return await self._acached("tip", _factory)

    async def uflpa(self) -> UflpaData:
        async def _factory() -> UflpaData:
            return UflpaData(await self._load_json(self._data_dir / "curated" / "uflpa_entities.json"))

        return await self._acached("uflpa", _factory)

    async def wgi(self) -> WgiIndex:
        async def _factory() -> WgiIndex:
            return WgiIndex(await self._load_json(self._data_dir / "curated" / "wgi_scores.json"))

        return await self._acached("wgi", _factory)

    async def epi(self) -> EpiIndex:
        async def _factory() -> EpiIndex:
            return EpiIndex(await self._load_json(self._data_dir / "curated" / "epi_scores.json"))

        return await self._acached("epi", _factory)

    async def gsi(self) -> GsiIndex:
        async def _factory() -> GsiIndex:
            return GsiIndex(await self._load_json(self._data_dir / "curated" / "gsi_scores.json"))

        return await self._acached("gsi", _factory)

    async def ituc(self) -> ItucIndex:
        async def _factory() -> ItucIndex:
            return ItucIndex(await self._load_json(self._data_dir / "curated" / "ituc_ratings.json"))

        return await self._acached("ituc", _factory)

    async def child_labor(self) -> ChildLaborIndex:
        async def _factory() -> ChildLaborIndex:
            return ChildLaborIndex(
                await self._load_json(self._data_dir / "curated" / "wb_cl_rates.json")
            )

        return await self._acached("child_labor", _factory)

    async def sanctions_path(self, list_name: str) -> Path | None:
        filename = _SANCTIONS_FILENAMES.get(list_name)
        if not filename:
            return None
        path = self._data_dir / "cache" / filename
        exists = await asyncio.to_thread(path.exists)
        return path if exists else None

    async def modern_slavery_statements(self) -> ModernSlaveryUkData:
        async def _factory() -> ModernSlaveryUkData:
            ms_dir = self._data_dir / "uk_modern_slavery"

            def _read_csvs() -> ModernSlaveryUkData:
                if not ms_dir.exists():
                    return ModernSlaveryUkData([])
                records: list[dict] = []
                for csv_path in sorted(ms_dir.glob("StatementSummaries*.csv")):
                    with open(csv_path, newline="", encoding="utf-8-sig") as f:
                        for row in csv.DictReader(f):
                            records.append(dict(row))
                return ModernSlaveryUkData(records)

            return await asyncio.to_thread(_read_csvs)

        return await self._acached("modern_slavery_statements", _factory)

    async def resolve_snapshot(self) -> ReferenceDataSnapshot:
        """Resolve data paths and create a frozen snapshot.

        Resolves symlinks at call time via Path.resolve(). A symlink swap
        after this call does not affect the running assessment.
        CLI dev mode: version defaults to "dev" (no versions/ layout).
        """
        curated_dir = (self._data_dir / "curated").resolve()
        sanctions_dir = (self._data_dir / "cache").resolve()
        modern_slavery_dir = (self._data_dir / "uk_modern_slavery").resolve()

        snapshot_data = {
            "curated_version": "dev",
            "sanctions_version": "dev",
            "modern_slavery_version": "dev",
            "curated_dir": str(curated_dir),
            "sanctions_dir": str(sanctions_dir),
            "modern_slavery_dir": str(modern_slavery_dir),
        }
        snapshot_id = compute_snapshot_id(snapshot_data)

        return ReferenceDataSnapshot(
            curated_version="dev",
            sanctions_version="dev",
            modern_slavery_version="dev",
            curated_dir=curated_dir,
            sanctions_dir=sanctions_dir,
            modern_slavery_dir=modern_slavery_dir,
            snapshot_id=snapshot_id,
        )
