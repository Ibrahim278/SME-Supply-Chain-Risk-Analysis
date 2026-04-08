# Testing Patterns

**Analysis Date:** 2026-03-14

## Test Framework

**Runner:**
- pytest [8.0+] - installed in requirements.txt
- Config: `pytest.ini` or `pyproject.toml` not present; uses pytest defaults
- Async support: pytest-asyncio [0.23+] - installed for async test support

**Assertion Library:**
- pytest's built-in `assert` statements (no separate assertion library)

**Mocking Framework:**
- respx [0.21+] - installed for mocking httpx calls
- unittest.mock - standard library mock available

**Run Commands:**
```bash
.venv/bin/python -m pytest tests/ -x --tb=short              # Run all tests, stop on first failure
.venv/bin/python -m pytest tests/ -v                          # Verbose output
.venv/bin/python -m pytest tests/ -k "test_name"              # Run specific test by name
.venv/bin/python -m pytest tests/ --tb=short                  # Short traceback
.venv/bin/python -m pytest tests/ -x --lf                     # Run only last failed tests
```

**Coverage:**
- No coverage target enforced
- No .coveragerc or coverage.ini file present
- Generate coverage report manually if needed (not integrated into CI)

## Test File Organization

**Location:**
- Test files in `tests/` directory (sibling to `srmf/` package)
- Fixtures in `tests/fixtures/` (JSON and XML test data files)
- No conftest.py file present (can be added for shared fixtures)

**Naming:**
- Test files: `test_<module>.py` pattern expected
- Test functions: `test_<functionality>()` pattern
- Plan uses function-based tests exclusively (no class-based `Test<Module>` pattern)

**Current Status:**
- No test files exist yet in `tests/` (only fixtures present)
- Fixtures are raw JSON/XML/CSV files for mocking external API responses

## Fixture Files

**Location:** `tests/fixtures/`

**Available fixtures:**
- `companies_house_response.json` - Mock Companies House API response
- `cpi_response.json` - Mock Transparency International CPI endpoint response (list of country records with year/score/rank)
- `gleif_response.json` - Mock GLEIF LEI registry response
- `yente_response.json` - Mock Yente/OpenSanctions response
- `worldbank_response.json` - Mock World Bank API response
- `ofac_snippet.xml` - Sample OFAC sanctions XML (ADVANCED_XML format)
- `un_snippet.xml` - Sample UN sanctions XML
- `eu_snippet.xml` - Sample EU sanctions XML
- `uk_snippet.xml` - Sample UK sanctions XML
- `uk_modern_slavery_sample.csv` - Sample modern slavery statements CSV
- `ilab_sample.json` - Sample ILAB goods JSON

**Usage Pattern:**
- Load fixtures in tests using `json.load()` or `xml.parse()`
- Use respx to mock httpx calls with fixture responses
- Example:
  ```python
  import json
  from pathlib import Path

  def load_fixture(name: str) -> dict:
      path = Path(__file__).parent / "fixtures" / f"{name}.json"
      return json.loads(path.read_text())

  cpi_data = load_fixture("cpi_response")
  ```

## Test Structure

**Suite Organization:**
- Group tests by module (test_gleif.py, test_scoring.py, test_store.py)
- Within each file, group by class or functionality:
  ```python
  # test_gleif.py
  import pytest
  from srmf.tools.gleif import GleifLookupTool
  from srmf.tools.models import GleifLookupInput, GleifLookupData

  @pytest.mark.asyncio
  async def test_gleif_lookup_found():
      # Arrange
      # Act
      # Assert
      pass

  @pytest.mark.asyncio
  async def test_gleif_lookup_not_found():
      pass
  ```

**Setup/Teardown Pattern:**
- Use pytest fixtures for setup/teardown
- Example:
  ```python
  @pytest.fixture
  async def mock_http_client():
      async with httpx.AsyncClient() as client:
          yield client

  @pytest.mark.asyncio
  async def test_with_client(mock_http_client):
      # Use mock_http_client
      pass
  ```
- Async fixtures use `@pytest.fixture` with async generator (`yield`)

**Assertion Pattern:**
- Simple pytest `assert` statements:
  ```python
  assert result.ok is True
  assert result.data.found is True
  assert result.data.lei == "5493001KJTIIGC8K1R12"
  assert result.error is None
  ```

## Mocking

**Framework:** CLAUDE.md specifies `unittest.mock.patch` as the primary mocking approach. `respx` supplements for HTTP-specific mocking (httpx request/response interception).

**Pattern:**
```python
import httpx
import respx

@pytest.mark.asyncio
async def test_gleif_with_mocked_api():
    with respx.mock:
        respx.get("https://api.gleif.org/api/v1/lei-records").mock(
            return_value=httpx.Response(200, json={
                "data": [{"lei": "...", "entity": {"legalName": "..."}}]
            })
        )

        client = httpx.AsyncClient()
        tool = GleifLookupTool(client=client)
        result = await tool.run(GleifLookupInput(name="...", country="..."))

        assert result.ok is True
```

**What to Mock:**
- All external HTTP calls (GLEIF, World Bank, Yente, BrightData)
- File system calls can be mocked or use temporary directories
- Do NOT mock the ToolBase.success() / failure() methods or Pydantic model instantiation

**What NOT to Mock:**
- Pydantic model validation (let it run, test bad inputs)
- Internal helper methods within tools (test integration)
- DataStore methods (mock the underlying file system or data if needed)

## Async Testing

**Pattern:**
```python
import pytest

@pytest.mark.asyncio
async def test_async_operation():
    result = await some_async_function()
    assert result.ok is True
```

**Fixture with Async:**
```python
@pytest.fixture
async def async_resource():
    resource = await setup()
    yield resource
    await teardown()

@pytest.mark.asyncio
async def test_using_async_fixture(async_resource):
    assert async_resource is not None
```

**Running Async Tests:**
- pytest-asyncio plugin auto-detects `@pytest.mark.asyncio` decorated tests
- No need to configure event loop; plugin handles it

## Error Testing

**Pattern:**
```python
import pytest

@pytest.mark.asyncio
async def test_handles_network_error():
    with respx.mock:
        respx.get("https://api.example.com").mock(
            side_effect=httpx.ConnectError("Network unavailable")
        )

        client = httpx.AsyncClient()
        tool = SomeTool(client=client)
        result = await tool.run(SomeInput())

        assert result.ok is False
        assert "Network" in result.error
        assert result.data is None

@pytest.mark.asyncio
async def test_invalid_input_rejected():
    with pytest.raises(pydantic.ValidationError):
        GleifLookupInput(name="OK", country="INVALID_CODE")
```

## Test Types

**Unit Tests:**
- Scope: Single tool or method
- Approach: Mock all external dependencies (HTTP, file I/O, store)
- Example: `test_gleif.py` tests GleifLookupTool in isolation with mocked httpx
- Location: `tests/test_<tool>.py`

**Integration Tests:**
- Scope: Multiple tools + DataStore + actual files
- Approach: Use real file store (FileDataStore) with test data in `tests/fixtures/`
- Example: Test scoring pipeline with real risk_framework.json and findings
- Location: `tests/test_<integration>.py`

**E2E Tests:**
- Planned as Task 33 (`tests/test_e2e_graph.py`) -- a mocked end-to-end test that verifies the full research -> scoring -> research -> scoring -> narrative feedback loop with mocked LLMs
- Approach: Full LangGraph execution with all tools, using mock LLM responses

## Test Patterns (To Implement)

**Testing Tool Input Models:**
```python
def test_gleif_lookup_input_valid():
    inp = GleifLookupInput(name="Acme Corp", country="GB")
    assert inp.name == "Acme Corp"
    assert inp.country == "GB"

def test_gleif_lookup_input_rejects_extra_fields():
    with pytest.raises(pydantic.ValidationError):
        GleifLookupInput(name="...", country="...", extra_field="...")
```

**Testing Tool Output Models:**
```python
def test_gleif_lookup_data_output():
    data = GleifLookupData(
        found=True,
        lei="5493001KJTIIGC8K1R12",
        legal_name="ACME Corporation",
        address=GleifAddress(country="GB", city="London")
    )
    assert data.found is True
    assert data.lei == "5493001KJTIIGC8K1R12"
    assert data.address.country == "GB"

def test_gleif_lookup_data_nullable_fields():
    data = GleifLookupData(found=False)
    assert data.found is False
    assert data.lei is None
    assert data.legal_name is None
```

**Testing Tool.run() with Mocks:**
```python
@pytest.mark.asyncio
async def test_gleif_tool_success():
    with respx.mock:
        # Mock the GLEIF API
        respx.get("https://api.gleif.org/api/v1/lei-records").mock(
            return_value=httpx.Response(200, json={
                "data": [{
                    "lei": "5493001KJTIIGC8K1R12",
                    "entity": {
                        "legalName": "ACME Corporation",
                        "headquarters": {"country": "GB", "city": "London"}
                    }
                }]
            })
        )

        client = httpx.AsyncClient()
        tool = GleifLookupTool(client=client)
        result = await tool.run(GleifLookupInput(name="ACME", country="GB"))

        assert result.ok is True
        assert result.source_id == "gleif"
        assert result.data.found is True
        assert result.data.lei == "5493001KJTIIGC8K1R12"
        assert result.error is None
```

**Testing Tool Failure Paths:**
```python
@pytest.mark.asyncio
async def test_gleif_tool_api_error():
    with respx.mock:
        respx.get("https://api.gleif.org/api/v1/lei-records").mock(
            return_value=httpx.Response(500, text="Server error")
        )

        client = httpx.AsyncClient()
        tool = GleifLookupTool(client=client)
        result = await tool.run(GleifLookupInput(name="ACME", country="GB"))

        assert result.ok is False
        assert result.data is None
        assert "Server error" in result.error or result.error is not None
        assert result.source_id == "gleif"
```

**Testing DataStore:**
```python
@pytest.mark.asyncio
async def test_file_data_store_loads_risk_framework():
    store = FileDataStore(
        config_dir=Path("srmf/conf"),
        data_dir=Path("data")
    )

    framework = await store.risk_framework()
    assert framework is not None
    assert "supply_chain_resilience" in framework.theme_ids()

    # Verify caching: second call returns same object
    framework2 = await store.risk_framework()
    assert framework2 is framework
```

## Smoke Tests

- Phase 6 Task 35 defines a dry-run smoke test: full import check of all modules plus `pytest tests/ -x --tb=short`

## LLM Mocking

- Phase 5 agent tests use a mock LLM that returns pre-scripted tool call sequences -- this pattern is needed for testing agent wrappers without real API calls

## Async Configuration

- `pyproject.toml` with `asyncio_mode = 'auto'` is needed for async pytest tests but not yet created. Until then, each async test must be decorated with `@pytest.mark.asyncio`.

## Coverage

- No coverage targets are planned or enforced
- No coverage configuration present (.coveragerc, pyproject.toml)

---

*Testing analysis: 2026-03-14*
