from datetime import datetime
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class AgentFindingAudit(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    finding_type: str
    severity: str
    description: str
    source_tool: str


class AuditEventEntry(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    event_id: UUID
    event_type: str
    created_at: datetime


class AuditResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    proposal_id: UUID
    analysis_id: UUID
    status: str
    model_version: Optional[str]
    prompt_version: Optional[str]
    policy_snapshot: Optional[Any]
    tools_called_sequence: Optional[Any]
    input_tokens: Optional[int]
    output_tokens: Optional[int]
    duration_ms: Optional[int]
    agent_findings: list[AgentFindingAudit]
    recommendation_text: Optional[str]
    created_at: datetime
    completed_at: Optional[datetime]
    audit_events: list[AuditEventEntry]
    next_cursor: Optional[str]
