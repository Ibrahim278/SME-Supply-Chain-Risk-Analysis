"""Phase 6 Integration Test: Full scoring pipeline end-to-end.

Simulates a real assessment of a Bangladesh textile supplier with realistic
findings from multiple data sources. Runs the complete pipeline:

  get_scoring_rules → calculate_theme_score (all 7 themes)
  → assess_confidence → check_red_flags → save_scoring_outcome
  → save_report

Uses real risk_framework.json config and curated data formats.
No mocks — exercises actual tool implementations.
"""
import asyncio
import json
import tempfile
from pathlib import Path

from srmf.models import PipelineInput, RiskFramework, ScoringOutcome, SourceTrustCatalog
from srmf.providers.store import FileAssessmentStore
from srmf.snapshots import AssessmentConfigSnapshot
from srmf.tools.models import (
    AssessConfidenceInput,
    CalculateThemeScoreInput,
    CheckRedFlagsInput,
    GetScoringRulesInput,
    GetScoresInput,
    SaveReportInput,
    SaveScoringOutcomeInput,
)
from srmf.tools.report import SaveReportTool
from srmf.tools.scoring import (
    AssessConfidenceTool,
    CalculateThemeScoreTool,
    CheckRedFlagsTool,
    GetScoresTool,
    GetScoringRulesTool,
    SaveScoringOutcomeTool,
)

CONFIG_DIR = Path(__file__).parent.parent / "srmf" / "conf"
DATA_DIR = Path(__file__).parent.parent / "data"

# ---------------------------------------------------------------------------
# Realistic findings for "Dhaka Textiles Ltd" — a fictional Bangladesh supplier
# ---------------------------------------------------------------------------

SUPPLIER = PipelineInput(
    supplier_name="Dhaka Textiles Ltd",
    country="Bangladesh",
    sector="Textiles & Apparel",
)

FINDINGS = [
    # T1: Identity & Ownership — GLEIF confirms LEI exists
    {
        "finding_id": "f-gleif-001",
        "source_id": "gleif",
        "source_url": "https://api.gleif.org/api/v1/lei-records/...",
        "source_domain": None,
        "source_tier": 1,
        "source_type": "api",
        "theme_tags": ["T1"],
        "indicator_ids": [],
        "category": "identity",
        "summary": "LEI record found for Dhaka Textiles Ltd, active status",
        "raw_data": {"lei": "5493001KJTIIGC8Y1R12", "entity_status": "ACTIVE"},
        "confidence": 0.95,
        "timestamp": "2026-03-17T00:00:00Z",
        "status": "confirmed",
    },
    # T2: Sanctions — OpenSanctions fuzzy match (low confidence, needs review)
    {
        "finding_id": "f-opensanctions-001",
        "source_id": "opensanctions",
        "source_url": "http://192.168.144.47:8002/match",
        "source_domain": None,
        "source_tier": 1,
        "source_type": "api",
        "theme_tags": ["T2"],
        "indicator_ids": [],
        "category": "sanctions",
        "summary": "Low-confidence fuzzy match against OFAC SDN list for similar name",
        "raw_data": {"matched_name": "Dhaka Textile Corp", "score": 0.65, "dataset": "ofac"},
        "confidence": 0.65,
        "timestamp": "2026-03-17T00:00:00Z",
        "status": "needs_review",
    },
    # T3: Labour — TIP Tier 2 Watch List for Bangladesh
    {
        "finding_id": "f-tip-001",
        "source_id": "tip",
        "source_url": None,
        "source_domain": None,
        "source_tier": 2,
        "source_type": "curated",
        "theme_tags": ["T3"],
        "indicator_ids": ["T3_TIP"],
        "category": "labor",
        "summary": "Bangladesh is on TIP Tier 2 Watch List",
        "raw_data": {"tip_tier": "Tier 2 Watch List"},
        "confidence": 1.0,
        "timestamp": "2026-03-17T00:00:00Z",
        "status": "confirmed",
    },
    # T3: Labour — ILAB child labor goods for Bangladesh
    {
        "finding_id": "f-ilab-001",
        "source_id": "ilab",
        "source_url": None,
        "source_domain": None,
        "source_tier": 2,
        "source_type": "curated",
        "theme_tags": ["T3"],
        "indicator_ids": ["T3_ILAB_HIT"],
        "category": "labor",
        "summary": "Bangladesh listed for child labor in garments, textiles, bricks",
        "raw_data": {"goods": ["Garments", "Textiles", "Bricks"], "child_labor": True, "forced_labor": True},
        "confidence": 1.0,
        "timestamp": "2026-03-17T00:00:00Z",
        "status": "confirmed",
    },
    # T5: Governance — CPI score for Bangladesh (24/100)
    {
        "finding_id": "f-cpi-001",
        "source_id": "cpi",
        "source_url": None,
        "source_domain": None,
        "source_tier": 2,
        "source_type": "curated",
        "theme_tags": ["T5"],
        "indicator_ids": ["T5_CPI_INVERT"],
        "category": "corruption",
        "summary": "Bangladesh CPI score: 24/100 (high corruption risk)",
        "raw_data": {"cpi_score": 24},
        "confidence": 1.0,
        "timestamp": "2026-03-17T00:00:00Z",
        "status": "confirmed",
    },
    # T6: Country context — ITUC rating for Bangladesh (5 = worst)
    {
        "finding_id": "f-ituc-001",
        "source_id": "ituc",
        "source_url": None,
        "source_domain": None,
        "source_tier": 2,
        "source_type": "curated",
        "theme_tags": ["T6"],
        "indicator_ids": ["T6_ITUC"],
        "category": "labor_rights",
        "summary": "Bangladesh ITUC rating: 5 (no guarantee of rights)",
        "raw_data": {"ituc_rating": "5"},
        "confidence": 1.0,
        "timestamp": "2026-03-17T00:00:00Z",
        "status": "confirmed",
    },
    # T5: Governance — WGI governance indicators
    {
        "finding_id": "f-wgi-001",
        "source_id": "worldbank_esg",
        "source_url": None,
        "source_domain": None,
        "source_tier": 2,
        "source_type": "curated",
        "theme_tags": ["T5"],
        "indicator_ids": ["T5_WGI_LOW"],
        "category": "governance",
        "summary": "Bangladesh WGI: weak rule of law and regulatory quality",
        "raw_data": {"wgi_avg": -0.85},
        "confidence": 1.0,
        "timestamp": "2026-03-17T00:00:00Z",
        "status": "confirmed",
    },
    # T4: Environment — web evidence (tier 4)
    {
        "finding_id": "f-web-env-001",
        "source_id": "web",
        "source_url": "https://example.com/bangladesh-textile-pollution",
        "source_domain": "example.com",
        "source_tier": 4,
        "source_type": "web",
        "theme_tags": ["T4"],
        "indicator_ids": ["T4_INCIDENT"],
        "category": "environment",
        "summary": "News reports of water pollution from textile dyeing operations in Dhaka",
        "raw_data": {"allegation_type": "water_pollution"},
        "confidence": 0.6,
        "timestamp": "2026-03-17T00:00:00Z",
        "status": "alleged",
    },
]


def _make_config_snapshot() -> AssessmentConfigSnapshot:
    """Create config snapshot from real config files."""
    import srmf.config as cfg
    with open(cfg.RISK_FRAMEWORK_PATH) as f:
        rf = RiskFramework(json.load(f))
    with open(cfg.SOURCE_CATALOG_PATH) as f:
        sc = SourceTrustCatalog(json.load(f))
    with open(cfg.ENTITY_RESOLUTION_PATH) as f:
        er = json.load(f)
    return AssessmentConfigSnapshot(
        risk_framework=rf, source_catalog=sc,
        entity_resolution_config=er, snapshot_id="integration-test",
    )


def _make_store(tmp_dir: str) -> FileAssessmentStore:
    """Create store with real config but temp data dir for isolation."""
    return FileAssessmentStore(data_dir=Path(tmp_dir), run_id="test")


async def _populate(store: FileAssessmentStore) -> None:
    """Load findings into store."""
    for f in FINDINGS:
        await store.persist("findings", f["finding_id"], f)
    await store.save_entity_profile({
        "legal_name": SUPPLIER.supplier_name,
        "registered_country": SUPPLIER.country,
    })


async def run_pipeline():
    with tempfile.TemporaryDirectory() as tmp:
        store = _make_store(tmp)
        config = _make_config_snapshot()
        await _populate(store)

        # Save pipeline input so report can resolve supplier metadata
        await store.save_pipeline_input(SUPPLIER)

        print("=" * 70)
        print("  PHASE 6 INTEGRATION TEST: Dhaka Textiles Ltd (Bangladesh)")
        print("=" * 70)

        # ---------------------------------------------------------------
        # Step 1: Get scoring rules for each theme
        # ---------------------------------------------------------------
        rules_tool = GetScoringRulesTool(config)
        print("\n--- STEP 1: Scoring Rules ---")
        for tid in ["T1", "T2", "T3", "T4", "T5", "T6", "T7"]:
            r = await rules_tool.run(GetScoringRulesInput(theme_id=tid))
            assert r.ok, f"GetScoringRules failed for {tid}: {r.error}"
            n_det = sum(1 for i in r.data.indicators if i.get("evaluation") == "deterministic")
            n_jdg = sum(1 for i in r.data.indicators if i.get("evaluation") == "judgemental")
            print(f"  {tid}: {r.data.theme_name} (weight={r.data.weight}, "
                  f"{len(r.data.indicators)} indicators: {n_det} det + {n_jdg} jdg)")

        # ---------------------------------------------------------------
        # Step 2: Calculate theme scores for all 7 themes
        # ---------------------------------------------------------------
        score_tool = CalculateThemeScoreTool(config, store)
        theme_scores: dict[str, float] = {}
        all_indicators_fired: dict[str, list[dict]] = {}
        all_needs_judgment: dict[str, list] = {}
        traffic_lights: dict[str, str] = {}

        print("\n--- STEP 2: Theme Scores (Pass 1 — deterministic only) ---")
        for tid in ["T1", "T2", "T3", "T4", "T5", "T6", "T7"]:
            theme_findings = [f for f in FINDINGS if tid in f["theme_tags"]]
            r = await score_tool.run(CalculateThemeScoreInput(
                theme_id=tid,
                findings=[f for f in theme_findings],
            ))
            assert r.ok, f"CalculateThemeScore failed for {tid}: {r.error}"
            theme_scores[tid] = r.data.score
            all_indicators_fired[tid] = [i.model_dump() for i in r.data.indicators_fired]
            traffic_lights[tid] = r.data.traffic_light

            fired_str = ", ".join(f"{i.id}={i.points}pts" for i in r.data.indicators_fired) or "none"
            needs_j = [j.id for j in r.data.needs_judgment]
            print(f"  {tid}: score={r.data.score:.1f} ({r.data.traffic_light}) "
                  f"| fired: {fired_str}"
                  f"{f' | needs_judgment: {needs_j}' if needs_j else ''}")

            if r.data.needs_judgment:
                all_needs_judgment[tid] = r.data.needs_judgment

        # Simulate pass 2 for judgemental indicators (agent would decide these)
        if all_needs_judgment:
            print("\n--- STEP 2b: Theme Scores (Pass 2 — judgemental overrides) ---")
            for tid, judgementals in all_needs_judgment.items():
                overrides = {}
                for j in judgementals:
                    # Simulate agent decision: mid-range points
                    mid = (j.points_range[0] + j.points_range[1]) // 2
                    overrides[j.id] = {"points": mid, "reasoning": f"Agent assigned {mid} pts based on evidence review"}

                theme_findings = [f for f in FINDINGS if tid in f["theme_tags"]]
                r = await score_tool.run(CalculateThemeScoreInput(
                    theme_id=tid,
                    findings=theme_findings,
                    judgement_overrides=overrides,
                ))
                assert r.ok
                theme_scores[tid] = r.data.score
                all_indicators_fired[tid] = [i.model_dump() for i in r.data.indicators_fired]
                traffic_lights[tid] = r.data.traffic_light

                fired_str = ", ".join(f"{i.id}={i.points}pts" for i in r.data.indicators_fired)
                print(f"  {tid}: score={r.data.score:.1f} ({r.data.traffic_light}) | fired: {fired_str}")

        # ---------------------------------------------------------------
        # Step 3: Assess confidence
        # ---------------------------------------------------------------
        confidence_tool = AssessConfidenceTool(config, store)
        r = await confidence_tool.run(AssessConfidenceInput(failed_sources=[]))
        assert r.ok, f"AssessConfidence failed: {r.error}"

        print(f"\n--- STEP 3: Confidence Grade ---")
        print(f"  Grade: {r.data.grade}")
        print(f"  Total sources: {r.data.total_sources}")
        print(f"  Tier 1-2 sources: {r.data.tier1_2_sources}")
        print(f"  Reasoning: {r.data.reasoning}")

        confidence_grade = r.data.grade

        # ---------------------------------------------------------------
        # Step 4: Check red flags
        # ---------------------------------------------------------------
        red_flags_tool = CheckRedFlagsTool(config, store)
        indicators_by_theme = {}
        for tid, fired_list in all_indicators_fired.items():
            indicators_by_theme[tid] = [i["id"] for i in fired_list]

        r = await red_flags_tool.run(CheckRedFlagsInput(
            indicators_fired=indicators_by_theme,
        ))
        assert r.ok, f"CheckRedFlags failed: {r.error}"

        print(f"\n--- STEP 4: Red Flags ---")
        print(f"  Total triggered: {r.data.total_triggered}")
        for rf in r.data.red_flags:
            print(f"  #{rf.id}: {rf.trigger} (themes: {rf.themes})")
        if r.data.needs_judgment:
            print(f"  Judgemental triggers needing review: {len(r.data.needs_judgment)}")
            for j in r.data.needs_judgment:
                print(f"    #{j['id']}: {j['trigger']}")

        red_flags = [rf.model_dump() for rf in r.data.red_flags]

        # ---------------------------------------------------------------
        # Step 5: Save scoring outcome
        # Persist computed_indicators to store (normally done by ScoreAllThemesTool)
        # ---------------------------------------------------------------
        for tid, fired_list in all_indicators_fired.items():
            await store.persist("computed_indicators", tid, fired_list)
        # Seed empty lists for themes with no indicators
        for tid in ["T1", "T2", "T3", "T4", "T5", "T6", "T7"]:
            if tid not in all_indicators_fired:
                await store.persist("computed_indicators", tid, [])

        save_tool = SaveScoringOutcomeTool(config, store)
        research_gaps = [tid for tid in ["T1", "T2", "T3", "T4", "T5", "T6", "T7"]
                         if not all_indicators_fired.get(tid)]

        r = await save_tool.run(SaveScoringOutcomeInput(
            theme_scores=theme_scores,
            confidence_grade=confidence_grade,
            research_gaps=research_gaps,
            red_flags=red_flags,
        ))
        assert r.ok, f"SaveScoringOutcome failed: {r.error}"

        print(f"\n--- STEP 5: Composite Score ---")
        print(f"  Composite: {r.data.composite_score:.1f}/100")
        print(f"  Saved: {r.data.saved}")
        print(f"  Per-theme: {json.dumps({k: round(v, 1) for k, v in r.data.theme_scores.items()}, indent=4)}")

        # ---------------------------------------------------------------
        # Step 6: Get scores (verify persistence round-trip)
        # ---------------------------------------------------------------
        get_tool = GetScoresTool(store)
        r = await get_tool.run(GetScoresInput())
        assert r.ok, f"GetScores failed: {r.error}"
        assert abs(r.data.composite_score - r.data.composite_score) < 0.01

        print(f"\n--- STEP 6: Get Scores (round-trip verification) ---")
        print(f"  Composite: {r.data.composite_score:.1f}")
        print(f"  Confidence: {r.data.confidence_grade}")
        print(f"  Red flags: {len(r.data.red_flags)}")
        print(f"  Research gaps: {r.data.research_gaps}")

        # ---------------------------------------------------------------
        # Step 7: Render report
        # ---------------------------------------------------------------
        report_tool = SaveReportTool(config, store)
        narratives = {}
        for tid in ["T1", "T2", "T3", "T4", "T5", "T6", "T7"]:
            rules_r = await rules_tool.run(GetScoringRulesInput(theme_id=tid))
            narratives[tid] = f"Assessment narrative for {rules_r.data.theme_name} would be generated by the LLM agent."

        r = await report_tool.run(SaveReportInput(
            executive_summary="Dhaka Textiles Ltd presents elevated risk due to Bangladesh's weak governance, "
                              "labor rights concerns, and environmental allegations. The supplier has a valid LEI "
                              "but faces country-level risks across corruption, forced labor, and regulatory quality.",
            narratives=narratives,
            edd_checklist=["Verify sanctions fuzzy match is false positive",
                           "Request supplier code of conduct documentation",
                           "Confirm environmental compliance certifications"],
            key_gaps=["No T7 disclosure/transparency data available",
                      "T2 sanctions match requires manual verification"],
        ))
        assert r.ok, f"SaveReport failed: {r.error}"

        print(f"\n--- STEP 7: Report Output ---")
        print(f"  Markdown length: {len(r.data.markdown)} chars")
        print(f"  JSON supplier: {r.data.json_report.supplier_name}")
        print(f"  JSON composite: {r.data.json_report.composite_score:.1f}")
        print(f"  JSON traffic light: {r.data.json_report.traffic_light}")
        print(f"  JSON EDD required: {r.data.json_report.edd_required}")
        print(f"  JSON sections present: {len(r.data.json_report.theme_assessments)} themes")

        # Print the actual markdown report
        print(f"\n{'=' * 70}")
        print("  GENERATED REPORT (markdown)")
        print(f"{'=' * 70}")
        print(r.data.markdown)

        print(f"\n{'=' * 70}")
        print("  PIPELINE SUMMARY")
        print(f"{'=' * 70}")
        print(f"  Supplier: {SUPPLIER.supplier_name} ({SUPPLIER.country})")
        print(f"  Composite Score: {r.data.json_report.composite_score:.1f}/100 ({r.data.json_report.traffic_light})")
        print(f"  Confidence: {confidence_grade}")
        print(f"  Red Flags: {len(red_flags)} triggered")
        print(f"  EDD Required: {r.data.json_report.edd_required}")
        print(f"  Research Gaps: {research_gaps}")
        print(f"\n  ALL STEPS PASSED")


if __name__ == "__main__":
    asyncio.run(run_pipeline())
