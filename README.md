# SME Supply Chain Risk Analysis - AI-Powered Supply Chain Due Diligence

SME Supply Chain Risk Analysis is a platform that autonomously assesses supplier risk across ESG and modern slavery dimensions. Instead of relying on supplier self-assessment surveys, it investigates public data sources - sanctions lists, corporate registries, adverse media, forced labor databases, and ESG indices - using a multi-agent AI pipeline, then scores and generates evidence-backed risk reports.

## Architecture

```
┌────────────┐     ┌────────────┐     ┌────────────┐
│  Frontend   │────▶│  Backend   │────▶│  Worker    │
│  Next.js    │     │  FastAPI   │     │  ARQ       │
│  :5100      │     │  :8100     │     │            │
└────────────┘     └─────┬──────┘     └─────┬──────┘
                         │                   │
                   ┌─────┴──────┐      ┌─────┴──────┐
                   │ PostgreSQL │      │   Redis    │
                   │ :5433      │      │   :6380    │
                   └────────────┘      └────────────┘
```

- **Frontend** - Next.js 16 / React 19 / TypeScript / Tailwind v4 / shadcn/ui
- **Backend** - FastAPI REST API with JWT auth, Alembic migrations, SSE streaming
- **Worker** - ARQ async job processor running the SRMF assessment pipeline
- **SRMF Pipeline** - LangGraph multi-agent graph (7 AI agents) using OpenRouter LLMs
- **Database** - PostgreSQL 17 (users, assessments, config, audit trail)
- **Cache/Queue** - Redis 8 (ARQ job queue + SSE pub/sub)

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the full system design.

## Assessment Pipeline

When a user submits a supplier for assessment, the SRMF pipeline runs autonomously:

```
pre_compute → identity → [adverse_media, disclosure] → scoring → narrative
                              (parallel)                    ↓
                                                     gap_filler (if low confidence)
```

Each agent researches the supplier using external tools (OpenSanctions, GLEIF, OpenCorporates, BrightData web search, World Bank, CPI) and records structured findings. The scoring agent applies the risk framework across 7 themes (T1-T7), and the narrative agent produces a markdown report with evidence citations.

**Output**: Traffic-light risk rating, confidence grade (A-C), composite score, per-theme breakdowns, red flags, EDD recommendation, and a full narrative report.

## Getting Started

### Prerequisites

- Docker and Docker Compose
- An [OpenRouter](https://openrouter.ai/) API key (for LLM inference)
- A self-hosted [OpenSanctions/Yente](https://www.opensanctions.org/yente/) instance (for sanctions screening)

### Setup

1. **Clone and configure environment**

   ```bash
   git clone <repo-url> && cd sme2
   cp .env.example .env
   # Edit .env - set OPENROUTER_API_KEY, OPENSANCTIONS_BASE_URL, JWT_SECRET_KEY at minimum
   ```

2. **Start all services**

   ```bash
   docker-compose up
   ```

   This starts PostgreSQL, Redis, the backend API, the ARQ worker, and the frontend.

3. **Run database migrations and seed config**

   ```bash
   docker-compose exec backend alembic upgrade head
   docker-compose exec backend python seed.py
   ```

4. **Access the app**

   - Frontend: http://localhost:5100
   - Backend API: http://localhost:8100/docs (Swagger UI)

### Default Accounts

After seeding, register a new account through the UI. The first admin account should be created by updating the user's role directly in the database or via the registration endpoint.

## Development

### Backend

```bash
cd backend
python -m venv .venv
.venv/bin/pip install -e ".[dev]"

# Run tests (requires postgres on :5433, redis on :6380)
.venv/bin/python -m pytest tests/ -q

# Run a single test
.venv/bin/python -m pytest tests/test_auth.py::test_login_success -q

# Lint
.venv/bin/ruff check .
.venv/bin/ruff format .

# Create a migration
.venv/bin/python -m alembic revision --autogenerate -m "description"
```

### Frontend

```bash
cd frontend
npm install
npm run dev -- -p 5100

# Tests
npm test

# Lint
npm run lint
```

### Environment Variables

See [.env.example](.env.example) for all configuration options, including:

- Database and Redis connection strings
- JWT secret and token expiry
- OpenRouter API key and model selection
- Per-agent step and external call budgets
- BrightData MCP URL (for web research)
- SMTP settings (for password reset emails)

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Frontend | Next.js 16, React 19, TypeScript 5, Tailwind CSS v4, shadcn/ui |
| Backend | FastAPI, SQLAlchemy 2.0 (async), Alembic, ARQ, Pydantic v2 |
| Pipeline | LangGraph, LangChain, OpenRouter |
| Database | PostgreSQL 17 |
| Cache/Queue | Redis 8 |
| Testing | pytest (backend), Vitest (frontend) |

## Project Structure

```
sme2/
├── backend/
│   ├── app/
│   │   ├── api/          # Route handlers (auth, users, assessments, srmf-configs)
│   │   ├── models/       # SQLAlchemy ORM models
│   │   ├── schemas/      # Pydantic request/response models
│   │   ├── services/     # Business logic and SRMF integration layer
│   │   ├── middleware/    # JWT authentication
│   │   ├── workers/      # ARQ job definitions
│   │   ├── config.py     # App settings (Pydantic BaseSettings)
│   │   └── main.py       # FastAPI app entry point
│   ├── lib/srmf/         # SRMF pipeline library (git subtree)
│   ├── alembic/          # Database migrations
│   └── tests/
├── frontend/
│   └── src/
│       ├── app/          # Next.js App Router pages
│       ├── components/   # React components (UI + admin config editors)
│       └── lib/          # API client, auth context, utilities
├── docs/                 # Architecture documentation
├── docker-compose.yml
└── .env.example
```

## License

Proprietary. All rights reserved.
