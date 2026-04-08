# Deferred Items -- Phase 15

## Pre-existing Test Failure

- **File**: tests/test_e2e_graph.py::TestE2EPipeline::test_e2e_with_real_build_graph
- **Issue**: Plan 15-02 added `event_sink` parameter to `build_graph()` partial() calls. The E2E test's mock_pre_compute function does not accept `event_sink` keyword, causing a `ValueError: partial object has incorrect arguments`.
- **Root cause**: Pre-existing from 15-02 merge, not introduced by 15-03.
- **Fix**: Update mock_pre_compute signature in test_e2e_graph.py to accept `event_sink=None`.
