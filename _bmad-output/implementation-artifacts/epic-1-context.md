# Epic 1 Context: Platform Foundation

<!-- Compiled from planning artifacts. Edit freely. Regenerate with compile-epic-context if planning docs change. -->

## Goal

Establish the minimum substrate that every subsequent epic builds on: the Python project scaffolded with all six packages and enforced import boundaries, Docker Compose with PostgreSQL + LocalStack, environment-driven configuration via pydantic-settings, API-key authentication, database connection pool and Alembic baseline, both service entry points with health checks and graceful shutdown, and structured JSON logging with trace propagation. No business tables and no domain logic are created in this epic.

## Stories

- Story 1.1: Project Scaffold & Package Structure *(done)*
- Story 1.2: Local Development Environment
- Story 1.3: Configuration & Environment Management
- Story 1.4: Database Connection & Alembic Baseline
- Story 1.5: API Service Entry Point & Health Checks
- Story 1.6: Worker Service Entry Point
- Story 1.7: API Authentication Middleware
- Story 1.8: Structured Logging & Observability Baseline

## Requirements & Constraints

- All six packages must be importable as `financial_ai.*`; import direction is `domain ← application ← infrastructure` — domain must not import infrastructure or application
- Both services have their own Docker entry points: `Dockerfile.api` (uvicorn) and `Dockerfile.worker` (python -m); `docker compose up` starts PostgreSQL + LocalStack SQS without real AWS credentials
- All config loaded exclusively from environment variables via `pydantic-settings BaseSettings`; missing required vars raise `ValidationError` at startup; no secret field has a non-empty hardcoded default
- API key auth via `X-API-Key` header on every endpoint except `/health`; auth logic lives only in `api/middleware/auth.py` — zero imports from domain or application
- Error responses always follow shape: `{"error": {"code": "SCREAMING_SNAKE", "message": "…", "trace_id": "…"}}` on all 4xx/5xx
- Alembic baseline migration creates `alembic_version` only — no business tables in Epic 1
- Structured JSON logs contain at minimum: `timestamp`, `level`, `event`, `service`, `trace_id`, `correlation_id`; API key value, DB password, AWS credentials, and raw monetary fields never appear in any log
- OpenTelemetry SDK initialised at startup; no-op when `OTEL_EXPORTER_OTLP_ENDPOINT` is absent

## Technical Decisions

**Project structure (AD-1, AD-3):**
- Six packages under `src/financial_ai/`: `domain`, `application`, `infrastructure`, `api`, `worker`
- Managed with `uv` and `pyproject.toml`; Python 3.14 (`.python-version`)
- Two `[project.scripts]` entry points: `financial-ai-api` and `financial-ai-worker`
- `tests/unit`, `tests/integration`, `tests/e2e` directories created in Story 1.1

**Async concurrency (AD-17):**
- `api/` and `worker/` use `asyncio`; all route handlers and Worker entry points are `async def`
- SQLAlchemy asyncio extension: `AsyncSession`, `create_async_engine`
- boto3 SQS calls dispatched via `asyncio.to_thread()`; boto3 clients are module-level singletons (thread-safe, never recreated per message)
- FastAPI uses `lifespan` context manager (no `@app.on_event`)

**Docker Compose (AD-2):**
- PostgreSQL on configurable port; LocalStack for SQS
- SQS queue created automatically on LocalStack startup (init script or healthcheck)
- `docker compose build` builds both images from same source tree

**Database (AR-10):**
- Async engine with explicit pool settings (`pool_size`, `max_overflow`, `pool_pre_ping=True`) from config
- Engine initialised on startup, `await engine.dispose()` on shutdown (API lifespan + Worker main loop)
- `AsyncSession` via `async_sessionmaker`; sessions always closed after use
- `langgraph` schema deferred to Epic 3

**Worker loop (AR-06):**
- Polls SQS `receive_message` in async loop; SIGTERM/SIGINT sets a shutdown flag
- No business processing in Epic 1 — unrecognised messages are logged and left to redeliver
- `asyncio.gather(*tasks, return_exceptions=True)` awaited before exit; `CancelledError` handled cleanly

## Cross-Story Dependencies

- Story 1.2 (Docker Compose) must be in place before integration tests in Stories 1.4–1.8 can run against real services
- Story 1.3 (config) is a prerequisite for Stories 1.4–1.8 (all services read config at startup)
- Story 1.4 (DB connection + Alembic) is a prerequisite for any subsequent epic that writes to the database
- Stories 1.5 and 1.6 (service entry points) establish the app shells that Stories 1.7 (auth) and 1.8 (logging) wire into
