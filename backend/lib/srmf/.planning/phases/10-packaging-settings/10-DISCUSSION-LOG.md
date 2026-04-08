# Phase 10: Packaging & Settings - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-03-24
**Phase:** 10-Packaging & Settings
**Areas discussed:** SrmfSettings structure, config.py migration, Package data & paths, pyproject.toml shape

---

## SrmfSettings Structure

### Organization
| Option | Description | Selected |
|--------|-------------|----------|
| Nested dataclasses | Top-level SrmfSettings with nested LlmSettings, HttpSettings, AgentSettings, etc. | ✓ |
| Flat dataclass | All ~40 fields at top level with prefix-based naming | |
| Grouped via dicts | Single dataclass with typed dict fields per group | |

**User's choice:** Nested dataclasses
**Notes:** Clean grouping, IDE autocomplete on subgroups. Integration plan already implies this structure.

### Validation
| Option | Description | Selected |
|--------|-------------|----------|
| Raise on missing required | from_env() raises ConfigurationError immediately for required keys | ✓ |
| Always succeed, validate later | from_env() returns settings with empty strings, preflight catches problems | |

**User's choice:** Raise on missing required

### Frozen
| Option | Description | Selected |
|--------|-------------|----------|
| Frozen (immutable) | frozen=True on all dataclasses. Constructed once, never mutated. | ✓ |
| Mutable | Regular dataclass, CLI/tests can tweak individual fields | |

**User's choice:** Frozen

### Location
| Option | Description | Selected |
|--------|-------------|----------|
| srmf/settings.py | Dedicated module for all settings dataclasses | ✓ |
| srmf/config.py (replace in-place) | Rewrite config.py to contain SrmfSettings | |

**User's choice:** srmf/settings.py

### Env Prefix
| Option | Description | Selected |
|--------|-------------|----------|
| No prefix — keep current names | OPENROUTER_API_KEY, BRIGHTDATA_MCP_URL stay as-is | ✓ |
| SRMF_ prefix for SRMF-specific vars | SRMF_LLM_MODEL etc., service keys keep original names | |

**User's choice:** No prefix

### Test Setup
| Option | Description | Selected |
|--------|-------------|----------|
| Direct construction with defaults | Tests call SrmfSettings(...) directly, no env var mocking | ✓ |
| from_env() + monkeypatch | Tests set env vars via monkeypatch then call from_env() | |
| Factory helper in conftest | make_settings(**overrides) fixture | |

**User's choice:** Direct construction with defaults

### Paths
| Option | Description | Selected |
|--------|-------------|----------|
| Include as PathSettings group | data_dir, config_dir as fields with defaults computed from package location | ✓ |
| Keep paths as module-level constants | PKG_DIR, CONFIG_DIR stay as module constants, only DATA_DIR in settings | |

**User's choice:** Include as PathSettings group

---

## config.py Migration

### What Happens to config.py
| Option | Description | Selected |
|--------|-------------|----------|
| Gut config.py, keep constants | Remove load_dotenv/os.environ, keep pure URL template constants | ✓ |
| Delete config.py entirely | Move everything including URL constants into settings or tool modules | |
| Keep as shim until Phase 13 | Deprecation warning, reads from process-global SrmfSettings | |

**User's choice:** Gut config.py, keep constants

### Caller Migration Scope
| Option | Description | Selected |
|--------|-------------|----------|
| All callers in Phase 10 | Every file importing env-derived values updated. Clean sweep. | ✓ |
| Phase 10: settings + direct consumers only | Create SrmfSettings, update cli/llm/http/agents only | |
| Thread-local accessor | configure(settings) sets module-level, callers do get_settings() | |

**User's choice:** All callers in Phase 10
**Notes:** User raised concern about forgotten stragglers in later phases if some callers left on config.py. Clean sweep eliminates that risk. Accepted double-touch on agent wrappers (settings in Phase 10, providers in Phase 11) as worth the safety.

### dotenv
| Option | Description | Selected |
|--------|-------------|----------|
| from_env() calls load_dotenv() | CLI convenience, platform never calls from_env() | ✓ |
| Drop dotenv entirely | Users must export env vars or use direnv | |
| CLI loads dotenv before from_env() | cli.py calls load_dotenv() explicitly | |

**User's choice:** from_env() calls load_dotenv()

### ConfigurationError Location
| Option | Description | Selected |
|--------|-------------|----------|
| srmf/errors.py now | Early foundation, Phase 14 adds more error classes | ✓ |
| Inline in settings.py for now | Move to errors.py in Phase 14 | |

**User's choice:** srmf/errors.py now

### Scope Split — CONFIG_DIR
| Option | Description | Selected |
|--------|-------------|----------|
| All callers in Phase 10 | CONFIG_DIR moves to PathSettings, all importers updated | ✓ |
| Phase 10: settings + direct consumers only | CONFIG_DIR stays as constant, tools migrate in Phase 13 | |

**User's choice:** All callers — user raised concern: "what if it's overlooked in later phases?"
**Notes:** Originally considered leaving CONFIG_DIR as a pure constant in gutted config.py. User flagged risk of Phase 13 planner not catching these imports. Decision: move CONFIG_DIR into PathSettings, update all callers in Phase 10 for safety.

### Service URLs
| Option | Description | Selected |
|--------|-------------|----------|
| Service URLs in SrmfSettings | OPENSANCTIONS_BASE_URL, OPENROUTER_BASE_URL in settings | ✓ |
| All URLs stay as constants | Even deployment-specific URLs stay in config.py | |

**User's choice:** Service URLs in SrmfSettings

---

## Package Data & Paths

### Runtime Location of conf/*.json
| Option | Description | Selected |
|--------|-------------|----------|
| importlib.resources | files('srmf.conf') — stdlib, works in editable and installed mode | ✓ |
| Path(__file__) relative | Current approach, may break in unusual install layouts | |
| pkg_resources (setuptools) | Legacy, deprecated | |

**User's choice:** importlib.resources

### data/curated/ Discovery
| Option | Description | Selected |
|--------|-------------|----------|
| PathSettings.data_dir in SrmfSettings | Single source of truth, CLI defaults, platform overrides | ✓ |
| Skip until Phase 11 | Defer to ReferenceDataProvider | |

**User's choice:** PathSettings.data_dir in SrmfSettings

### srmf/conf/ Sub-package
| Option | Description | Selected |
|--------|-------------|----------|
| Add __init__.py to srmf/conf/ | Empty file, makes importlib.resources.files('srmf.conf') work | ✓ |
| Use files('srmf').joinpath('conf') | Access as subdirectory, no __init__.py needed | |

**User's choice:** Add __init__.py

### Conf File Listing
| Option | Description | Selected |
|--------|-------------|----------|
| Wildcard: conf/*.json | All JSON files auto-included | ✓ |
| Explicit list | Each file listed individually | |

**User's choice:** Wildcard

### __init__.py Exports
| Option | Description | Selected |
|--------|-------------|----------|
| Add __version__ only | Version from importlib.metadata with dev fallback | ✓ |
| Stay empty | Version only from pyproject.toml | |
| Export public API surface | SrmfService, SrmfSettings etc. | |

**User's choice:** __version__ only

### __main__.py
| Option | Description | Selected |
|--------|-------------|----------|
| Thin wrapper calling CLI | Just imports and calls srmf.cli:main | ✓ |
| Not needed | Only console_scripts entry point | |

**User's choice:** Thin wrapper

### Version Source of Truth
| Option | Description | Selected |
|--------|-------------|----------|
| pyproject.toml authoritative | __init__.py reads via importlib.metadata | ✓ |
| __init__.py authoritative | pyproject.toml uses dynamic versioning | |
| Hardcode in both | Manual sync on bumps | |

**User's choice:** pyproject.toml authoritative

### Dev Fallback for Version
| Option | Description | Selected |
|--------|-------------|----------|
| Try/except with fallback to "dev" | Handles uninstalled source tree gracefully | ✓ |
| Require install | No fallback, ImportError if not installed | |

**User's choice:** Try/except fallback

### Store Path Injection
| Option | Description | Selected |
|--------|-------------|----------|
| Store reads from PathSettings | FileDataStore receives config_dir/data_dir at construction | ✓ |
| Store uses importlib.resources directly | No PathSettings needed for conf files | |

**User's choice:** Store reads from PathSettings

### Default Data Dir
| Option | Description | Selected |
|--------|-------------|----------|
| Project-relative: PKG_DIR.parent / 'data' | Same as current behavior, falls back gracefully | ✓ |
| Require SRMF_DATA_DIR | No default, raises if not set | |

**User's choice:** Project-relative fallback

### Side Effect Concern
| Option | Description | Selected |
|--------|-------------|----------|
| This is fine | default_factory runs at construction time, not import time | ✓ |
| Concerned about default_factory | Want stricter guarantees | |

**User's choice:** This is fine

---

## pyproject.toml Shape

### Build Backend
| Option | Description | Selected |
|--------|-------------|----------|
| setuptools | De facto standard, no new dependency | ✓ |
| hatchling | Modern, fast, more opinionated | |
| flit | Simplest, less configurable | |

**User's choice:** setuptools

### Metadata
| Option | Description | Selected |
|--------|-------------|----------|
| Minimal metadata | Name, version, requires-python, dependencies, scripts, package-data | ✓ |
| Full metadata | Include description, license, author, URLs | |

**User's choice:** Minimal metadata

### Python Version
| Option | Description | Selected |
|--------|-------------|----------|
| Python >= 3.11 | importlib.resources.files(), tomllib, ExceptionGroup | ✓ |
| Python >= 3.10 | Wider compat, matches current codebase | |
| Python >= 3.12 | Latest stable, better typing | |

**User's choice:** Python >= 3.11

### Dependency Organization
| Option | Description | Selected |
|--------|-------------|----------|
| Core deps + optional test group | Runtime in dependencies, test in optional-dependencies | ✓ |
| All deps in one list | Simpler but bloated install | |
| Keep requirements.txt too | Dual sources | |

**User's choice:** Core deps + optional test group

### Entry Point
| Option | Description | Selected |
|--------|-------------|----------|
| srmf = srmf.cli:main | Standard console_scripts | ✓ |
| srmf-assess = srmf.cli:main | Hyphenated command name | |

**User's choice:** srmf = srmf.cli:main

### requirements.txt
| Option | Description | Selected |
|--------|-------------|----------|
| Remove requirements.txt | pyproject.toml is single source of truth | ✓ |
| Keep both | Familiar workflow | |
| Generate from pyproject.toml | pip-compile | |

**User's choice:** Remove requirements.txt

### Tool Config
| Option | Description | Selected |
|--------|-------------|----------|
| pytest config only | asyncio_mode, testpaths, addopts | ✓ |
| No tool config | Keep in pytest.ini/conftest | |
| Add ruff config too | Establish code quality baseline | |

**User's choice:** pytest config only

### Dependency Ranges
| Option | Description | Selected |
|--------|-------------|----------|
| Keep >= ranges | Same as requirements.txt, controlled environment | ✓ |
| ~= compatible release | Tighter, needs updates on new minors | |
| Pin exact versions | Most reproducible, high maintenance | |

**User's choice:** Keep >= ranges

---

## Concerns Raised

### Double-touch risk (raised by Claude)
Agent wrappers and some tool files will be touched in Phase 10 (adding settings parameter) and again in Phase 11-13 (replacing with providers). User acknowledged and accepted — safety of clean sweep outweighs mechanical churn.

### Phase scope (raised by Claude)
Phase is larger than typical (~4-5 plans vs 2-3). User acknowledged — scope is honest given the clean sweep approach.

### CONFIG_DIR oversight risk (raised by user)
User flagged risk of leaving CONFIG_DIR in config.py and Phase 13 forgetting to migrate. Decision: move ALL path constants into PathSettings, update all callers in Phase 10.

---

## Claude's Discretion

- Exact field names and defaults for each nested settings group
- Which non-env constants stay in config.py vs move to settings
- Plan sequencing and task breakdown
- How to handle double-touch on agent wrappers

## Deferred Ideas

- pydantic-settings — explicitly ruled out (auto-reads env vars)
- Linter/formatter configuration — not in scope
