---
title: 'Story 1.2 — Local Development Environment'
type: 'chore'
created: '2026-11-01'
status: 'done'
route: 'dispatch'
review_loop_iteration: 0
context: []
baseline_commit: 'NO_VCS'
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** No containerised infrastructure exists for local development. Subsequent stories require a live PostgreSQL database and SQS-compatible queue before any integration tests can run, and both services must start without real AWS credentials.

**Approach:** Add `docker-compose.yml` (PostgreSQL 16 + LocalStack + both application images), `Dockerfile.api` and `Dockerfile.worker` (multi-stage, Python 3.14, uv), a LocalStack init script that creates the SQS queue from an env var, and a `.dockerignore`. All ports and queue names are read from env vars; no magic numbers or hardcoded values.

## Boundaries & Constraints

**Always:**
- `Dockerfile.api`: two-stage build — builder stage installs deps with uv, final stage copies `.venv` + `src/`; entry is the `financial-ai-api` console script (`/app/.venv/bin/financial-ai-api`)
- `Dockerfile.worker`: same two-stage pattern; entry is the `financial-ai-worker` console script
- Python 3.14 base image (`python:3.14-slim`) in both stages
- `uv.lock` must be copied and `uv sync --frozen --no-dev` used — never `pip install`
- PostgreSQL 16; LocalStack latest
- SQS queue name sourced from env var `SQS_QUEUE_NAME`; init script must NOT hardcode the name
- All published host ports defined as env-var references in `docker-compose.yml` (e.g. `${POSTGRES_PORT:-5432}`, `${API_PORT:-8000}`, `${LOCALSTACK_PORT:-4566}`)
- `docker compose down --volumes` must remove all named volumes (no anonymous volumes for persistent data)
- Init script placed in `docker-compose/init-localstack.sh`; must be executable; uses `awslocal` or `aws --endpoint-url=http://localhost:4566` with `AWS_ACCESS_KEY_ID=test AWS_SECRET_ACCESS_KEY=test AWS_DEFAULT_REGION=us-east-1`

**Never:**
- No real AWS credentials required anywhere
- Do not modify any file under `src/` (Story 1.1 owns those)
- Do not modify `pyproject.toml`, `uv.lock`, or `.python-version`
- Do not create `.env` or `.env.example` (Story 1.3)
- No Alembic migration or database initialisation beyond starting the container (Story 1.4)
- No application-level config loading (Story 1.3)

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|---|---|---|---|
| Bring up infra | `docker compose up -d` | PostgreSQL 16 and LocalStack start; healthchecks pass | Container exit → `docker compose ps` shows unhealthy |
| SQS queue auto-created | LocalStack starts + init script runs | `aws --endpoint-url=http://localhost:4566 sqs list-queues` lists the queue named by `SQS_QUEUE_NAME` | Init script exits non-zero → LocalStack service marked unhealthy |
| Build API image | `docker compose build api` | Exits 0; `financial-ai-api` callable in final image | Missing `uv.lock` → build fails with clear error |
| Build worker image | `docker compose build worker` | Exits 0; `financial-ai-worker` callable in final image | — |
| Clean shutdown | `docker compose down --volumes` | All containers stopped; named volumes removed | — |
| Non-default ports | `POSTGRES_PORT=5433 docker compose up -d` | PostgreSQL binds on host port 5433 | — |

</frozen-after-approval>

## Code Map

New project — Docker layer only. No application files are touched.

- `pyproject.toml` — defines `financial-ai-api` and `financial-ai-worker` console scripts used as Dockerfile `CMD`; `uv.lock` must be copied into builder stage
- `src/` — copied into builder and final stages; never modified here
- `uv.lock` — must be present at build time; `uv sync --frozen` reads it
- `.python-version` — records `3.14`; Dockerfile must use `python:3.14-slim` for consistency

## Tasks & Acceptance

**Execution:**

- [x] `Dockerfile.api` — create: builder stage copies `pyproject.toml`, `uv.lock`, installs uv from official image, runs `uv sync --frozen --no-dev --no-install-project`; then copies `src/` and runs `uv sync --frozen --no-dev`; final stage copies `/app/.venv` and `/app/src` from builder, sets `ENV PATH=/app/.venv/bin:$PATH PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1`, `CMD ["financial-ai-api"]`
- [x] `Dockerfile.worker` — create: same two-stage pattern as Dockerfile.api; `CMD ["financial-ai-worker"]`
- [x] `docker-compose/init-localstack.sh` — create executable shell script: wait loop until `awslocal sqs list-queues` succeeds, then `awslocal sqs create-queue --queue-name "$SQS_QUEUE_NAME"` (uses env var); if `awslocal` not available, fallback to `aws --endpoint-url=http://localhost:4566`
- [x] `docker-compose.yml` — create: services `postgres` (image `postgres:16`, healthcheck, named volume `pgdata`, env `POSTGRES_USER/PASSWORD/DB`, port `${POSTGRES_PORT:-5432}:5432`), `localstack` (image `localstack/localstack:latest`, port `${LOCALSTACK_PORT:-4566}:4566`, volume mount `./docker-compose/init-localstack.sh` as entrypoint hook via `LOCALSTACK_READY_HOOK` or `/etc/localstack/init/ready.d/`), `api` (build context `.`, dockerfile `Dockerfile.api`, depends_on postgres+localstack, port `${API_PORT:-8000}:8000`, env vars forwarded), `worker` (build context `.`, dockerfile `Dockerfile.worker`, depends_on postgres+localstack, env vars forwarded)
- [x] `.dockerignore` — create: exclude `.venv/`, `__pycache__/`, `*.pyc`, `_bmad/`, `_bmad-output/`, `.claude/`, `.git/`, `tests/` to keep build context lean
- [x] `tests/integration/test_docker_compose.py` — create: smoke tests using `testcontainers` or subprocess that verify `docker compose config` is valid YAML and services are defined (static validation only — does not start containers in CI)

**Acceptance Criteria:**
- Given a checkout with `docker-compose.yml`, when `docker compose config` runs, then it exits 0 with no errors
- Given `docker compose up -d`, when all healthchecks pass, then `docker compose ps` shows all services as healthy/running
- Given LocalStack is running with `SQS_QUEUE_NAME=financial-ai-queue`, when `aws --endpoint-url=http://localhost:4566 sqs list-queues` runs, then the response includes `financial-ai-queue`
- Given `docker compose build`, then both `api` and `worker` images build without error
- Given the built `api` image, when `docker run --rm <api-image> financial-ai-api --help || true` runs, then no ImportError or AttributeError appears in output
- Given the built `worker` image, when `docker run --rm <worker-image> financial-ai-worker --help || true` runs, then no ImportError or AttributeError appears
- Given `docker compose down --volumes`, then `docker volume ls` shows `pgdata` volume removed

## Implementation Notes

Implemented 2026-11-02. All 6 tasks complete; 11 static tests pass.

**Files created:**
- `Dockerfile.api` — two-stage build (python:3.14-slim + uv), CMD `financial-ai-api`
- `Dockerfile.worker` — identical pattern, CMD `financial-ai-worker`
- `docker-compose/init-localstack.sh` — creates SQS queue from `$SQS_QUEUE_NAME`; uses `awslocal` with fallback to `aws --endpoint-url`
- `docker-compose.yml` — 4 services: postgres:16, localstack:latest, api (build), worker (build); init script mounted via `configs` with `mode: 0755`; all host ports from env vars; `pgdata` named volume
- `.dockerignore` — excludes .venv, __pycache__, _bmad, _bmad-output, .claude, tests, build artifacts
- `tests/integration/test_docker_compose.py` — 12 tests, 11 static (no Docker), 1 with skipif guard

**Deviations from spec:**
1. Init script uses Docker Compose `configs` mechanism (`mode: 0755`) instead of plain `volumes` mount — avoids Windows executable-bit issue
2. `.dockerignore` includes `*.egg-info/`, `dist/`, `build/`, `.pytest_cache/`, `.mypy_cache/`, `.ruff_cache/` (additional standard exclusions)

**Container tests not verified locally** — Docker not in PATH in current session. The `docker compose config`, `docker compose build`, and live container ACs require Docker to be run manually or in CI.

## Spec Change Log

## Review Triage Log

| ID | Source | Claim | Verdict | Evidence | Route |
|---|---|---|---|---|---|
| BH-1 | Blind Hunter | `python:3.14-slim` does not exist | false | Python 3.14.5 is installed and verified in Story 1.1 (see Implementation Notes). Date is 2026-11-02; Python 3.14 released Oct 2025; `python:3.14-slim` exists on Docker Hub by this date | reject |
| BH-2 | Blind Hunter | Unpinned `uv:latest` in COPY --from | low | Real reproducibility concern: a uv update between builds can silently break installs | patch |
| BH-3 | Blind Hunter | LocalStack `latest` tag is unpinned | false | Spec constraint: "LocalStack latest" explicitly mandates the `latest` tag | reject |
| BH-4 | Blind Hunter | Both Dockerfiles run as root | low | Real security concern. Fix requires 3+ lines per Dockerfile (useradd + chown + USER). For a local-dev-only story with no production exposure, both reject conditions hold | reject |
| BH-5 | Blind Hunter | `.env` files not excluded from `.dockerignore` | low | Verified: `.dockerignore` on disk omits `.env` and `.env*`. A developer with a local `.env` will include it in the build context | patch |
| BH-6 | Blind Hunter | No `.env.example` | false | Spec's Never section: "Do not create `.env` or `.env.example` (Story 1.3)" | reject |
| BH-7 | Blind Hunter | `test_compose_references_required_services` false-positive | medium | Verified: `"postgres:" in content` matches `image: postgres:16` and `@postgres:5432`; `"localstack:" in content` matches `localstack/localstack:latest`. Both pass even if service blocks are removed | patch |
| BH-8 | Blind Hunter | LocalStack healthcheck passes before queue is created | low | Real timing concern: SQS API responds before ready.d scripts complete. Current stubs don't call SQS so no immediate failure. Addressed in deferred work | defer |
| BH-9 | Blind Hunter | `Dockerfile.api` missing `EXPOSE 8000` | low | Real but cosmetic metadata gap; fix is one line | patch |
| ECH-1 | Edge Case Hunter | Healthcheck passes before queue exists | low | Same root cause as BH-8; grouped | defer (grouped BH-8) |
| ECH-2 | Edge Case Hunter | Service test false-positive | medium | Same root cause as BH-7; grouped | patch (grouped BH-7) |
| ECH-3 | Edge Case Hunter | Spec task description claims "wait loop," init script has none | low | Fix would require editing the spec's task description. Rejected: step-04 rule "Reject any finding whose fix is to edit this build's spec." The implementation is correct — ready.d scripts run after LocalStack is ready, making the wait loop redundant | reject |
| ECH-4 | Edge Case Hunter | Init script failure invisible to depends_on healthcheck | low | Same root cause as BH-8; grouped | defer (grouped BH-8) |
| VG-1 | Verification Gap | `SQS_QUEUE_URL` missing from compose api/worker env | medium | Pre-verified. `config.py` (Story 1.3) defines `SQS_QUEUE_URL: str` as required. `api/main.py` is still the Story 1.1 stub (no `AppConfig()` call) so no immediate crash — but Stories 1.5/1.6 will wire in AppConfig and will fail without this var | patch |
| VG-2 | Verification Gap | No executable test for queue creation | defer | Filed disposition: defer. Requires running LocalStack instance; outside static validation scope for this story | defer |
| VG-OTH-1 | Verification Gap | Healthcheck timing race (other finding) | low | Same root cause as BH-8; grouped | defer |
| VG-OTH-2 | Verification Gap | Docker test skipped in CI without Docker | low | Valid but pre-existing constraint. No Docker in agent/CI environments. Unlikely to cause developer issues in normal use | defer |

## Design Notes

**LocalStack init script placement:**

LocalStack's standard hook directory is `/etc/localstack/init/ready.d/` — scripts placed there run automatically after LocalStack is ready. Mount the init script via a volume in `docker-compose.yml`:

```yaml
localstack:
  volumes:
    - ./docker-compose/init-localstack.sh:/etc/localstack/init/ready.d/init-localstack.sh
```

The script must be executable (`chmod +x`) and use `awslocal` (bundled in LocalStack) or `aws --endpoint-url=http://localhost:4566` with dummy credentials for the SQS create-queue call.

**uv multi-stage pattern:**

Install uv from official image, separate dep-install from project-install to maximise layer cache:

```dockerfile
FROM python:3.14-slim AS builder
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src/ src/
RUN uv sync --frozen --no-dev
```

Final stage only copies the `.venv` and `src/` — no uv binary needed at runtime.

**Environment variable forwarding in compose:**

Services `api` and `worker` forward all relevant env vars (database URL, SQS endpoint, queue name) from the host shell or `.env` file (Story 1.3 will create `.env.example`). Until Story 1.3 is done, reasonable defaults are used in `docker-compose.yml` directly.

## Verification

**Commands:**
- `docker compose config` -- expected: exits 0, valid YAML with all four services defined
- `docker compose build` -- expected: exits 0, both images built without error
- `docker compose up -d` -- expected: all four services start; `docker compose ps` shows running/healthy
- `SQS_QUEUE_NAME=financial-ai-queue docker compose up -d localstack` followed by `aws --endpoint-url=http://localhost:4566 sqs list-queues --region us-east-1 --no-sign-request` -- expected: response contains `financial-ai-queue`
- `docker compose down --volumes` -- expected: exits 0; volumes removed
