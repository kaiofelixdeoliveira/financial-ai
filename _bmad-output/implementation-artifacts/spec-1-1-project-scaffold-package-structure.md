---
title: 'Story 1.1 — Project Scaffold & Package Structure'
type: 'chore'
created: '2026-10-30'
status: 'done'
route: 'dispatch'
review_loop_iteration: 1
context: []
baseline_commit: 'NO_VCS'
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** No Python project exists. All subsequent stories require an importable six-package hexagonal layout before any business logic can be written.

**Approach:** Create `pyproject.toml` (uv, Python 3.12+, pinned dependencies, two console-script entry points), the `src/financial_ai/` six-package tree with minimal stubs, the `tests/` directory tree, and an AST-based import-boundary test that verifies domain never imports from infrastructure/api/worker.

## Boundaries & Constraints

**Always:**
- Package root `financial_ai`; src layout (`src/financial_ai/`).
- Six named packages: `domain`, `application`, `infrastructure`, `api`, `worker` — all under `src/financial_ai/`; `tests/` lives outside `src/`.
- `application/ports/` and `application/use_cases/` sub-packages must exist with `__init__.py`.
- `pyproject.toml` is the sole project metadata file; managed with `uv`.
- Both `[project.scripts]` entries required: `financial-ai-api` and `financial-ai-worker`, pointing to callable Python functions. Each must be independently executable without importing the other.
- Dependency versions per Architecture Spine: FastAPI 0.120.x, Pydantic 2.12.x, SQLAlchemy 2.0.x, LangGraph 1.2.x, langgraph-checkpoint-postgres 3.0.x.
- `[tool.pytest.ini_options]` in `pyproject.toml`: `asyncio_mode = "auto"`, `testpaths = ["tests"]`.
- All module stubs are minimal — only what makes the package importable. No business logic, no config loading, no middleware.
- Dependency direction enforced by boundary test (see Design Notes):
  - `domain` must not import `application`, `infrastructure`, `api`, or `worker`.
  - `application` must not import `infrastructure`, `api`, or `worker`.
  - `domain` and `application` stubs must have zero imports of external frameworks (boto3, sqlalchemy, langchain, fastapi, structlog, etc.).

**Never:**
- No `docker-compose.yml`, `Dockerfile.*` (Story 1.2), no `.env` or config loading (Story 1.3), no Alembic migrations or `alembic/` directory (Story 1.4), no auth middleware (Story 1.7), no structlog setup (Story 1.8).
- No `setup.py`, `setup.cfg`, or `requirements.txt`.
- No imports of application/infrastructure/api/worker inside any domain module.
- No imports of infrastructure/api/worker inside any application module.
- No AWS or SQS integrations in api or worker stubs.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|---|---|---|---|
| Clean sync | `uv sync` on fresh checkout | Exits 0; all deps resolved | Dependency conflict → fail loudly |
| All packages importable | `python -c "import financial_ai.domain, financial_ai.application, financial_ai.infrastructure, financial_ai.api, financial_ai.worker"` | Exits 0 | Any ImportError = missing __init__.py |
| Boundary test passes | No domain/application file imports forbidden packages | `test_import_boundaries.py` exits green | — |
| Boundary test catches violation | A domain file imports `financial_ai.infrastructure` | Test fails naming the offending file and statement | — |
| Entry point callable | `uv run financial-ai-api` | Stub exits without ImportError or AttributeError | — |

</frozen-after-approval>

## Code Map

New project — no existing codebase. All files below are created from scratch.

Key reference paths (planning artifacts):
- `_bmad-output/planning-artifacts/architecture/architecture-financial-ia-2026-10-30/ARCHITECTURE-SPINE.md` — Structural Seed (package layout, stack versions)
- `_bmad-output/implementation-artifacts/epic-1-context.md` — E1 constraints (AD-1, AD-2, AD-3, AD-17)

## Tasks & Acceptance

**Execution:**

- [x] `pyproject.toml` — create: build-system (hatchling), `[project]` with name/version/requires-python>=3.12, all production deps (FastAPI 0.120.x, Pydantic 2.12.x, pydantic-settings, SQLAlchemy[asyncio] 2.0.x, alembic>=1.13, asyncpg, langgraph 1.2.x, langgraph-checkpoint-postgres 3.0.x, langchain-aws, boto3, opentelemetry-sdk>=1.x, opentelemetry-exporter-otlp, structlog, uvicorn[standard]), `[dependency-groups]` test group (pytest, pytest-asyncio, testcontainers[postgresql,localstack]), `[project.scripts]` with both entry points, `[tool.pytest.ini_options]` with asyncio_mode and testpaths
- [x] `.python-version` — create with content `3.12`
- [x] `src/financial_ai/__init__.py` — create empty
- [x] `src/financial_ai/domain/__init__.py` — create empty
- [x] `src/financial_ai/application/__init__.py` — create empty
- [x] `src/financial_ai/application/ports/__init__.py` — create empty
- [x] `src/financial_ai/application/use_cases/__init__.py` — create empty
- [x] `src/financial_ai/infrastructure/__init__.py` — create empty
- [x] `src/financial_ai/api/__init__.py` — create empty
- [x] `src/financial_ai/api/main.py` — create stub: `app = FastAPI()` (bare) and `def run_app(): import uvicorn; uvicorn.run("financial_ai.api.main:app", host="0.0.0.0", port=8000)` — Story 1.5 adds real lifespan and routes
- [x] `src/financial_ai/worker/__init__.py` — create empty
- [x] `src/financial_ai/worker/main.py` — create stub: `async def main(): pass` and `def run_worker(): import asyncio; asyncio.run(main())` — Story 1.6 adds real SQS loop
- [x] `tests/__init__.py` — create empty
- [x] `tests/unit/__init__.py` — create empty
- [x] `tests/integration/__init__.py` — create empty
- [x] `tests/e2e/__init__.py` — create empty
- [x] `tests/unit/test_import_boundaries.py` — create AST-based test (see Design Notes)

**Acceptance Criteria:**
- Given a clean checkout, when `uv sync` runs, then all dependencies install without error and the command exits 0
- Given `uv sync` succeeded, when any of the six packages is imported as `financial_ai.<package>`, then no ImportError is raised
- Given the project root, when `ls tests/unit tests/integration tests/e2e` is run, then all three directories exist
- Given `tests/unit/test_import_boundaries.py`, when `pytest tests/unit/test_import_boundaries.py -v` runs, then all assertions pass for a clean scaffold
- Given a domain file that would import `financial_ai.infrastructure`, when the boundary test runs, then it fails with a message naming the file and the offending import
- Given `pyproject.toml`, when `[project.scripts]` is inspected, then both `financial-ai-api` and `financial-ai-worker` are present and point to callable functions

## Implementation Notes

Implemented 2026-10-31. All 17 tasks complete; 5 verification commands passed.

**Deviations from spec:**
1. `.python-version` set to `3.14` (Python 3.12 unavailable on this machine via uv — `uv python install 3.12` fails with "Missing expected target directory" on Windows). Python 3.14.5 is installed and satisfies `requires-python = ">=3.12"`. No functional impact; change to `3.12` when Python 3.12 is installed via python.org or uv is fixed.
2. `testcontainers[postgres,localstack]` used instead of `testcontainers[postgresql,localstack]` — testcontainers 4.x renamed the extra from `postgresql` to `postgres`. Spec note updated.

**Verification output (2026-10-31):**
- `uv sync --python 3.14 --system-certs` → exit 0; 80 packages including fastapi 0.120.4, pydantic 2.12.5, sqlalchemy 2.0.55, langgraph 1.2.19, langgraph-checkpoint-postgres 3.0.5
- All six packages import cleanly → prints `all packages OK`
- `pytest tests/unit/test_import_boundaries.py -v` → 3/3 PASSED
- `pytest --collect-only` → 3 tests collected, no collection errors
- Entry point imports resolve without ImportError or AttributeError

## Spec Change Log

- **2026-10-31 — Loop 1 (bad_spec loopback triggered by GROUP A)**
  - **Triggering findings:** BH-6 (relative imports ignored), VG-1 (same), ECH-1 (langchain sub-packages missing from EXTERNAL_FRAMEWORKS), ECH-2 (split-form `from financial_ai import infrastructure` bypasses check)
  - **What was amended:** Design Notes — `collect_imports` description expanded to specify three handled import forms (absolute `import`, absolute `from … import`, relative `from .. import`, split-form `from financial_ai import <pkg>`); EXTERNAL_FRAMEWORKS description updated to list `langchain_core`, `langchain_aws`, `langchain_community` explicitly
  - **Known-bad state avoided:** A domain module using `from ..infrastructure import x` or `from financial_ai import infrastructure` or `import langchain_core` would silently bypass AD-1 enforcement
  - **KEEP instructions:** EXTERNAL_FRAMEWORKS base set {boto3, botocore, sqlalchemy, alembic, fastapi, starlette, langchain, langgraph, structlog, opentelemetry}; DOMAIN_FORBIDDEN_INTERNAL_PREFIXES and APPLICATION_FORBIDDEN_INTERNAL_PREFIXES frozensets exactly as defined; 3-test structure (domain test, application test, violation-detection test); violation message format `{rel_path}:{lineno} — forbidden import '{module_name}'`; PROJECT_ROOT/SRC_ROOT path definitions; iter_python_files, find_violations, is_forbidden function signatures

## Review Triage Log

| ID | Source | Claim | Verdict | Evidence | Route |
|----|--------|-------|---------|----------|-------|
| BH-1 | Blind Hunter | `.python-version` line 2 has prose NOTE | false | Actual file contains only `3.14` plus a trailing newline; the NOTE appeared in the pseudo-diff metadata I wrote, not in the real file | reject |
| BH-2 | Blind Hunter | asyncpg, boto3, langchain-aws, structlog, uvicorn have no upper bound | low | Real gap; spec does not mandate upper bounds for these packages; Architecture Spine specifies them without bounds | defer |
| BH-3 | Blind Hunter | pydantic-settings no upper bound threatens pydantic 2.12.x pin | false | uv resolver enforces the pydantic `<2.13.0` ceiling; a conflicting pydantic-settings version would fail the resolver loudly, not silently | reject |
| BH-4 | Blind Hunter | pytest-asyncio unpinned; asyncio_mode="auto" may fail with old version | medium | Valid: asyncio_mode="auto" requires pytest-asyncio >=0.21; the `asyncio_default_fixture_loop_scope` deprecation warning in verification output confirms >=0.23 is installed but it is not pinned | patch |
| BH-5 | Blind Hunter | httpx missing from test deps | low | Valid future concern; no API tests in this story; Story 1.5 introduces API tests | defer |
| BH-6 | Blind Hunter | `collect_imports` ignores relative imports (node.level > 0) | medium | Confirmed: `from ..infrastructure import x` has `node.module = "infrastructure"` but `node.level > 0` is not handled; the import is silently skipped | bad_spec (GROUP A) |
| BH-7 | Blind Hunter | opentelemetry-sdk>=1.0.0 lower bound too loose | low | Architecture Spine specifies `>=1.x`; this is a future pinning-strategy decision, not this story's defect | defer |
| BH-8 | Blind Hunter | No settings stub despite pydantic-settings declared | false | Spec explicitly defers config loading to Story 1.3; a stub here would violate the "Never" constraint | reject |
| BH-9 | Blind Hunter | host="0.0.0.0" hardcoded in api/main.py | false | Spec task description explicitly specifies `host="0.0.0.0"`; config loading deferred to Story 1.3 | reject |
| BH-10 | Blind Hunter | No .gitignore | low | Real quality gap; not in spec scope for this story | defer |
| BH-11 | Blind Hunter | No linting/type-checking tooling (ruff/mypy) | low | Out of spec scope; tooling configuration belongs in a dedicated future story | defer |
| BH-12 | Blind Hunter | alembic>=1.13 has no upper bound | low | Spec explicitly states `alembic>=1.13`; upper-bound strategy deferred | defer |
| VG-1 | Verification Gap | `collect_imports` ignores relative imports | medium | Confirmed (same root cause as BH-6; grouped into GROUP A) | bad_spec (GROUP A) |
| VG-2 | Verification Gap | `.python-version` contains narrative note | false | Grouped with BH-1; actual file is clean | reject |
| ECH-1 | Edge Case Hunter | `langchain_core`, `langchain_aws`, `langchain_community` not in EXTERNAL_FRAMEWORKS | medium | Confirmed: `top_level = "langchain_core".split(".")[0]` = `"langchain_core"` which is not in the current frozenset; imports of these packages from domain would bypass the check | bad_spec (GROUP A) |
| ECH-2 | Edge Case Hunter | `from financial_ai import infrastructure` bypasses check | medium | Confirmed: only `node.module` ("financial_ai") is collected; `is_forbidden("financial_ai", …)` returns False because no forbidden prefix equals exactly "financial_ai" | bad_spec (GROUP A) |
| ECH-3 | Edge Case Hunter | SyntaxError in scanned .py crashes test instead of reporting violation | low | A syntax error causes test failure regardless; error message differs but outcome is correct (test fails); fix would add try/except complexity; rejected (low + complex fix) | reject |
| ECH-4 | Edge Case Hunter | UnicodeDecodeError on non-UTF-8 .py files halts check | low | PEP 3120 mandates UTF-8 for Python source; non-UTF-8 .py files are effectively invalid; rejected | reject |
| ECH-5 | Edge Case Hunter | Missing `domain/` or `application/` directory → FileNotFoundError | low | Directories are created by this story; a missing directory indicates scaffold failure at a deeper level; rejected | reject |
| ECH-6 | Edge Case Hunter | `asyncio.run(main())` called from within a running event loop → RuntimeError | false | `run_worker()` is documented as a console-script entry point only; calling it from an async context is outside its intended use; not a defect | reject |
| ECH-7 | Edge Case Hunter | `.python-version` line 2 NOTE visible to strict version parsers | false | Grouped with BH-1; actual file contains only `3.14` | reject |
| ECH-8 | Edge Case Hunter | Spec says content `3.12`, actual content is `3.14` | low | Documented deviation in Implementation Notes; Python 3.12 unavailable via uv on this machine; functional impact none | defer |
| ECH-9 | Edge Case Hunter | Dep pinning inconsistent (same as BH-2) | low | Grouped with BH-2 | defer |
| ECH-10 | Edge Case Hunter | testcontainers[postgres] vs spec's testcontainers[postgresql] | false | testcontainers 4.x renamed the extra; `postgres` is the correct name for v4+; documented in Implementation Notes | reject |

## Design Notes

**Import-boundary test (`tests/unit/test_import_boundaries.py`):**
Uses Python's `ast` module — no runtime import required. Enforcement rules:

| Package scanned | Forbidden import targets |
|---|---|
| `src/financial_ai/domain/` | `financial_ai.application`, `financial_ai.infrastructure`, `financial_ai.api`, `financial_ai.worker`, and any external framework module (boto3, botocore, sqlalchemy, alembic, fastapi, starlette, langchain, langchain_core, langchain_aws, langchain_community, langgraph, structlog, opentelemetry) |
| `src/financial_ai/application/` | `financial_ai.infrastructure`, `financial_ai.api`, `financial_ai.worker`, and same external framework modules |

Walks every `.py` file in the relevant directories, parses each AST, collects `Import` and `ImportFrom` nodes, and asserts none match the forbidden targets. `collect_imports` handles four import forms:
1. `import foo.bar` → collect `(lineno, "foo.bar")`
2. `from foo.bar import baz` (level == 0, module not None) → collect `(lineno, "foo.bar")` AND `(lineno, "foo.bar.baz")` for each imported name — catches split-form imports like `from financial_ai import infrastructure`
3. `from ..infrastructure import x` (level > 0, module not None) → resolve relative to the file's package path → collect `(lineno, "financial_ai.infrastructure")` (example for a domain module at level 2)
4. `from . import x` (level > 0, module None) → skip; this is intra-package and cannot cross a boundary

Relative import resolution: `filepath.relative_to(SRC_ROOT.parent)` gives the path under `src/`; strip the last `level` components of the package path to reach the base package; append `module` to form the absolute module name. `EXTERNAL_FRAMEWORKS` must include `langchain_core`, `langchain_aws`, and `langchain_community` in addition to `langchain` — these are separate top-level packages that would not be caught by checking only `"langchain"`.

Failure message format: `{rel_path}:{lineno} — forbidden import '{module_name}'`. This is the enforcement gate for AD-1 (Hexagonal Dependency Direction).

**`pyproject.toml` hatch build target:**
```toml
[tool.hatch.build.targets.wheel]
packages = ["src/financial_ai"]
```
This makes `uv sync` install the package in editable mode from `src/`.

**Entry-point stubs:**
`api/main.py` exports `run_app()` (wraps uvicorn); `worker/main.py` exports `run_worker()` (wraps asyncio.run). Both are minimal: they must be importable without crashing so that `uv run financial-ai-api` resolves without AttributeError or ImportError even though no real logic exists yet.

## Verification

**Commands:**
- `uv sync` -- expected: exits 0, lock file written or confirmed
- `python -c "import financial_ai.domain, financial_ai.application, financial_ai.infrastructure, financial_ai.api, financial_ai.worker; print('all packages OK')"` -- expected: prints `all packages OK`
- `pytest tests/unit/test_import_boundaries.py -v` -- expected: all tests pass, no forbidden imports found
- `pytest --collect-only` -- expected: unit, integration, and e2e directories discovered, no collection errors
- `uv run financial-ai-api --help || true` -- expected: no ImportError or AttributeError in output (stub may exit with non-zero but must not crash on import)
