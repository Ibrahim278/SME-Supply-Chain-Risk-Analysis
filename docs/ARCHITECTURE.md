# SME Supply Chain Risk Analysis Architecture

## Overview

SME Supply Chain Risk Analysis is an AI-powered supply chain due diligence platform that assesses supplier risk across ESG and modern slavery dimensions. Rather than relying on supplier self-assessment surveys, it autonomously investigates public data sources (sanctions lists, corporate registries, adverse media, forced labor databases, ESG indices) using a multi-agent AI pipeline, then scores and generates evidence-backed risk reports.

**Roles**: Admin (configures risk frameworks, manages users) and User (submits suppliers for assessment, views results).

---

## Infrastructure

```
┌────────────┐     ┌────────────┐     ┌────────────┐
│  Frontend   │────▶│  Backend   │────▶│  Worker    │
│  Next.js    │     │  FastAPI   │     │  ARQ       │
│  :5100      │     │  :8100     │     │  max_jobs=1│
└────────────┘     └─────┬──────┘     └─────┬──────┘
                         │                   │
                   ┌─────┴──────┐      ┌─────┴──────┐
                   │ PostgreSQL │      │   Redis    │
                   │ :5433      │      │   :6380    │
                   └────────────┘      └────────────┘
```

| Service      | Image/Build          | Port | Purpose                                         |
|-------------|----------------------|------|--------------------------------------------------|
| **postgres** | `postgres:17`       | 5433 | Primary datastore (DB: `sme2`)                   |
| **redis**    | `redis:8-alpine`    | 6380 | Job queue (ARQ), real-time event pub/sub (SSE)   |
| **backend**  | `./backend/Dockerfile` | 8100 | FastAPI app server                            |
| **worker**   | Same image as backend | —   | ARQ worker — runs SRMF assessment pipeline       |
| **frontend** | `./frontend/Dockerfile` | 5100 | Next.js app                                  |

Backend and worker share the same Docker image. Worker runs with `max_jobs=1` due to module-level state in BrightData client.

---

## Backend (`backend/app/`)

### API Layer

Four routers mounted at `/api/`:

**Auth** (`/api/auth/`) — Login, register, JWT refresh, password reset flow.

**Users** (`/api/users/`) — Admin-only user CRUD with self-modification and last-admin guards.

**SRMF Config** (`/api/admin/srmf-configs/`) — Admin-only config management. Deep-merge patching with audit logging. Reset to library defaults.

**Assessments** (`/api/assessments/`) — Create (enqueues ARQ job), list (user-scoped, paginated), detail, results, delete, cancel, SSE status stream.

### Auth System

- Password hashing: bcrypt (passlib)
- JWT: HS256 via python-jose. Access tokens (30min) + refresh tokens (7d)
- Token claims: `sub` (user UUID), `role`, `type` (access/refresh)
- `get_current_user()` — FastAPI dependency via `HTTPBearer`
- `get_current_user_from_token()` — For SSE endpoints (EventSource can't set headers)
- `require_admin()` — Role check dependency

### Services

| Service | Purpose |
|---------|---------|
| `config_service.py` | Load, deep-merge patch, reset, and audit-log SRMF configs |
| `config_validators/` | Per-config-type validation before patch application |
| `srmf_adapter.py` | Maps sme2 `Settings` → SRMF `SrmfSettings` tree |
| `srmf_providers.py` | `DbConfigProvider` + `DbPromptProvider` — read SRMF config from Postgres instead of disk |
| `assessment_store.py` | `PostgresAssessmentStore` — protocol-compatible store backed by `assessment_store` table |
| `event_sink.py` | `RedisEventSink` — publishes events to Redis pub/sub + history list for SSE replay |
| `email_service.py` | SMTP email for password reset (falls back to logging in dev) |

### Worker

Single ARQ job function `run_assessment()` in `workers/assessment_job.py`:

1. Marks assessment RUNNING
2. Builds pipeline dependencies (adapter, DB providers, event sink, LLM/HTTP/BrightData clients)
3. Constructs `SrmfService` with all providers
4. Calls `service.run_assessment(request, event_sink)`
5. Persists results (report JSON/markdown, entity profile, scoring outcome) to `assessments` table
6. Handles cancellation and errors

On startup, the worker fails any orphaned PENDING/RUNNING assessments from previous lifecycle.

---

## Frontend (`frontend/src/`)

**Framework**: Next.js (App Router), TypeScript, shadcn/ui (Radix + Tailwind), Lucide icons.

### Routing

| Route | Purpose |
|-------|---------|
| `/login` | Login + registration tabs |
| `/forgot-password`, `/reset-password` | Password reset flow |
| `/dashboard` | User home |
| `/assessments` | Assessment list — data table, search, create dialog |
| `/assessments/[id]` | Assessment detail — SSE progress during run, full results on completion |
| `/admin` | Admin overview |
| `/admin/config` | SRMF config editor (4 tabs: risk framework, entity resolution, source catalog, prompts) |
| `/admin/users` | User management |

The `(app)` route group enforces authentication and renders role-based navigation.

### API Client

`lib/api.ts` — `fetchAPI()` wrapper with automatic 401 retry using refresh tokens. Exports typed `authAPI`, `assessmentsAPI`, `configAPI`, `usersAPI` objects.

### Auth Context

`lib/auth.tsx` — React Context storing user + access token in state, refresh token in localStorage. Provides `login()`, `register()`, `logout()`, `isAdmin`.

---

## Database Schema

```
users
├── id (UUID PK)
├── email (unique)
├── hashed_password, full_name
├── role (admin | user)
├── is_active
└── created_at, updated_at

password_reset_tokens
├── id (UUID PK)
├── user_id (FK → users)
├── token_hash (SHA-256, unique)
├── expires_at, used
└── created_at

srmf_configs
├── key (String PK) — "risk_framework", "source_catalog", "entity_resolution", "prompts"
├── data (JSONB)
└── updated_at

srmf_config_audit
├── id (UUID PK)
├── config_key, patch (JSONB)
├── snapshot_before, snapshot_after (SHA-256)
├── changed_by (FK → users)
└── created_at

assessments
├── id (UUID PK)
├── user_id (FK → users, CASCADE)
├── run_id (unique index)
├── supplier_name, country_code, sector
├── status (PENDING | RUNNING | COMPLETED | FAILED | CANCELLED)
├── scoring_outcome (JSONB), report_json (JSONB), entity_profile (JSONB)
├── report_markdown (Text), error_message (Text)
└── created_at, updated_at

assessment_store
├── run_id + collection + key (composite PK)
└── data (JSONB)
```

Schema managed by Alembic (`backend/alembic/`).

---

## SRMF Library (`backend/lib/srmf/`)

Maintained as a git subtree from `github.com/rwadud/srmf`. **Hard constraint: zero modifications allowed.**

### What It Does

SRMF (Supplier Risk Management Framework) is a standalone AI-powered risk assessment pipeline. Given a supplier name, country, and sector, it runs a multi-agent LangGraph pipeline that researches the entity across multiple data sources, scores it across 7 risk themes, and generates a structured report.

### Pipeline Graph

```
START → screen → identity → [adverse_media, disclosure] (parallel) → scoring → narrative → END
              │                                                             │
              └── (sanctions short-circuit) ──────────────────────▶ scoring ─┘
                                                                       │
                                                              (gap_filler loop if
                                                               confidence grade C)
```

| Node | Type | Purpose |
|------|------|---------|
| **screen** | Deterministic | Entity resolution (GLEIF, OpenCorporates, OpenSanctions), country index lookups. Detects sanctions short-circuit. |
| **identity** | LLM ReAct agent | Disambiguates entity, discovers directors/BOs, screens persons against sanctions. |
| **adverse_media** | LLM ReAct agent | Searches for negative news, ESG violations, labour/environmental incidents. |
| **disclosure** | LLM ReAct agent | Checks modern slavery statements, sustainability reports, ESG disclosures. |
| **scoring** | LLM ReAct agent | Applies risk framework rules, scores 7 themes, assesses confidence, checks red flags. |
| **gap_filler** | LLM ReAct agent | Fills evidence gaps in T3–T7 when confidence is grade C. |
| **narrative** | LLM ReAct agent | Generates markdown + JSON report from scores and findings. |

### Risk Themes

| ID | Theme | Key Indicators |
|----|-------|---------------|
| T1 | Identity & Ownership | Legal registration, BO transparency, shell company indicators |
| T2 | Sanctions & Watchlists | Sanctions matches, PEP exposure, watchlist hits |
| T3 | Labour & Human Rights | Forced labor risk, child labor, working conditions |
| T4 | Environment | Emissions, pollution, environmental compliance |
| T5 | Governance | Anti-corruption, financial transparency, management quality |
| T6 | Country Risk | CPI, WGI, ITUC, TIP, GSI, EPI indices |
| T7 | Disclosure & Transparency | Modern slavery statements, ESG reporting, audit coverage |

Output: traffic light score (green/amber/red), confidence grade (A/B/C), composite score (0–100), per-theme breakdown, red flags, EDD recommendation.

### Data Sources

**Predefined Datasets (static, bundled):**

| Dataset | Source | Year | Countries | Feeds Into |
|---------|--------|------|-----------|------------|
| CPI | Transparency International Corruption Perceptions Index | 2025 | 182 | T5, T6 |
| WGI | World Bank Worldwide Governance Indicators | 1996–2023 | 193 | T5, T6 |
| EPI | Yale Environmental Performance Index | 2024 | 180 | T4 |
| ITUC | ITUC Global Rights Index | 2025 | 151 | T6 |
| GSI | Global Slavery Index (Walk Free) | 2023 | 180 | T3, T6 |
| TIP | US State Dept Trafficking in Persons Report | 2024 | 188 | T3, T6 |
| ILAB | DOL List of Goods (Child/Forced Labor) | 2024 | — | T3, T6 |
| UFLPA | UFLPA Entity List | — | — | T3 |
| WB Child Labor | World Bank Child Labor Rates | 1994–2016 | 100 | T6 |
| UK Modern Slavery | UK Modern Slavery Statement Registry | 2020–2025 | 1 | T3, T7 |

**Live APIs (queried at runtime):**

| Source | Purpose |
|--------|---------|
| GLEIF | LEI corporate registry lookups |
| OpenSanctions/Yente | 10+ sanctions/watchlist datasets (OFAC SDN, UN, EU, UK FCDO, BIS, World Bank debarred, SAM exclusions, INTERPOL, UFLPA, PEPs) |
| World Bank | WGI governance indicators, child labor rates |
| CPI | Transparency International (live API, cached) |
| OpenCorporates | 140+ jurisdiction corporate registry search |

**Sanctions XML Downloads (fallback):**

| Source |
|--------|
| OFAC SDN |
| UN Security Council |
| EU Financial Sanctions |
| UK Sanctions |

**Modern Slavery Registries:**

| Source | Format |
|--------|--------|
| UK Modern Slavery Statement Registry | Bulk CSV, 2020–2026 |
| Australia Modern Slavery Register | HTML search |
| Canada S-211 | Catalogue search |

### Tool System

24 unique tools bound to agents (34 total tool classes; remaining 10 used internally by pre_compute and other tools):

- **Entity resolution**: GLEIF, OpenCorporates, OpenSanctions, entity resolver chain
- **External data**: BrightData web search/scrape, page parsing, PDF extraction, summarization
- **Reference data**: CPI, WGI, EPI, ITUC, GSI, TIP, forced labor (ILAB/UFLPA), modern slavery registries
- **Scoring**: Theme scoring, confidence assessment, red flag checks, judgment overrides
- **Pipeline state**: Save/get findings, entity profiles, persons, reports

All tools inherit `ToolBase` with typed Pydantic I/O. `build_toolsets()` wires dependencies and returns per-agent tool lists.

### Provider Protocols

SRMF defines 7 `@runtime_checkable Protocol` interfaces in `interfaces.py`:

| Protocol | SRMF Default | sme2 Override |
|----------|-------------|---------------|
| `ConfigProvider` | `FileConfigProvider` (JSON files) | `DbConfigProvider` (Postgres JSONB) |
| `PromptProvider` | `FilePromptProvider` (JSON file) | `DbPromptProvider` (Postgres JSONB) |
| `ReferenceDataProvider` | `FileReferenceDataProvider` | Same (reads from `lib/srmf/data/`) |
| `AssessmentStore` | `FileAssessmentStore` (disk) | `FileAssessmentStore` (temp dir per run) |
| `LlmProvider` | `DefaultLlmProvider` | Same (OpenRouter via ChatOpenAI) |
| `BrightDataClient` | `DefaultBrightDataClient` | Same (or `NullBrightDataClient`) |
| `EventSink` | None | `RedisEventSink` (sme2 implementation) |

This provider pattern is the clean boundary between sme2 and SRMF — the library has no knowledge of sme2's database or Redis.

---

## Assessment Lifecycle (End-to-End Data Flow)

```
┌──────────┐    POST /assessments    ┌──────────┐    ARQ enqueue    ┌──────────┐
│ Frontend │ ──────────────────────▶ │ Backend  │ ───────────────▶  │  Worker  │
│          │                         │          │                   │          │
│          │    SSE status-stream    │          │   Redis pub/sub   │          │
│          │ ◀─────────────────────  │          │ ◀──────────────── │          │
└──────────┘                         └──────────┘                   └────┬─────┘
                                                                         │
                                                                         ▼
                                                                   ┌──────────┐
                                                                   │  Agentic │
                                                                   │ Pipeline │
                                                                   └────┬─────┘
                                                                        │
                          ┌─────────────────────────────────────────────┘
                          ▼
          ┌───────────────────────────────────┐
          │  External Services                │
          │  • OpenSanctions API              │
          │  • WorldBank API                  │
          │  • Web Search/Scrape              │
          │  • LLM (OpenRouter)               │
          │  • + More Data Sources            │
          └───────────────────────────────────┘
```

1. **User submits** supplier name, country, sector via frontend
2. **Backend** creates `Assessment` row (PENDING), enqueues ARQ job with `run_id`
3. **Worker** picks up job, marks RUNNING, builds SRMF dependencies from DB config
4. **SRMF pipeline** executes graph: screen → identity → [adverse_media, disclosure] → scoring → narrative
5. **Events** flow: SRMF agents → `RedisEventSink` → Redis pub/sub → Backend SSE → Frontend progress UI
6. **Results** written to `assessments` table (scoring_outcome, report_json, entity_profile, report_markdown)
7. **Frontend** displays: traffic light score, confidence grade, theme breakdown, evidence, report

---

## Key Integration Points

| sme2 File | Purpose |
|-----------|---------|
| `services/srmf_adapter.py` | Maps sme2 `Settings` → SRMF `SrmfSettings` |
| `services/srmf_providers.py` | DB-backed `ConfigProvider` + `PromptProvider` |
| `services/event_sink.py` | `RedisEventSink` for SSE streaming |
| `workers/assessment_job.py` | Constructs `SrmfService`, calls `run_assessment()` |
| `api/assessments.py` | SSE endpoint consumes Redis events |
| `seed.py` | Seeds SRMF config defaults into Postgres |
