"""Run the scoring agent in isolation with real Hoshine findings from pipeline run.

Findings extracted from: logs/hoshine-silicon-industry-co-ltd_20260331_065259.log
Pipeline run: 20260331T065259-eb051f50

Usage:
    .venv/bin/python scripts/test_scoring_isolation.py
"""
from __future__ import annotations

import asyncio
import json
import logging
import sys
from dataclasses import dataclass
from pathlib import Path

# Ensure project root on sys.path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from srmf.agents.scoring_agent import run_scoring
from srmf.agents.state import initial_state
from srmf.models import PipelineInput, RiskFramework, SourceTrustCatalog
from srmf.providers.store import FileAssessmentStore
from srmf.snapshots import AssessmentConfigSnapshot
from srmf.tools.base import make_tool
from srmf.tools.findings import GetFindingsTool
from srmf.tools.scoring import (
    ApplyJudgmentOverridesTool,
    AssessConfidenceTool,
    CheckRedFlagsTool,
    SaveScoringOutcomeTool,
    ScoreAllThemesTool,
)

logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s %(name)s %(levelname)s %(message)s",
    handlers=[logging.StreamHandler()],
)

CONFIG_DIR = ROOT / "srmf" / "conf"
DATA_DIR = ROOT / "data"

# ---------------------------------------------------------------------------
# Real findings from Hoshine Silicon / CN / Electronics pipeline run
# Extracted from logs/hoshine-silicon-industry-co-ltd_20260331_065259.log
# Scoring agent get_findings call at 07:05:21 (line 585)
# ---------------------------------------------------------------------------
SYNTHETIC_FINDINGS: dict[str, dict] = {
    # -----------------------------------------------------------------------
    # Pre-compute country-level findings (deterministic, auto-mapped indicators)
    # -----------------------------------------------------------------------
    "cpi_country": {
        "finding_id": "cpi_country",
        "source_id": "cpi",
        "source_url": None,
        "source_domain": None,
        "source_tier": 2,
        "source_type": "curated",
        "theme_tags": ["T5", "T6"],
        "indicator_ids": ["T5_CPI_INVERT", "T6_CPI"],
        "category": "governance",
        "summary": "CPI score: 43 (rank 76, 2025)",
        "raw_data": {"cpi_score": 43, "cpi_rank": 76, "cpi_year": 2025},
        "confidence": 1.0,
        "timestamp": "2026-03-31T06:53:00.041920+00:00",
        "status": "confirmed",
    },
    "epi_country": {
        "finding_id": "epi_country",
        "source_id": "epi",
        "source_url": None,
        "source_domain": None,
        "source_tier": 2,
        "source_type": "curated",
        "theme_tags": ["T4"],
        "indicator_ids": ["T4_LOW_EPI"],
        "category": "country_context",
        "summary": "epi for CN: epi_score=35.4, year=2024",
        "raw_data": {"epi_score": 35.4, "year": 2024},
        "confidence": 1.0,
        "timestamp": "2026-03-31T06:53:00.041920+00:00",
        "status": "confirmed",
    },
    "ituc_country": {
        "finding_id": "ituc_country",
        "source_id": "ituc",
        "source_url": None,
        "source_domain": None,
        "source_tier": 2,
        "source_type": "curated",
        "theme_tags": ["T6"],
        "indicator_ids": ["T6_ITUC"],
        "category": "country_context",
        "summary": "ituc for CN: ituc_rating=5, year=2025",
        "raw_data": {"ituc_rating": 5, "year": 2025},
        "confidence": 1.0,
        "timestamp": "2026-03-31T06:53:00.041920+00:00",
        "status": "confirmed",
    },
    "gsi_country": {
        "finding_id": "gsi_country",
        "source_id": "gsi",
        "source_url": None,
        "source_domain": None,
        "source_tier": 2,
        "source_type": "curated",
        "theme_tags": ["T6"],
        "indicator_ids": ["T6_GSI"],
        "category": "country_context",
        "summary": "gsi for CN: gsi_prevalence=4.0098, year=2023",
        "raw_data": {"gsi_prevalence": 4.0098, "year": 2023},
        "confidence": 1.0,
        "timestamp": "2026-03-31T06:53:00.041920+00:00",
        "status": "confirmed",
    },
    "tip_country": {
        "finding_id": "tip_country",
        "source_id": "tip",
        "source_url": None,
        "source_domain": None,
        "source_tier": 2,
        "source_type": "curated",
        "theme_tags": ["T3"],
        "indicator_ids": ["T3_TIP"],
        "category": "country_context",
        "summary": "tip for CN: tip_tier=Tier 3, year=2024",
        "raw_data": {"tip_tier": "Tier 3", "year": 2024},
        "confidence": 1.0,
        "timestamp": "2026-03-31T06:53:00.041920+00:00",
        "status": "confirmed",
    },
    "worldbank_esg": {
        "finding_id": "worldbank_esg",
        "source_id": "worldbank_esg",
        "source_url": None,
        "source_domain": None,
        "source_tier": 1,
        "source_type": "api",
        "theme_tags": ["T5"],
        "indicator_ids": ["T5_WGI_LOW"],
        "category": "country_context",
        "summary": "worldbank_esg for CN: wgi_avg=-0.290108",
        "raw_data": {"wgi_avg": -0.290108},
        "confidence": 1.0,
        "timestamp": "2026-03-31T06:53:00.041920+00:00",
        "status": "confirmed",
    },
    # -----------------------------------------------------------------------
    # Pre-compute entity resolution findings (deterministic, auto-mapped)
    # -----------------------------------------------------------------------
    "gleif_none": {
        "finding_id": "gleif_none",
        "source_id": "gleif",
        "source_url": None,
        "source_domain": None,
        "source_tier": 1,
        "source_type": "api",
        "theme_tags": ["T1"],
        "indicator_ids": ["T1_NO_LEI"],
        "category": "identity",
        "summary": "No LEI found for entity",
        "raw_data": {"status": "not_found"},
        "confidence": 1.0,
        "timestamp": "2026-03-31T06:53:00.041920+00:00",
        "status": "negative",
    },
    "opensanctions_0": {
        "finding_id": "opensanctions_0",
        "source_id": "opensanctions",
        "source_url": "https://opensanctions.org/entities/NK-9C6Nrr8D9s2jwrXNLEXY5j/",
        "source_domain": None,
        "source_tier": 2,
        "source_type": "api",
        "theme_tags": ["T2"],
        "indicator_ids": ["T2_FUZZY_HIGH"],
        "category": "watchlist",
        "summary": "OpenSanctions match: Hoshine Silicon Industry Co Ltd (score=1.0, status=confirmed)",
        "raw_data": {
            "opensanctions_id": "NK-9C6Nrr8D9s2jwrXNLEXY5j",
            "name": "Hoshine Silicon Industry Co Ltd",
            "score": 1.0,
            "match_status": "confirmed",
            "topics": ["export.control", "debarment"],
            "datasets": ["us_trade_csl"],
        },
        "confidence": 1.0,
        "timestamp": "2026-03-31T06:53:00.041920+00:00",
        "status": "confirmed",
    },
    "opensanctions_1": {
        "finding_id": "opensanctions_1",
        "source_id": "opensanctions",
        "source_url": "https://opensanctions.org/entities/NK-fYbMUk6hDchB46CcFZMh4w/",
        "source_domain": None,
        "source_tier": 2,
        "source_type": "api",
        "theme_tags": ["T2"],
        "indicator_ids": ["T2_FUZZY_PARTIAL"],
        "category": "sanctions",
        "summary": "OpenSanctions match: Hoshine Silicon (Shanshan) Co., Ltd. (score=0.9533333333333333, status=needs_review)",
        "raw_data": {
            "opensanctions_id": "NK-fYbMUk6hDchB46CcFZMh4w",
            "name": "Hoshine Silicon (Shanshan) Co., Ltd.",
            "score": 0.9533333333333333,
            "match_status": "needs_review",
            "topics": ["sanction", "debarment"],
            "datasets": ["us_dhs_uflpa", "us_cbp_forced_labor", "us_trade_csl"],
        },
        "confidence": 0.9533333333333333,
        "timestamp": "2026-03-31T06:53:00.041920+00:00",
        "status": "needs_review",
    },
    # -----------------------------------------------------------------------
    # Identity agent findings (web-sourced, LLM-saved)
    # -----------------------------------------------------------------------
    "entity_profile_verified": {
        "finding_id": "entity_profile_verified",
        "source_id": "web",
        "source_url": "https://www.marketscreener.com/quote/stock/HOSHINE-SILICON-INDUSTRY--42589664/company-governance/",
        "source_domain": "marketscreener.com",
        "source_tier": 3,
        "source_type": "web_scrape",
        "theme_tags": ["T1"],
        "indicator_ids": ["T1_CLEAR"],
        "category": "identity",
        "summary": (
            "Hoshine Silicon Industry Co., Ltd. verified as publicly listed Chinese "
            "company (SSE: 603260.SS), incorporated 23 Aug 2005. HQ: 23-24F Hoshine "
            "Building, No.1988 Beisanhuan East Road, Cixi City, Zhejiang Province. "
            "Sector: silicon-based materials (industrial silicon, organosilicon, "
            "polysilicon). No LEI found. 12 board members, 4 executive officers."
        ),
        "raw_data": {},
        "confidence": 0.95,
        "timestamp": "2026-03-31T07:00:00Z",
        "status": "confirmed",
    },
    "family_control_structure": {
        "finding_id": "family_control_structure",
        "source_id": "web",
        "source_url": "https://www.sohu.com/a/778735758_448994",
        "source_domain": "sohu.com",
        "source_tier": 4,
        "source_type": "web_scrape",
        "theme_tags": ["T1"],
        "indicator_ids": [],
        "category": "ownership",
        "summary": (
            "Luo family dominates Hoshine Silicon: Luo Liguo (Chairman), Luo Yi "
            "(Vice Chairman, daughter), and Luo Yedong (GM, son) are co-controlling "
            "persons. Combined direct ownership ~32.35%. They control Ningbo Hoshine "
            "Group (the controlling shareholder) with Luo Yedong holding 57.35% and "
            "Luo Yi 24.93%. Free float only 17.13%. Han Hao (Director) is Luo "
            "Liguo's son-in-law. Significant family control risk."
        ),
        "raw_data": {},
        "confidence": 0.9,
        "timestamp": "2026-03-31T07:00:00Z",
        "status": "confirmed",
    },
    "persons_screened_clear": {
        "finding_id": "persons_screened_clear",
        "source_id": "opensanctions",
        "source_url": None,
        "source_domain": "opensanctions.org",
        "source_tier": 2,
        "source_type": "api",
        "theme_tags": ["T2"],
        "indicator_ids": [],
        "category": "screening",
        "summary": (
            "17 persons screened against OpenSanctions (directors, beneficial owners, "
            "major shareholders): Luo Liguo, Luo Yi, Luo Yedong, Han Hao, Dan Dan "
            "Shen, Ya Cong Zhang, Hao Kun Wang, Gong Le Wang, Pei Yu Yan, Xiu Gen "
            "Xiao, Da Wen Huang, Ying Cheng, Man Li Zou, Li Ping Zhang, Zhao "
            "Jiasheng, Zou Manli, Hao Han. No confirmed sanctions, PEP, or watchlist "
            "matches. Two false-positive fuzzy matches (Han Hao to Hao PAN score 0.9; "
            "Ying Cheng to Cheng Jing score 0.95) are name-only coincidences with "
            "different identities."
        ),
        "raw_data": {},
        "confidence": 1.0,
        "timestamp": "2026-03-31T07:00:00Z",
        "status": "negative",
    },
    # -----------------------------------------------------------------------
    # Adverse media agent findings (web-sourced, LLM-saved)
    # -----------------------------------------------------------------------
    "T3_WRO_forced_labor": {
        "finding_id": "T3_WRO_forced_labor",
        "source_id": "web",
        "source_url": "https://www.reuters.com/business/us-restricts-exports-5-chinese-firms-over-rights-violations-2021-06-23/",
        "source_domain": "reuters.com",
        "source_tier": 3,
        "source_type": "web_scrape",
        "theme_tags": ["T3"],
        "indicator_ids": ["T3_ALLEGATION"],
        "category": "labor",
        "summary": (
            "On June 23, 2021, U.S. CBP issued a Withhold Release Order (WRO) "
            "banning imports of silica-based products from Hoshine Silicon Industry "
            "Co. Ltd. over forced labor allegations. The U.S. Commerce Department "
            "simultaneously added Hoshine to the Entity List, citing involvement in "
            "forced labor of Uyghurs and other Muslim minority groups in Xinjiang. In "
            "March 2026, following a court-ordered reconsideration, the U.S. "
            "government maintained the import ban, concluding Hoshine 'has not "
            "sufficiently demonstrated full and effective remediation of forced labor "
            "within its operations and supply chain.'"
        ),
        "raw_data": {
            "wro_date": "2021-06-23",
            "wro_scope": "Silica-based products made by Hoshine Silicon Industry Co. Ltd. and its subsidiaries",
            "commerce_entity_list": True,
            "reconsideration_date": "2026-03-08",
            "reconsideration_result": "Ban maintained - Hoshine failed to demonstrate full and effective remediation",
        },
        "confidence": 0.95,
        "timestamp": "2026-03-31T07:15:00Z",
        "status": "confirmed",
    },
    "T3_labor_transfer_xinjiang": {
        "finding_id": "T3_labor_transfer_xinjiang",
        "source_id": "web",
        "source_url": "https://www.shuforcedlabour.org/drivingforce/c/270",
        "source_domain": "shuforcedlabour.org",
        "source_tier": 4,
        "source_type": "web_scrape",
        "theme_tags": ["T3"],
        "indicator_ids": ["T3_ALLEGATION"],
        "category": "labor",
        "summary": (
            "Sheffield Hallam University's Driving Force project documents evidence "
            "that Hoshine actively recruited 'transferred surplus labor' from rural "
            "villages around Turpan to its Shanshan facility through state-sponsored "
            "labor transfer programs. The Turpan government trained 9,800 surplus "
            "rural laborers to meet Hoshine's employment needs for 5,000 workers. "
            "Evidence includes coercive recruitment via land rights seizure, political "
            "indoctrination, discriminatory hiring requirements, and exploitative "
            "piece-rate pay (CNY 42/ton). After being sanctioned by the U.S. in "
            "December 2021, Hoshine announced further expansion of manufacturing in "
            "the Uyghur Region."
        ),
        "raw_data": {
            "labor_transfer_program": "Turpan Bureau of Human Resources trained 9,800 surplus rural laborers to meet Hoshine's need for 5,000 workers",
            "coercive_recruitment": "Government-determined income-increasing packages with cadre assignments; land use rights transferred to state",
            "discriminatory_hiring": "Minority workers must speak Chinese and have 'no bad political records'",
            "pay_rate": "CNY 42 per ton piece rate for manual silicon crushing",
            "expansion_post_sanction": "December 2021: Hoshine announced expansion of polysilicon manufacturing in Xinjiang after U.S. sanctions",
        },
        "confidence": 0.85,
        "timestamp": "2026-03-31T07:15:00Z",
        "status": "alleged",
    },
    "T4_explosion_hoshine_park": {
        "finding_id": "T4_explosion_hoshine_park",
        "source_id": "web",
        "source_url": "https://dustsafetyscience.com/potential-dust-explosion-xinjiang-china/",
        "source_domain": "dustsafetyscience.com",
        "source_tier": 4,
        "source_type": "web_scrape",
        "theme_tags": ["T4"],
        "indicator_ids": ["T4_INCIDENT"],
        "category": "environment",
        "summary": (
            "On June 8, 2021, an explosion and fire occurred at a silicon packaging "
            "facility within Hoshine Industrial Park in Xinjiang, China. The incident, "
            "potentially caused by silicon dust at a trial production line, took five "
            "firefighting units over 10 hours to control and prompted evacuation of "
            "nearby businesses. No injuries were reported. The cause remained under "
            "investigation. Additionally, China's Ministry of Ecology and Environment "
            "(MEE) documented that Xinjiang Western Hoshine Silicon in Shihezi had "
            "accumulated 150,000 yuan in penalties for air pollutant exceedances, and "
            "the company was cited in central environmental inspection reports."
        ),
        "raw_data": {
            "incident_date": "2021-06-08",
            "incident_type": "Explosion and fire at silicon packaging facility",
            "location": "Hoshine Industrial Park, Xinjiang, China",
            "cause": "Potential silicon dust explosion at trial production line",
            "response": "Five firefighting units, over 10 hours to control; nearby businesses evacuated",
            "casualties": "None reported",
            "environmental_impact": "Unknown",
        },
        "confidence": 0.8,
        "timestamp": "2026-03-31T07:15:00Z",
        "status": "alleged",
    },
    "T4_hazardous_waste_whistleblower": {
        "finding_id": "T4_hazardous_waste_whistleblower",
        "source_id": "web",
        "source_url": "https://www.huxiu.com/article/2598751.html",
        "source_domain": "huxiu.com",
        "source_tier": 4,
        "source_type": "web_scrape",
        "theme_tags": ["T4"],
        "indicator_ids": ["T4_INCIDENT"],
        "category": "environment",
        "summary": (
            "A January 2024 whistleblower complaint by Sun Lichen (wife of former GM "
            "Fang Hongcheng) alleged that Hoshine Silicon's subsidiary Luzhou Hoshine "
            "illegally converted hazardous waste 'low-boiling point substances' into "
            "'hydrolysis oil' using illegally constructed equipment and sold it "
            "externally, bypassing required environmental and safety approvals. The "
            "environmental impact assessment had classified the waste as hazardous "
            "requiring incineration. The Shanghai Stock Exchange issued a supervisory "
            "work letter requesting Hoshine verify the allegations. Hoshine denied "
            "intentional document forgery but acknowledged the existence of hydrolysis "
            "oil products."
        ),
        "raw_data": {
            "waste_type": "Low-boiling point waste classified as hazardous waste",
            "illegal_activity": "Converted to hydrolysis oil via illegally constructed equipment and sold externally without environmental/safety approvals",
            "subsidiary": "Luzhou Hoshine",
            "whistleblower": "Sun Lichen, wife of former GM Fang Hongcheng",
            "regulatory_response": "Shanghai Stock Exchange issued supervisory work letter requesting verification",
            "company_response": "Denied intentional document forgery; claimed no subjective intent",
        },
        "confidence": 0.75,
        "timestamp": "2026-03-31T07:15:00Z",
        "status": "alleged",
    },
    "T5_GM_bribery_conviction": {
        "finding_id": "T5_GM_bribery_conviction",
        "source_id": "web",
        "source_url": "https://www.jiemian.com/article/11571226.html",
        "source_domain": "jiemian.com",
        "source_tier": 4,
        "source_type": "web_scrape",
        "theme_tags": ["T5"],
        "indicator_ids": ["T5_CORRUPTION"],
        "category": "governance",
        "summary": (
            "In August 2024, a Zhejiang court convicted Hoshine Silicon's former "
            "General Manager Fang Hongcheng of non-national staff bribery, sentencing "
            "him to 4.5 years imprisonment and a 1 million yuan fine. The scheme "
            "involved extracting 3.31 million yuan in illicit profits from the sale of "
            "'hydrolysis oil' (a hazardous waste byproduct) between 2013-2015. Fang's "
            "brother Fang Hongxing received a 4-year 2-month sentence. The case is "
            "intertwined with a 5-year internal power struggle between Fang and "
            "founder Luo Liguo over unfulfilled equity promises worth approximately "
            "80-90 million yuan. Fang's family alleged the criminal charges were "
            "weaponized after Luo lost civil arbitration over the equity dispute."
        ),
        "raw_data": {
            "defendant": "Fang Hongcheng, former General Manager",
            "charges": "Non-national staff bribery; embezzlement charge rejected",
            "sentence": "4 years 6 months imprisonment plus 1 million yuan fine",
            "co_defendant": "Fang Hongxing (brother) - 4 years 2 months plus 800,000 yuan fine",
            "illegal_proceeds": "3,313,208 yuan from hydrolysis oil sales scheme (2013-2015)",
            "court": "Pinghu People's Court, Zhejiang Province",
            "verdict_date": "2024-08-15",
        },
        "confidence": 0.9,
        "timestamp": "2026-03-31T07:15:00Z",
        "status": "confirmed",
    },
    "T5_whistleblower_forgery_fraud": {
        "finding_id": "T5_whistleblower_forgery_fraud",
        "source_id": "web",
        "source_url": "https://www.huxiu.com/article/2598751.html",
        "source_domain": "huxiu.com",
        "source_tier": 4,
        "source_type": "web_scrape",
        "theme_tags": ["T5"],
        "indicator_ids": ["T5_CORRUPTION"],
        "category": "governance",
        "summary": (
            "In January 2024, Sun Lichen (wife of Hoshine Silicon's former GM Fang "
            "Hongcheng) publicly alleged that Chairman Luo Liguo engaged in document "
            "forgery, concealed illegal hazardous waste disposal, and committed fraud "
            "during the company's IPO. The whistleblower also claimed the company "
            "failed to disclose a pre-IPO tax penalty. The Shanghai Stock Exchange "
            "issued a supervisory work letter demanding verification. Hoshine denied "
            "all allegations, stating there was no subjective intent to forge "
            "documents. These allegations are part of a broader 5-year internal power "
            "struggle between the founder and former general manager over unfulfilled "
            "equity incentive promises."
        ),
        "raw_data": {
            "whistleblower": "Sun Lichen (wife of former GM Fang Hongcheng)",
            "allegations": [
                "Document forgery",
                "Concealed illegal hazardous waste disposal",
                "IPO fraud",
                "Undisclosed pre-IPO tax penalty",
            ],
            "regulatory_response": "Shanghai Stock Exchange issued supervisory work letter",
            "company_response": "Denied all allegations; claimed no subjective intent to forge documents",
            "background": "Part of protracted dispute between founder Luo Liguo and former GM Fang Hongcheng over equity promises",
        },
        "confidence": 0.8,
        "timestamp": "2026-03-31T07:15:00Z",
        "status": "alleged",
    },
}


@dataclass
class Toolsets:
    identity: list
    adverse_media: list
    disclosure: list
    gap_filler: list
    scoring: list
    narrative: list
    research: list


def _build_config() -> AssessmentConfigSnapshot:
    with open(CONFIG_DIR / "risk_framework.json") as f:
        rf = RiskFramework(json.load(f))
    with open(CONFIG_DIR / "source_catalog.json") as f:
        sc = SourceTrustCatalog(json.load(f))
    return AssessmentConfigSnapshot(
        risk_framework=rf,
        source_catalog=sc,
        entity_resolution_config={},
        snapshot_id="scoring-isolation-test",
    )


def _build_toolsets(config: AssessmentConfigSnapshot, store: FileAssessmentStore) -> Toolsets:
    return Toolsets(
        identity=[],
        adverse_media=[],
        disclosure=[],
        gap_filler=[],
        scoring=[
            make_tool(GetFindingsTool(store=store)),
            make_tool(ScoreAllThemesTool(config=config, store=store)),
            make_tool(ApplyJudgmentOverridesTool(config=config, store=store)),
            make_tool(AssessConfidenceTool(config=config, store=store)),
            make_tool(CheckRedFlagsTool(config=config, store=store)),
            make_tool(SaveScoringOutcomeTool(config=config, store=store)),
        ],
        narrative=[],
        research=[],
    )


async def main() -> None:
    # --- Load settings from .env ---
    from srmf.settings import SrmfSettings
    settings = SrmfSettings.from_env()

    # --- Create LLM provider ---
    from srmf.providers.llm import DefaultLlmProvider
    llm_provider = DefaultLlmProvider(settings.llm)

    def llm_factory(agent_name: str):
        model = getattr(settings.agents, f"{agent_name}_llm_model", None)
        return llm_provider.get_llm(model or None)

    # --- Create store and populate real findings ---
    store = FileAssessmentStore(data_dir=DATA_DIR, run_id="scoring-isolation")
    for fid, fdata in SYNTHETIC_FINDINGS.items():
        await store.persist("findings", fid, fdata)

    await store.save_entity_profile({
        "legal_name": "Hoshine Silicon Industry Co., Ltd.",
        "registered_country": "CN",
    })
    await store.save_pipeline_input(PipelineInput(
        supplier_name="Hoshine Silicon Industry Co., Ltd.",
        country="CN",
        sector="Electronics",
    ))

    # --- Build config and toolsets ---
    config = _build_config()
    toolsets = _build_toolsets(config, store)

    # --- Build pipeline state ---
    state = initial_state(
        "Hoshine Silicon Industry Co., Ltd.", "CN", "Electronics",
    )
    state["metadata"]["run_id"] = "scoring-isolation"

    # --- Run scoring agent ---
    print("\n" + "=" * 60)
    print("RUNNING SCORING AGENT IN ISOLATION")
    print("=" * 60 + "\n")

    result = await run_scoring(
        state,
        toolsets=toolsets,
        assessment_store=store,
        llm_factory=llm_factory,
    )

    # --- Print results ---
    print("\n" + "=" * 60)
    print("SCORING RESULT")
    print("=" * 60)
    print(f"Theme scores: {result.get('theme_scores')}")
    print(f"Composite:    {result.get('composite_score')}")
    print(f"Confidence:   {result.get('confidence_grade')}")
    print(f"Red flags:    {len(result.get('red_flags', []))}")
    print(f"Gaps:         {result.get('research_gaps')}")

    # --- Verify store state ---
    outcome = await store.scoring_outcome()
    if outcome:
        print(f"\nStore outcome: composite={outcome.composite_score}, "
              f"grade={outcome.confidence_grade}, "
              f"traffic_light={outcome.traffic_light}")
    else:
        print("\nWARNING: No scoring outcome in store!")


if __name__ == "__main__":
    asyncio.run(main())
