# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What This Is

SME2 is an AI-powered supply chain due diligence platform. Users submit a supplier (name, country, sector) and the system runs a multi-agent SRMF pipeline that researches the entity across sanctions lists, corporate registries, adverse media, and ESG indices, scores across 7 risk themes (T1-T7), and produces a traffic-light risk report.

## Commands

### Full Stack (Docker Compose)

```bash
docker-compose up                  # postgres:5433, redis:6380, backend:8100, worker, frontend:5100
docker-compose build --no-cache    # rebuild after dependency changes
docker-compose down -v             # teardown with volumes
```

### Backend

```bash
# Always use the project venv, never system Python
cd backend
.venv/bin/pip install -e ".[dev]"

# Tests (requires postgres on :5433, redis on :6380)
.venv/bin/python -m pytest tests/ -q              # all tests
.venv/bin/python -m pytest tests/test_auth.py -q   # single file
.venv/bin/python -m pytest tests/test_auth.py::test_login_success -q  # single test

# Migrations
.venv/bin/python -m alembic upgrade head
.venv/bin/python -m alembic revision --autogenerate -m "description"

# Linting (ruff, line-length 100)
.venv/bin/ruff check .
.venv/bin/ruff format .

# Seed default SRMF config into DB
.venv/bin/python seed.py
```

### Frontend

```bash
cd frontend
npm run dev -- -p 5100    # dev server
npm run build             # production build
npm run test              # vitest
npm run test:watch        # vitest watch mode
npm run lint              # eslint
```

### SRMF Library Tests (inside subtree)

```bash
cd backend/lib/srmf
../../.venv/bin/python -m pytest tests/ -q           # 717 tests, ~12s
../../.venv/bin/python -m pytest tests/test_gleif.py::test_gleif_lookup_success -q
```

## Architecture

### Services (docker-compose)

```
Frontend (Next.js :5100) → Backend (FastAPI :8100) → PostgreSQL (:5433)
                                    ↓                        ↑
                              ARQ Worker ──────── Redis (:6380)
                                    ↓              (pub/sub + queue)
                              SRMF Pipeline
```

- **Backend**: FastAPI app serving REST API + SSE streams. 4 routers: auth, users, srmf-configs, assessments.
- **Worker**: ARQ process running SRMF assessment jobs (max_jobs=1 due to BrightData module-level client state).
- **Frontend**: Next.js 16 App Router with React 19, shadcn/ui, Tailwind v4.

### Assessment Lifecycle

1. `POST /api/assessments/` creates an Assessment row (PENDING) and enqueues an ARQ job
2. Worker picks up the job, marks RUNNING, executes the SRMF pipeline graph
3. Pipeline emits events → Redis pub/sub → Backend SSE endpoint → Frontend progress UI
4. On completion, results (scoring_outcome, report_json, report_markdown, entity_profile) are saved to the assessments table

### SRMF Pipeline Graph

```
START → pre_compute → [sanctions match? → scoring : identity]
                                                ↓
                                    [adverse_media, disclosure] (parallel)
                                                ↓
                                             scoring
                                                ↓
                                    [low confidence? → gap_filler loop : narrative]
                                                ↓
                                              END
```

Routing logic: `srmf/agents/state.py` (route_after_precompute, route_after_scoring).

### Key Integration Layer

The backend bridges to SRMF through four adapter modules:
- `services/srmf_adapter.py` — Maps app `Settings` → SRMF `SrmfSettings`
- `services/srmf_providers.py` — `DbConfigProvider` and `DbPromptProvider` load config from postgres instead of JSON files
- `services/assessment_store.py` — `PostgresAssessmentStore` implements the SRMF AssessmentStore protocol
- `services/event_sink.py` — `RedisEventSink` bridges SRMF events to SSE via Redis pub/sub

### Database (PostgreSQL, 6 tables)

- **users** — auth, roles (admin | user)
- **password_reset_tokens** — secure recovery flow
- **srmf_configs** — 4 JSONB config blobs (risk_framework, source_catalog, entity_resolution, prompts)
- **srmf_config_audit** — deep-merge patch history with before/after snapshots
- **assessments** — per-supplier runs with status, results JSONB, report markdown
- **assessment_store** — per-run ephemeral KV store (findings, entity_profile, scoring_outcome, reports)

### Auth

JWT (HS256) via python-jose. Access tokens (30 min) + refresh tokens (7 days). Roles: admin, user. SSE auth uses token as query parameter.

### Frontend Structure

- `(app)/` route group — protected routes with shared layout and nav
- `lib/api.ts` — centralized fetch client with auto token refresh on 401
- `lib/auth.tsx` — AuthContext provider, `useAuth()` hook
- `components/ui/` — shadcn/ui primitives
- `components/admin/config/` — 4 tabbed config editors (risk framework, entity resolution, source catalog, prompts)
- Assessments list polls every 10s; detail page uses SSE for live progress

## Critical Constraints

### SRMF Subtree is Read-Only

`backend/lib/srmf/` is a git subtree from `github.com/rwadud/srmf`. **Never modify files under this path.** All customization happens through the adapter layer in `backend/app/services/`. After pulling srmf upstream changes: reinstall (`pip install -e .` in srmf dir), rebuild docker images, restart containers.

### Worker Concurrency

The ARQ worker runs with `max_jobs=1` because BrightData's MCP client uses module-level state that isn't concurrent-safe.

## Tech Stack Reference

| Layer | Tech |
|-------|------|
| Backend | FastAPI, SQLAlchemy 2.0+ (async), asyncpg, Alembic, ARQ, Pydantic v2 |
| Frontend | Next.js 16, React 19, TypeScript 5, Tailwind v4, shadcn/ui (Radix) |
| Database | PostgreSQL 17 |
| Cache/Queue | Redis 8 |
| Pipeline | LangGraph, LangChain, OpenRouter LLM |
| Testing | pytest + pytest-asyncio (backend), Vitest + Testing Library (frontend) |

## Git

- SRMF has its own `CLAUDE.md` at `backend/lib/srmf/CLAUDE.md` with pipeline-specific guidance.
