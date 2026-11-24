import pytest
from pydantic import SecretStr, ValidationError
from pydantic.fields import FieldInfo
from pydantic_core import PydanticUndefined

from financial_ai.infrastructure.config import AppConfig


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
