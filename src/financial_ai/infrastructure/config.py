from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class AppConfig(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    DATABASE_URL: SecretStr
    API_KEY: SecretStr
    SQS_QUEUE_URL: str

    AWS_DEFAULT_REGION: str = "us-east-1"
    LOG_LEVEL: str = "INFO"
    SERVICE_NAME: str = "financial-ai"
    OTEL_EXPORTER_OTLP_ENDPOINT: str | None = None
    BEDROCK_MODEL_ID: str = "anthropic.claude-3-5-sonnet-20241022-v2:0"
    # BEDROCK_REGION is intentionally independent from AWS_DEFAULT_REGION.
    # AWS_DEFAULT_REGION drives the SQS client; BEDROCK_REGION drives the Bedrock
    # client. Setting AWS_DEFAULT_REGION=eu-west-1 without also setting
    # BEDROCK_REGION will keep Bedrock on us-east-1 (the only region that hosts
    # all Claude model variants). Both must be set explicitly to change either.
    BEDROCK_REGION: str = "us-east-1"


@lru_cache(maxsize=1)
def get_config() -> AppConfig:
    """Return the singleton AppConfig instance, reading env vars only once."""
    return AppConfig()
