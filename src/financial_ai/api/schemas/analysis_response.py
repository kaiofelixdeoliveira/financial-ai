from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class AgentFindingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    finding_type: str
    severity: str
    description: str
    source_tool: str


class AnalysisResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    analysis_id: UUID
    status: str
    recommendation_text: Optional[str]
    completed_at: Optional[datetime]
    created_at: datetime
    agent_findings: list[AgentFindingResponse]
