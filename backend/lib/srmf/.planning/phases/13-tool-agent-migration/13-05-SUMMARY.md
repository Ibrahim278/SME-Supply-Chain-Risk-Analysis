---
phase: 13-tool-agent-migration
plan: 05
subsystem: architecture
tags: [datastore, migration, cleanup, models, type-aliases]

# Dependency graph
requires:
  - phase: 13-04
    provides: "All tools, agents, graph, CLI, and tests migrated to AssessmentStore/providers"
provides:
  - "srmf/store/ package fully deleted"
  - "All 14 type/accessor classes consolidated in srmf/models.py"
  - "Zero DataStore references in production code (SC3)"
  - "SC2, SC3, SC4 success criteria satisfied"
affects: []

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "All domain models and accessor classes in srmf/models.py"
    - "No store abstraction layer -- providers accessed directly"

key-files:
  created: []
  modified:
    - srmf/models.py
    - srmf/snapshots.py
    - srmf/interfaces.py
    - srmf/providers/config.py
    - srmf/providers/reference_data.py
    - srmf/providers/store.py
    - srmf/cli.py
    - srmf/agents/pre_compute.py
    - srmf/agents/research_agent.py
    - srmf/tools/findings.py
    - srmf/tools/registry.py
    - srmf/tools/scoring.py
    - srmf/tools/source_catalog.py

key-decisions:
  - "SC2 validated before deletion: adapter all-NotImplementedError + 717 tests green proves no caller remains"
  - "Removed dead _CompatDeps wrapper and LegacyDataStoreAdapter from registry -- SummarizeTool uses ToolDeps directly"
  - "Removed store= parameter from build_finding_record -- all callers already use catalog="
  - "DataStore ABC tests replaced with ReferenceDataProvider/AssessmentStore Protocol checks"

patterns-established:
  - "All type aliases live in srmf/models.py -- single import source for domain types"
  - "No legacy store layer -- tools get typed providers via ToolDeps"

requirements-completed: [DATA-05]

# Metrics
duration: 10min
completed: 2026-03-25
---

# Phase 13 Plan 05: DataStore Elimination Summary

**Deleted srmf/store/ package (4 files, 962 lines), consolidated 14 type/accessor classes in models.py, verified SC2/SC3/SC4 with 717 tests green**

## Performance

- **Duration:** 10 min
- **Started:** 2026-03-25T09:26:25Z
- **Completed:** 2026-03-25T09:37:14Z
- **Tasks:** 2
- **Files modified:** 44 (13 production + 24 tests + 4 deleted + 3 comment updates)

## Accomplishments
- SC2 validated: set all LegacyDataStoreAdapter methods to NotImplementedError, full test suite passes (717/717), proving no code path depends on the adapter
- Moved 14 type/accessor classes (ScoringOutcome, PipelineInput, RiskFramework, SourceTrustCatalog, EpiIndex, ItucIndex, GsiIndex, TipIndex, CpiData, WgiIndex, ChildLaborIndex, UflpaData, IlabData, ModernSlaveryUkData) from store/base.py to models.py
- Updated all 37 files (13 production, 24 tests) to import from srmf.models instead of srmf.store.base
- Deleted entire srmf/store/ package: base.py, file_store.py, adapter.py, __init__.py (962 lines removed)
- SC3 verified: grep -r "DataStore" srmf/ returns zero hits
- SC4 verified: post-migration test count (717) exactly matches pre-migration baseline (717)
- Removed dead code: _CompatDeps class, LegacyDataStoreAdapter usage in registry, _resolve_source_metadata function

## Task Commits

Each task was committed atomically:

1. **Task 1: Validate SC2 + move types to models.py + update imports** - `a06452e` (feat)
2. **Task 2: Delete store/ package + verify SC3/SC4** - `9a64e79` (feat)

## Files Created/Modified

### Deleted
- `srmf/store/base.py` - DataStore ABC + 14 type/accessor classes (moved to models.py)
- `srmf/store/file_store.py` - FileDataStore implementation (replaced by FileAssessmentStore)
- `srmf/store/adapter.py` - LegacyDataStoreAdapter (transitional, proven unused)
- `srmf/store/__init__.py` - get_store()/set_store() singletons (eliminated)

### Modified (production)
- `srmf/models.py` - Now contains all 14 type/accessor classes alongside EntityProfile
- `srmf/snapshots.py` - Import RiskFramework, SourceTrustCatalog from models
- `srmf/interfaces.py` - Import all 14 types from models
- `srmf/providers/config.py` - Import from models
- `srmf/providers/reference_data.py` - Import from models
- `srmf/providers/store.py` - Import from models
- `srmf/cli.py` - Import ScoringOutcome from models
- `srmf/agents/pre_compute.py` - Import PipelineInput from models
- `srmf/agents/research_agent.py` - Update docstring comment
- `srmf/tools/findings.py` - Remove DataStore import, dead _resolve_source_metadata, clean build_finding_record
- `srmf/tools/registry.py` - Remove _CompatDeps, LegacyDataStoreAdapter usage
- `srmf/tools/scoring.py` - Import from models
- `srmf/tools/source_catalog.py` - Import from models

### Modified (tests - 24 files)
- All test files updated from `srmf.store.base` to `srmf.models`
- FileDataStore references replaced with FileAssessmentStore
- DataStore ABC tests replaced with ReferenceDataProvider/AssessmentStore Protocol tests

## Decisions Made
- SC2 validated before deletion: adapter all-NotImplementedError + 717 tests green proves no caller remains
- Removed dead _CompatDeps wrapper: SummarizeTool accesses deps.run_context.config_snapshot and deps.assessment_store directly, never used deps.store
- Removed store= parameter from build_finding_record: all callers already migrated to catalog= in Plan 03
- DataStore ABC tests in test_store_accessors.py replaced with ReferenceDataProvider Protocol tests (same semantic check, updated interface)

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing Critical] Remove dead code in findings.py and registry.py**
- **Found during:** Task 1 (import migration)
- **Issue:** _CompatDeps wrapper, LegacyDataStoreAdapter construction in registry, and _resolve_source_metadata in findings.py were dead code paths never actually called (confirmed by SC2 validation and grep)
- **Fix:** Removed _CompatDeps class, removed LegacyDataStoreAdapter import/construction in registry, removed _resolve_source_metadata function, removed store= parameter from build_finding_record signature
- **Files modified:** srmf/tools/registry.py, srmf/tools/findings.py
- **Verification:** 717 tests pass, SummarizeTool works with plain ToolDeps
- **Committed in:** a06452e (Task 1 commit)

---

**Total deviations:** 1 auto-fixed (1 missing critical -- dead code removal)
**Impact on plan:** Essential cleanup that was implied by the plan but not explicitly called out. No scope creep.

## Issues Encountered
None

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- Phase 13 (tool-agent-migration) is complete
- DataStore abstraction fully eliminated from codebase
- All tools and agents use typed providers via ToolDeps
- All 14 type aliases consolidated in srmf/models.py
- Provider-based architecture is the sole pattern for dependency injection

## Self-Check: PASSED

All 13 production files verified present. All 4 deleted files verified absent. Both task commits (a06452e, 9a64e79) verified in git log. SUMMARY.md created.

---
*Phase: 13-tool-agent-migration*
*Completed: 2026-03-25*
