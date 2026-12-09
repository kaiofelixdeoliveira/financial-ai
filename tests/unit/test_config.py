import pytest
from pydantic import SecretStr, ValidationError
from pydantic.fields import FieldInfo
from pydantic_core import PydanticUndefined

from financial_ai.infrastructure.config import AppConfig, get_config


REQUIRED_ENV = {
    "DATABASE_URL": "postgresql+asyncpg://user:pass@localhost/db",
    "API_KEY": "test-key-abc123",
    "SQS_QUEUE_URL": "https://sqs.us-east-1.amazonaws.com/000000000000/test-queue",
}


def test_appconfig_loads_with_valid_env(monkeypatch):
    for key, value in REQUIRED_ENV.items():
        monkeypatch.setenv(key, value)

    config = AppConfig(_env_file=None)

    assert config.DATABASE_URL.get_secret_value() == REQUIRED_ENV["DATABASE_URL"]
    assert config.SQS_QUEUE_URL == REQUIRED_ENV["SQS_QUEUE_URL"]
    assert isinstance(config.API_KEY, SecretStr)
    assert config.AWS_DEFAULT_REGION == "us-east-1"
    assert config.LOG_LEVEL == "INFO"
    assert config.SERVICE_NAME == "financial-ai"
    assert config.OTEL_EXPORTER_OTLP_ENDPOINT is None


@pytest.mark.parametrize("missing_var", ["DATABASE_URL", "API_KEY", "SQS_QUEUE_URL"])
def test_appconfig_raises_on_missing_required_var(monkeypatch, missing_var):
    for key, value in REQUIRED_ENV.items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv(missing_var)

    with pytest.raises(ValidationError):
        AppConfig(_env_file=None)


def test_secret_fields_have_no_hardcoded_non_none_default(monkeypatch):
    fields = AppConfig.model_fields

    for field_name in ("API_KEY", "DATABASE_URL", "SQS_QUEUE_URL"):
        field_info: FieldInfo = fields[field_name]
        default = field_info.default
        assert default is PydanticUndefined, (
            f"{field_name} must have no hardcoded default; got {default!r}"
        )

    for key, value in REQUIRED_ENV.items():
        monkeypatch.setenv(key, value)

    config = AppConfig(_env_file=None)

    for field_name, env_key in (("API_KEY", "API_KEY"), ("DATABASE_URL", "DATABASE_URL")):
        secret_value = REQUIRED_ENV[env_key]
        assert secret_value not in str(getattr(config, field_name))
        assert secret_value not in repr(getattr(config, field_name))
        assert getattr(config, field_name).get_secret_value() == secret_value


def test_bedrock_region_env_var_override(monkeypatch):
    for key, value in REQUIRED_ENV.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setenv("BEDROCK_REGION", "eu-west-1")

    config = AppConfig(_env_file=None)

    assert config.BEDROCK_REGION == "eu-west-1"


def test_bedrock_model_id_env_var_override(monkeypatch):
    for key, value in REQUIRED_ENV.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setenv("BEDROCK_MODEL_ID", "anthropic.claude-3-haiku-20240307-v1:0")

    config = AppConfig(_env_file=None)

    assert config.BEDROCK_MODEL_ID == "anthropic.claude-3-haiku-20240307-v1:0"


def test_bedrock_region_independent_from_aws_default_region(monkeypatch):
    """BEDROCK_REGION and AWS_DEFAULT_REGION are independent; changing one must not affect the other."""
    for key, value in REQUIRED_ENV.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setenv("AWS_DEFAULT_REGION", "eu-west-1")
    # BEDROCK_REGION deliberately not set — must stay at its own default

    config = AppConfig(_env_file=None)

    assert config.AWS_DEFAULT_REGION == "eu-west-1"
    assert config.BEDROCK_REGION == "us-east-1"  # unaffected by AWS_DEFAULT_REGION


def test_get_config_returns_singleton(monkeypatch):
    for key, value in REQUIRED_ENV.items():
        monkeypatch.setenv(key, value)

    get_config.cache_clear()
    try:
        c1 = get_config()
        c2 = get_config()
        assert c1 is c2
    finally:
        get_config.cache_clear()
