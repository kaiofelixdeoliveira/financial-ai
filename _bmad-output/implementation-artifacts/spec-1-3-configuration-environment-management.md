---
title: 'Story 1.3 — Configuration & Environment Management'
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

**Problem:** All subsequent stories (1.4–1.8) read service configuration at startup, but no config module exists. Hardcoded values or missing required vars would cause silent misconfiguration or confusing runtime failures.

**Approach:** Create `AppConfig` (pydantic-settings `BaseSettings`) in `src/financial_ai/infrastructure/config.py` that loads all service config from environment variables, raises `ValidationError` on missing required vars, and never exposes secret field values in logs. Document every variable in `.env.example` with safe placeholders.

## Boundaries & Constraints

**Always:**
- Config lives only in `src/financial_ai/infrastructure/config.py` — no config in `domain` or `application`.
- `config.py` must not import from `financial_ai.domain` or `financial_ai.application`.
- Required fields use no default (or `default=None`): `DATABASE_URL`, `API_KEY`, `SQS_QUEUE_URL`.
- `API_KEY` must be `SecretStr` from pydantic so the value never appears in repr, str, or logs.
- Optional fields with safe defaults: `AWS_DEFAULT_REGION="us-east-1"`, `LOG_LEVEL="INFO"`, `SERVICE_NAME="financial-ai"`, `OTEL_EXPORTER_OTLP_ENDPOINT=None`.
- `.env.example` documents every field with a safe, non-functional placeholder value.
- Unit tests cover: valid env → `AppConfig` loads; missing required var → `ValidationError`; secret fields have no hardcoded non-None default.

**Never:**
- No non-empty hardcoded default for `DATABASE_URL`, `API_KEY`, or `SQS_QUEUE_URL`.
- No `.env` file committed to version control (only `.env.example`).
- No Docker, Alembic, structlog, or middleware changes (out of scope for this story).
- Do not touch `docker-compose.yml`, `Dockerfile.*`, `sprint-status.yaml`.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|---|---|---|---|
| All required vars set | `DATABASE_URL`, `API_KEY`, `SQS_QUEUE_URL` in env | `AppConfig()` returns valid instance | N/A |
| Required var missing | `API_KEY` absent from env | `ValidationError` raised before any service starts | Caller catches and exits with error message |
| Secret field not in repr | `AppConfig(API_KEY="secret", ...)` | `str(config.API_KEY)` returns `'**********'` not the real value | N/A |
| Optional var absent | No `LOG_LEVEL` in env | `AppConfig().LOG_LEVEL == "INFO"` | N/A |
| OTEL endpoint absent | No `OTEL_EXPORTER_OTLP_ENDPOINT` | `AppConfig().OTEL_EXPORTER_OTLP_ENDPOINT is None` | N/A |
| `.env` file present | `.env` file with vars in project root | `AppConfig()` reads it automatically (pydantic-settings default) | N/A |

</frozen-after-approval>

## Code Map

- `src/financial_ai/infrastructure/__init__.py` — exists (empty stub from Story 1.1); config.py goes alongside it
- `src/financial_ai/infrastructure/config.py` — new; primary deliverable
- `.env.example` — new; documents all vars with safe placeholders
- `tests/unit/test_config.py` — new; unit tests for AppConfig
- `pyproject.toml` — already has `pydantic-settings>=2.0.0`; no changes needed
- `tests/unit/test_import_boundaries.py` — existing; import boundary enforcement; `infrastructure` must not import `domain`/`application` (config.py satisfies this by design)

## Tasks & Acceptance

**Execution:**

- [x] `src/financial_ai/infrastructure/config.py` — create: define `AppConfig(BaseSettings)` with all fields per constraints; use `model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")` for `.env` auto-load
- [x] `.env.example` — create: one line per field with `FIELD=<placeholder>` format; comments explain purpose and whether field is required
- [x] `tests/unit/test_config.py` — create: three tests covering valid load, missing required var raises ValidationError, and secret field default verification

**Acceptance Criteria:**
- Given all required env vars are set, when `AppConfig()` is called, then it returns a valid instance without error
- Given `API_KEY` is absent from the environment, when `AppConfig()` is called, then `ValidationError` is raised before startup proceeds
- Given `AppConfig` class definition, when its field defaults are inspected, then `DATABASE_URL`, `API_KEY`, and `SQS_QUEUE_URL` have no non-None hardcoded default
- Given `AppConfig(API_KEY="my-secret", DATABASE_URL="...", SQS_QUEUE_URL="...")`, when `str(config.API_KEY)` is called, then the actual secret value is not present in the string output
- Given all required env vars, when `uv run python -c "from financial_ai.infrastructure.config import AppConfig; AppConfig()"` is executed, then it exits 0
- Given existing import boundary test, when `pytest tests/unit/test_import_boundaries.py -v` runs, then it still passes (config.py imports nothing from domain or application)

## Implementation Notes

Implemented 2026-11-02. All 3 tasks complete; 9 tests pass (5 config + 4 boundary).

**Deviations from original spec sketch:**
1. `DATABASE_URL` typed as `SecretStr` (not `str`) — epic constraint requires "DB password never in logs"; SecretStr masking enforced at config level so all future callers benefit automatically.
2. Test count grew from 3 to 5 — `test_appconfig_raises_on_missing_required_var` is parametrized across all three required fields (DATABASE_URL, API_KEY, SQS_QUEUE_URL).
3. All `AppConfig()` instantiations in tests pass `_env_file=None` to prevent `.env` file from interfering with missing-var assertions.
4. `PydanticUndefined` sentinel imported from `pydantic_core` for identity comparison (not string comparison).

**Verification (2026-11-02):**
- `pytest tests/unit/test_config.py -v` → 5/5 PASSED
- `pytest tests/unit/test_import_boundaries.py -v` → 4/4 PASSED

## Spec Change Log

## Review Triage Log

| ID | Source | Claim | Verdict | Evidence | Route |
|----|--------|-------|---------|----------|-------|
| BH-1 | Blind Hunter | `DATABASE_URL: str` exposes DB password in repr/logs | medium | Confirmed: `str(AppConfig(...))` prints full connection string. Epic-1 constraint: DB password never in logs. | patch — changed to `SecretStr` |
| BH-2 | Blind Hunter | `os.environ.setdefault` in test leaks state | medium | Confirmed: not cleaned up by monkeypatch; does not override already-set vars | patch — replaced with `monkeypatch.setenv` |
| BH-3 | Blind Hunter | Imports inside test function body | low | Confirmed: `os`, `inspect`, `FieldInfo` inside function; `inspect` unused | patch — moved to module level |
| BH-4 | Blind Hunter | `str(default) == "PydanticUndefined"` fragile; `default is None` branch allows false pass | medium | Confirmed: sentinel repr could change; `None` branch lets `= None` default slip through | patch — use `default is PydanticUndefined` |
| BH-5 | Blind Hunter | Only API_KEY tested for missing-var ValidationError | medium | Confirmed: DATABASE_URL and SQS_QUEUE_URL gaps undetected | patch — parametrized across all three |
| BH-6 | Blind Hunter | No test for optional field overrides | low | Valid gap; not required by spec | defer |
| BH-7 | Blind Hunter | No `get_config()` / `@lru_cache` | low | Design suggestion beyond spec scope | defer |
| BH-8 | Blind Hunter | `str \| None` requires Python 3.10+ | false | Project `requires-python = ">=3.12"`; PEP 604 valid on 3.12+ | reject |
| BH-9 | Blind Hunter | No `extra` policy in `SettingsConfigDict` | low | Design preference; not required by spec | defer |
| VG-1 | Verification Gap | `default is None` branch + missing DATABASE_URL/SQS_QUEUE_URL tests | medium | Same root cause as BH-4 + BH-5; carried | patch (see BH-4, BH-5) |
| VG-2 | Verification Gap | `os.environ.setdefault` not cleaned up | medium | Same root cause as BH-2; carried | patch (see BH-2) |
| ECH-1 | Edge Case Hunter | `LOG_LEVEL` accepts any string | low | True; beyond spec scope | defer |
| ECH-3 | Edge Case Hunter | Empty string accepted for DATABASE_URL/SQS_QUEUE_URL | low | True; spec covers missing-var, not empty-string; beyond scope | defer |
| ECH-4 | Edge Case Hunter | Empty string accepted for API_KEY | low | Same as ECH-3 | defer |
| ECH-5/6 | Edge Case Hunter | `os.environ.setdefault` issues | medium | Same root cause as BH-2; carried | patch (see BH-2) |
| ECH-7 | Edge Case Hunter | Fragile PydanticUndefined string check | medium | Same root cause as BH-4; carried | patch (see BH-4) |
| ECH-8 | Edge Case Hunter | `.env` file can supply API_KEY, defeating missing-var test | medium | Confirmed (HIGH confidence): pydantic-settings reads `.env` as lower-priority fallback even when var deleted from env | patch — `_env_file=None` on all test AppConfig() calls |

## Design Notes

**`AppConfig` skeleton:**
```python
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

class AppConfig(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    DATABASE_URL: str
    API_KEY: SecretStr
    SQS_QUEUE_URL: str
    AWS_DEFAULT_REGION: str = "us-east-1"
    LOG_LEVEL: str = "INFO"
    SERVICE_NAME: str = "financial-ai"
    OTEL_EXPORTER_OTLP_ENDPOINT: str | None = None
```

`SecretStr` ensures `str(config.API_KEY)` returns `'**********'`; the real value is accessible only via `config.API_KEY.get_secret_value()`.

## Verification

**Commands:**
- `uv run python -c "from financial_ai.infrastructure.config import AppConfig; AppConfig()"` (with required vars in env) -- expected: exits 0
- `pytest tests/unit/test_config.py -v` -- expected: 3 tests pass
- `pytest tests/unit/test_import_boundaries.py -v` -- expected: all existing tests still pass
