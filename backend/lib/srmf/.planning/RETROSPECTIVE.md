# Project Retrospective

## Milestone: v2.0 -- Integration Readiness

**Shipped:** 2026-03-26
**Phases:** 6 (10-15) | **Plans:** 22

### What Was Built
- 7 Protocol interfaces with default file-based implementations (ConfigProvider, PromptProvider, ReferenceDataProvider, AssessmentStore, LlmProvider, BrightDataClient, EventSink)
- Frozen per-run config/prompt/reference-data snapshots with deterministic SHA-256 identity and RunContext carrying them into every tool
- Full DataStore -> Provider migration (962 LOC deleted from srmf/store/ package)
- SrmfService.run_assessment() as single public API entry point with typed AssessmentRequest/AssessmentResult
- 11 typed event dataclasses replacing ad-hoc dict observability, emitted through EventSink protocol
- Explicit error taxonomy (ConfigurationError, ExternalServiceError, AssessmentExecutionError)
- CLI rewritten as thin adapter over SrmfService
- Platform integration guide documenting all extension points

### What Worked
- **Protocol-first design**: Defining all 7 interfaces before implementation made the migration predictable -- each phase knew exactly what it was building toward
- **Incremental migration with adapter shim**: LegacyDataStoreAdapter let us migrate tools one-by-one while keeping the full test suite green throughout
- **SC2 validation pattern**: Making adapter methods raise NotImplementedError and running the full suite proved no caller remained -- a clean deletion signal
- **Snapshot immutability**: Freezing config at run start eliminated a class of mid-run mutation bugs and made concurrent assessments safe by design
- **Phase sequencing**: Linear dependencies (10->11->12->13->14->15) avoided merge conflicts entirely since each phase built on the previous
- **Small, focused plans**: 22 plans across 6 phases kept each unit of work under 30 minutes, making progress visible and regressions easy to bisect

### What Was Inefficient
- **Plan count tracking drift**: Progress table plan counts (13: 0/5, 14: 2/3, 15: 1/3) fell out of sync with actual execution -- manual bookkeeping in ROADMAP.md is error-prone
- **AgentContext.llm_provider typed as Any**: Import cycle avoidance led to a typing escape hatch that weakened IDE support; a TYPE_CHECKING guard would have been cleaner
- **BrightData bridge pattern**: set_client/reset_client on the module kept the old function-call API alive instead of fully replacing it with the Protocol; this will need cleanup
- **Two-file prompt system**: PromptSnapshot and prompts.json coexist somewhat awkwardly; platform callers need to understand both

### Key Lessons
- **Delete aggressively after migration**: The DataStore removal (962 lines) only happened after SC2 proved no callers remained. The adapter pattern + exhaustive test suite made deletion safe and confident.
- **Typed events beat dict soup**: The move from ad-hoc dicts to 11 typed dataclasses made the event stream self-documenting and gave platform integrators a clear contract.
- **Service API simplifies everything downstream**: Once SrmfService existed, CLI became trivial and platform integration became a matter of constructing providers -- the orchestration complexity was fully encapsulated.
- **Snapshot identity enables reproducibility**: Deterministic SHA-256 snapshot IDs mean any AssessmentResult can be traced back to the exact config/reference data that produced it.
- **Zero side-effect imports are worth the effort**: The PKG-02 constraint (importing srmf must not touch os.environ or construct singletons) caught numerous hidden initialization paths and made the package genuinely safe to embed.
