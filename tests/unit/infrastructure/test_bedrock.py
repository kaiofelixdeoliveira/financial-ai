from unittest.mock import MagicMock, patch

from financial_ai.infrastructure.bedrock import create_bedrock_llm
from financial_ai.infrastructure.config import AppConfig


def make_config(**kwargs) -> AppConfig:
    defaults = {
        "DATABASE_URL": "postgresql://user:pass@localhost/db",
        "API_KEY": "test-api-key",
        "SQS_QUEUE_URL": "https://sqs.us-east-1.amazonaws.com/123456789/queue",
        "_env_file": None,
    }
    defaults.update(kwargs)
    return AppConfig(**defaults)


def test_create_bedrock_llm_returns_chat_bedrock_converse_instance():
    config = make_config()
    with patch("financial_ai.infrastructure.bedrock.ChatBedrockConverse") as mock_cls:
        mock_cls.return_value = MagicMock()
        llm = create_bedrock_llm(config)
        assert llm is mock_cls.return_value


def test_create_bedrock_llm_passes_model_id_from_config():
    config = make_config(BEDROCK_MODEL_ID="anthropic.claude-3-haiku-20240307-v1:0")
    with patch("financial_ai.infrastructure.bedrock.ChatBedrockConverse") as mock_cls:
        mock_cls.return_value = MagicMock()
        create_bedrock_llm(config)
        assert mock_cls.call_args.kwargs["model"] == "anthropic.claude-3-haiku-20240307-v1:0"


def test_create_bedrock_llm_passes_region_from_config():
    config = make_config(BEDROCK_REGION="us-west-2")
    with patch("financial_ai.infrastructure.bedrock.ChatBedrockConverse") as mock_cls:
        mock_cls.return_value = MagicMock()
        create_bedrock_llm(config)
        assert mock_cls.call_args.kwargs["region_name"] == "us-west-2"


def test_appconfig_bedrock_model_id_default():
    config = make_config()
    assert config.BEDROCK_MODEL_ID == "anthropic.claude-3-5-sonnet-20241022-v2:0"


def test_appconfig_bedrock_region_default():
    config = make_config()
    assert config.BEDROCK_REGION == "us-east-1"


def test_create_bedrock_llm_passes_no_credentials_to_constructor():
    config = make_config()
    with patch("financial_ai.infrastructure.bedrock.ChatBedrockConverse") as mock_cls:
        mock_cls.return_value = MagicMock()
        create_bedrock_llm(config)
        assert set(mock_cls.call_args.kwargs) == {"model", "region_name"}
