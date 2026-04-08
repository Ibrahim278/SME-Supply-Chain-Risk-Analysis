from __future__ import annotations

import httpx

from srmf.http import fetch
from srmf.settings import ServiceUrls
from srmf.tools.base import ToolBase, ToolResult
from srmf.tools.entity_config import EntityResolutionConfig, load_entity_resolution_config
from srmf.tools.models import (
    OpenSanctionsBatchMatchData,
    OpenSanctionsBatchMatchInput,
    OpenSanctionsBatchResult,
    OpenSanctionsMatch,
    OpenSanctionsMatchData,
    OpenSanctionsMatchInput,
)

# Default match URL for backward compat when no settings are provided
_DEFAULT_MATCH_URL = ServiceUrls().opensanctions_match_url


def _parse_matches(results: list, discard_threshold: int, max_candidates: int) -> tuple[list[OpenSanctionsMatch], int]:
    """Parse OpenSanctions result list into OpenSanctionsMatch objects. Shared by single and batch tools."""
    total = 0
    matches: list[OpenSanctionsMatch] = []
    for r in results:
        total += 1
        raw_score = r.get("score", 0.0)
        if raw_score * 100 < discard_threshold:
            continue

        topics = r.get("properties", {}).get("topics", [])

        score_basis: list[str] = []
        features = r.get("features", {})
        for feat_key, feat_val in features.items():
            if isinstance(feat_val, dict):
                feat_score = feat_val.get("score", 0.0)
            else:
                feat_score = feat_val
            if feat_score > 0:
                score_basis.append(feat_key)

        matches.append(
            OpenSanctionsMatch(
                opensanctions_id=r.get("id", ""),
                name=r.get("caption", ""),
                score=raw_score,
                score_basis=score_basis,
                datasets=r.get("datasets", []),
                topics=topics,
            )
        )

    return matches[:max_candidates], total


class OpenSanctionsMatchTool(ToolBase[OpenSanctionsMatchInput, OpenSanctionsMatchData]):
    input_model = OpenSanctionsMatchInput
    source_id = "opensanctions"
    name = "opensanctions_match"
    description = (
        "Screen an entity or person against OpenSanctions for sanctions, "
        "PEP, and watchlist matches."
    )

    def __init__(self, client: httpx.AsyncClient, match_url: str = "", er_config: EntityResolutionConfig | None = None) -> None:
        self._client = client
        self._match_url = match_url or _DEFAULT_MATCH_URL
        self._er_config = er_config

    async def run(self, inp: OpenSanctionsMatchInput) -> ToolResult[OpenSanctionsMatchData]:
        config = self._er_config or load_entity_resolution_config()

        payload = {
            "queries": {
                "q1": {
                    "schema": inp.schema_,
                    "properties": {
                        "name": [inp.name],
                        "country": [inp.country],
                    },
                }
            }
        }

        try:
            resp = await fetch(self._client, "POST", self._match_url, json=payload)
        except Exception as exc:
            return self.failure(f"OpenSanctions API error: {exc}")

        if resp.status_code != 200:
            return self.failure(f"OpenSanctions API returned {resp.status_code}")

        body = resp.json()
        q1 = body.get("responses", {}).get("q1", {})
        results = q1.get("results", [])
        total_raw = q1.get("total", {}).get("value", 0)

        matches, _ = _parse_matches(
            results, config.thresholds.discard_below, config.max_candidates_per_source,
        )

        return self.success(
            OpenSanctionsMatchData(matches=matches, total_matches=total_raw)
        )


class OpenSanctionsBatchMatchTool(ToolBase[OpenSanctionsBatchMatchInput, OpenSanctionsBatchMatchData]):
    input_model = OpenSanctionsBatchMatchInput
    source_id = "opensanctions"
    name = "opensanctions_batch_match"
    description = (
        "Batch screen up to 20 entities/persons against OpenSanctions in one API call. "
        "More efficient than calling opensanctions_match repeatedly."
    )

    def __init__(self, client: httpx.AsyncClient, match_url: str = "", er_config: EntityResolutionConfig | None = None) -> None:
        self._client = client
        self._match_url = match_url or _DEFAULT_MATCH_URL
        self._er_config = er_config

    async def run(self, inp: OpenSanctionsBatchMatchInput) -> ToolResult[OpenSanctionsBatchMatchData]:
        config = self._er_config or load_entity_resolution_config()

        # Build multi-query payload: q0, q1, q2, ...
        queries: dict[str, dict] = {}
        for i, q in enumerate(inp.queries):
            queries[f"q{i}"] = {
                "schema": q.schema_,
                "properties": {
                    "name": [q.name],
                    "country": [q.country],
                },
            }

        payload = {"queries": queries}

        try:
            resp = await fetch(self._client, "POST", self._match_url, json=payload)
        except Exception as exc:
            return self.failure(f"OpenSanctions API error: {exc}")

        if resp.status_code != 200:
            return self.failure(f"OpenSanctions API returned {resp.status_code}")

        body = resp.json()
        responses = body.get("responses", {})

        batch_results: list[OpenSanctionsBatchResult] = []
        for i, q in enumerate(inp.queries):
            qr = responses.get(f"q{i}", {})
            results = qr.get("results", [])
            total_raw = qr.get("total", {}).get("value", 0)

            matches, _ = _parse_matches(
                results, config.thresholds.discard_below, config.max_candidates_per_source,
            )

            batch_results.append(
                OpenSanctionsBatchResult(
                    name=q.name,
                    matches=matches,
                    total_matches=total_raw,
                )
            )

        return self.success(OpenSanctionsBatchMatchData(results=batch_results))
