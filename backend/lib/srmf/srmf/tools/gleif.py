from __future__ import annotations

import asyncio
import re

import httpx
from thefuzz import fuzz

from srmf.config import GLEIF_API_URL
from srmf.http import fetch
from srmf.tools.base import ToolBase, ToolResult
from srmf.tools.entity_config import EntityResolutionConfig, load_entity_resolution_config
from srmf.tools.models import GleifAddress, GleifCandidate, GleifLookupData, GleifLookupInput

# Common legal form abbreviations -> full form (for similarity normalization)
_LEGAL_FORMS: dict[str, str] = {
    "ag": "aktiengesellschaft",
    "gmbh": "gesellschaft mit beschränkter haftung",
    "sa": "société anonyme",
    "bv": "besloten vennootschap",
    "nv": "naamloze vennootschap",
    "ltd": "limited",
    "plc": "public limited company",
    "se": "societas europaea",
    "inc": "incorporated",
    "corp": "corporation",
    "llc": "limited liability company",
    "srl": "società a responsabilità limitata",
    "spa": "società per azioni",
    "sarl": "société à responsabilité limitée",
    "as": "aksjeselskap",
    "ab": "aktiebolag",
    "oy": "osakeyhtiö",
    "kk": "kabushiki kaisha",
    "co": "company",
}

# Pattern to strip trailing legal suffixes for the base-name query
_LEGAL_SUFFIX_RE = re.compile(
    r"\s+(?:" + "|".join(re.escape(k) for k in sorted(_LEGAL_FORMS, key=len, reverse=True)) + r")\.?\s*$",
    re.IGNORECASE,
)


def _normalize_legal(name: str) -> str:
    """Expand legal form abbreviations for better similarity comparison."""
    tokens = name.lower().split()
    out = []
    for t in tokens:
        cleaned = re.sub(r"[^a-zäöüßéèàô]", "", t)
        if cleaned in _LEGAL_FORMS:
            out.append(_LEGAL_FORMS[cleaned])
        else:
            out.append(t)
    return " ".join(out)


def _strip_legal_suffix(name: str) -> str | None:
    """Strip trailing legal form suffix. Returns None if no suffix found."""
    stripped = _LEGAL_SUFFIX_RE.sub("", name).strip()
    return stripped if stripped != name.strip() else None


def _name_similarity(query: str, candidate: str) -> int:
    """Compute name similarity with legal form normalization."""
    return fuzz.token_sort_ratio(_normalize_legal(query), _normalize_legal(candidate))


def _rank_candidates(
    records: list[dict],
    query_name: str,
    country: str,
    status_priority: list[str],
) -> list[tuple[dict, int]]:
    """Rank GLEIF records by name similarity, then status, then country match.

    Returns list of (record, similarity_score) sorted best-first.
    """
    scored: list[tuple[dict, int, int, int]] = []
    for rec in records:
        attrs = rec.get("attributes", {})
        entity = attrs.get("entity", {})
        legal_name = entity.get("legalName", {}).get("name", "")
        reg_status = attrs.get("registration", {}).get("status", "")
        entity_country = entity.get("legalAddress", {}).get("country", "")

        sim = _name_similarity(query_name, legal_name)

        try:
            status_rank = status_priority.index(reg_status)
        except ValueError:
            status_rank = len(status_priority)

        country_rank = 0 if entity_country.upper() == country.upper() else 1

        scored.append((rec, sim, status_rank, country_rank))

    # Sort: highest similarity first, then best status, then country match
    scored.sort(key=lambda x: (-x[1], x[2], x[3]))
    return [(rec, sim) for rec, sim, _, _ in scored]


async def _query_gleif(
    client: httpx.AsyncClient,
    name_filter: str,
    country: str,
    page_size: int,
) -> list[dict]:
    """Run a single GLEIF API query, returning records or empty list on failure."""
    params = {
        "filter[entity.legalName]": name_filter,
        "filter[entity.legalAddress.country]": country.upper(),
        "page[size]": str(page_size),
    }
    try:
        resp = await fetch(client, "GET", GLEIF_API_URL, params=params)
        if resp.status_code == 200:
            return resp.json().get("data", [])
    except Exception:
        pass
    return []


class GleifLookupTool(ToolBase[GleifLookupInput, GleifLookupData]):
    input_model = GleifLookupInput
    source_id = "gleif"
    name = "gleif_lookup"
    description = "Look up a legal entity in the GLEIF LEI registry by name and country."

    def __init__(self, client: httpx.AsyncClient, er_config: EntityResolutionConfig | None = None) -> None:
        self._client = client
        self._er_config = er_config

    async def run(self, inp: GleifLookupInput) -> ToolResult[GleifLookupData]:
        config = self._er_config or load_entity_resolution_config()
        page_size = config.max_candidates_per_source

        # --- Dual query: exact name + base name (suffix stripped) ---
        # Base-name query uses larger page to find the real entity among
        # subsidiaries/funds that share the name prefix (e.g., "Siemens" returns
        # 100+ results; we need enough to catch "Siemens Aktiengesellschaft").
        base_name = _strip_legal_suffix(inp.name)
        base_page_size = max(page_size, 20)
        queries = [_query_gleif(self._client, inp.name, inp.country, page_size)]
        if base_name and base_name != inp.name:
            queries.append(_query_gleif(self._client, base_name, inp.country, base_page_size))

        results = await asyncio.gather(*queries, return_exceptions=True)

        # Merge and deduplicate by LEI
        seen_leis: set[str] = set()
        all_records: list[dict] = []
        for result in results:
            if isinstance(result, BaseException):
                continue
            for rec in result:
                lei = rec.get("attributes", {}).get("lei", "")
                if lei and lei not in seen_leis:
                    seen_leis.add(lei)
                    all_records.append(rec)

        if not all_records:
            return self.success(GleifLookupData(
                found=False,
                ownership_status="not_applicable",
                indicator_hints=["T1_NO_LEI", "T1_NO_BO"],
                suggested_followup=f"Search web for ownership disclosures for {inp.name}",
            ))

        # Rank by name similarity FIRST, then limit — so the best match
        # isn't lost to an arbitrary page-order cut.
        ranked = _rank_candidates(
            all_records, inp.name, inp.country, config.gleif_status_priority,
        )

        # Limit to top candidates after ranking
        ranked = ranked[:page_size]

        # Build candidates list
        candidates: list[GleifCandidate] = []
        for rec, sim in ranked:
            rec_attrs = rec.get("attributes", {})
            rec_entity = rec_attrs.get("entity", {})
            rec_addr = rec_entity.get("legalAddress", {})
            rec_reg = rec_attrs.get("registration", {})
            candidates.append(GleifCandidate(
                lei=rec_attrs.get("lei", ""),
                legal_name=rec_entity.get("legalName", {}).get("name", ""),
                address=GleifAddress(
                    country=rec_addr.get("country", ""),
                    city=rec_addr.get("city", ""),
                ),
                status=rec_reg.get("status"),
                parent_lei=None,
            ))

        # Check best match quality against minimum threshold
        best_rec, best_sim = ranked[0]

        if best_sim < config.thresholds.discard_below:
            # Best candidate is below similarity threshold — reject match but
            # still surface candidates so the LLM identity agent can review.
            top_names = [f"{c.legal_name} (LEI: {c.lei})" for c in candidates[:3]]
            return self.success(GleifLookupData(
                found=False,
                ownership_status="not_applicable",
                indicator_hints=["T1_NO_LEI", "T1_NO_BO"],
                candidates=candidates,
                best_match_score=best_sim,
                suggested_followup=(
                    f"GLEIF returned results for '{inp.name}' but best match similarity "
                    f"was {best_sim}% (threshold: {config.thresholds.discard_below}%). "
                    f"Top candidates: {'; '.join(top_names)}. "
                    f"Search web for ownership disclosures for {inp.name}."
                ),
            ))

        # Check for ambiguity
        ambiguous = False
        if len(ranked) > 1:
            _, second_sim = ranked[1]
            margin = config.disambiguation.score_margin
            if best_sim - second_sim <= margin:
                ambiguous = True

        # Select best record for detailed resolution
        best = best_rec
        attrs = best.get("attributes", {})
        entity = attrs.get("entity", {})
        registration = attrs.get("registration", {})
        legal_address = entity.get("legalAddress", {})

        result_data = GleifLookupData(
            found=True,
            best_match_score=best_sim,
            lei=attrs.get("lei"),
            legal_name=entity.get("legalName", {}).get("name"),
            address=GleifAddress(
                country=legal_address.get("country", ""),
                city=legal_address.get("city", ""),
            ),
            status=registration.get("status"),
            candidates=candidates,
        )

        # If ambiguous, flag for LLM disambiguation via sector context
        if ambiguous:
            top_names = [f"{c.legal_name} (LEI: {c.lei}, {c.address.city})"
                         for c in candidates[:5]]
            result_data.suggested_followup = (
                f"Multiple GLEIF matches for '{inp.name}' with similar names. "
                f"Use sector knowledge to pick the correct entity. Candidates: "
                + "; ".join(top_names)
            )

        # --- Parent LEI resolution and ownership transparency check ---
        dp_links = (
            best.get("relationships", {})
            .get("direct-parent", {})
            .get("links", {})
        )

        parent_url = dp_links.get("relationship-record") or dp_links.get(
            "lei-record"
        )

        if parent_url and "reporting-exception" not in parent_url:
            try:
                parent_resp = await fetch(self._client, "GET", parent_url)
                if parent_resp.status_code == 200:
                    parent_body = parent_resp.json()
                    end_node = (
                        parent_body.get("data", {})
                        .get("attributes", {})
                        .get("relationship", {})
                        .get("endNode", {})
                    )
                    result_data.parent_lei = end_node.get("id")
            except Exception:
                pass

        # Ownership status determination
        if not dp_links:
            result_data.ownership_status = "unknown"
        elif "reporting-exception" in dp_links:
            result_data.ownership_status = "exempt"
            try:
                exc_url = dp_links["reporting-exception"]
                exc_resp = await fetch(self._client, "GET", exc_url)
                if exc_resp.status_code == 200:
                    exc_body = exc_resp.json()
                    result_data.reporting_exception_reason = (
                        exc_body.get("data", {})
                        .get("attributes", {})
                        .get("reason")
                    )
            except Exception:
                pass
        elif "relationship-record" in dp_links or "lei-record" in dp_links:
            result_data.ownership_status = "disclosed"
            if result_data.parent_lei and not result_data.parent_name:
                try:
                    lei_url = dp_links.get("lei-record")
                    if lei_url:
                        lei_resp = await fetch(self._client, "GET", lei_url)
                        if lei_resp.status_code == 200:
                            lei_body = lei_resp.json()
                            result_data.parent_name = (
                                lei_body.get("data", {})
                                .get("attributes", {})
                                .get("entity", {})
                                .get("legalName", {})
                                .get("name")
                            )
                except Exception:
                    pass
        else:
            result_data.ownership_status = "unknown"

        # Ultimate parent resolution
        up_links = (
            best.get("relationships", {})
            .get("ultimate-parent", {})
            .get("links", {})
        )
        up_url = up_links.get("relationship-record") or up_links.get("lei-record")
        if up_url and "reporting-exception" not in up_url:
            try:
                up_resp = await fetch(self._client, "GET", up_url)
                if up_resp.status_code == 200:
                    up_body = up_resp.json()
                    end_node = (
                        up_body.get("data", {})
                        .get("attributes", {})
                        .get("relationship", {})
                        .get("endNode", {})
                    )
                    result_data.ultimate_parent_lei = end_node.get("id")
                    up_lei_url = up_links.get("lei-record")
                    if up_lei_url:
                        up_lei_resp = await fetch(self._client, "GET", up_lei_url)
                        if up_lei_resp.status_code == 200:
                            up_lei_body = up_lei_resp.json()
                            result_data.ultimate_parent_name = (
                                up_lei_body.get("data", {})
                                .get("attributes", {})
                                .get("entity", {})
                                .get("legalName", {})
                                .get("name")
                            )
            except Exception:
                pass

        # Set indicator hints for ownership transparency
        if result_data.ownership_status == "unknown":
            result_data.indicator_hints = ["T1_NO_BO"]
            if not result_data.suggested_followup:
                result_data.suggested_followup = (
                    f"Search web for ownership disclosures for {inp.name}"
                )

        return self.success(result_data)
