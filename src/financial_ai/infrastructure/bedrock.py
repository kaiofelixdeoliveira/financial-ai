from langchain_aws import ChatBedrockConverse

from financial_ai.infrastructure.config import AppConfig


def create_bedrock_llm(config: AppConfig) -> ChatBedrockConverse:
    return ChatBedrockConverse(
        model=config.BEDROCK_MODEL_ID,
        region_name=config.BEDROCK_REGION,
    )
