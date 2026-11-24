---
title: 'Story 3.5 — Bedrock Configuration & LangChain AWS Integration'
type: 'feature'
created: '2026-11-03'
status: 'done'
route: 'oneshot'
review_loop_iteration: 0
context: []
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** Stories 3.6 and 3.7 need a configured LangChain AWS LLM instance to build agent tool functions and the LangGraph StateGraph, but no Bedrock integration exists in the infrastructure layer yet.

**Approach:** Add two optional `AppConfig` fields (`BEDROCK_MODEL_ID`, `BEDROCK_REGION`) with sensible defaults, then create `infrastructure/bedrock.py` with a `create_bedrock_llm(config)` factory that returns a configured `ChatBedrockConverse` instance using the ECS task-role credential chain — no keys hardcoded or logged.

</frozen-after-approval>

## Implementation Notes

Created 2026-11-03.

- `AppConfig` in `config.py` extended with two optional fields: `BEDROCK_MODEL_ID` (default `anthropic.claude-3-5-sonnet-20241022-v2:0`) and `BEDROCK_REGION` (default `us-east-1`).
- `src/financial_ai/infrastructure/bedrock.py` created with `create_bedrock_llm(config) -> ChatBedrockConverse`; no credentials passed to constructor — uses boto3 default chain (ECS task role at runtime).
- `.env.example` updated with both new fields and commentary noting BEDROCK_REGION may differ from AWS_DEFAULT_REGION.
- 6 unit tests added, all patching `ChatBedrockConverse` at the import site in `bedrock.py` to avoid AWS calls.
- Credential assertion uses exhaustive set check: `set(kwargs) == {"model", "region_name"}`.
- 350/350 unit tests pass.

## Review Triage Log

| ID | Source | Claim | Verdict | Evidence | Route |
|----|--------|-------|---------|----------|-------|
| BH-1 | Blind Hunter | `import pytest` unused in test_bedrock.py | low | Confirmed: no fixtures, marks, or pytest.raises in file | patch — removed |
| BH-2 | Blind Hunter | `.env.example` not updated for new AppConfig fields | medium | Confirmed: Story 1.3 invariant requires all fields documented | patch — added both fields |
| BH-3 | Blind Hunter | BEDROCK_REGION and AWS_DEFAULT_REGION silently diverge | low | True but intentional: Bedrock region is often separate from the service's default region; independence is by design | defer |
| BH-4 | Blind Hunter | Credential assertion only checks 3 specific keys | low | Valid improvement; exhaustive set check catches future leaks | patch — changed to `set(kwargs) == {"model", "region_name"}` |
| BH-5 | Blind Hunter | No env-var override test for new fields | low | pydantic-settings env-var loading is framework-tested; pattern covered by existing test_config.py; beyond story scope | defer |
