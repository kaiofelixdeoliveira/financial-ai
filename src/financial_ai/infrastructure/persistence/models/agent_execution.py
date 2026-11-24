from datetime import datetime
from typing import Any, Optional
from uuid import UUID

from sqlalchemy import DateTime, Integer, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from financial_ai.infrastructure.models.base import Base


class AgentExecutionModel(Base):
    __tablename__ = "agent_execution"

    execution_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    analysis_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    model_version: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    prompt_version: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    input_tokens: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    tools_called_sequence: Mapped[Any] = mapped_column(JSONB, nullable=False)
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    policy_snapshot: Mapped[Any] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
