"""Infrastructure implementation: full audit trail query with cursor-based pagination."""
from __future__ import annotations

import base64
from datetime import datetime
from typing import Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from financial_ai.application.ports.audit_query_repository import (
    AbstractAuditQueryRepository,
)
from financial_ai.infrastructure.models.credit_analysis_model import CreditAnalysisModel
from financial_ai.infrastructure.persistence.models.agent_execution import (
    AgentExecutionModel,
)
from financial_ai.infrastructure.persistence.models.agent_finding import (
    AgentFindingModel,
)
from financial_ai.infrastructure.persistence.models.audit_event import AuditEventModel

_MAX_LIMIT = 200


def _encode_cursor(created_at: datetime, event_id: UUID) -> str:
    raw = f"{created_at.isoformat()}_{event_id}"
    return base64.urlsafe_b64encode(raw.encode()).decode()


def _decode_cursor(cursor: str) -> tuple[datetime, UUID]:
    raw = base64.urlsafe_b64decode(cursor.encode()).decode()
    ts_str, id_str = raw.rsplit("_", 1)
    return datetime.fromisoformat(ts_str), UUID(id_str)


class SqlAlchemyAuditQueryRepository(AbstractAuditQueryRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_audit(
        self,
        proposal_id: UUID,
        analysis_id: UUID,
        limit: int = 50,
        cursor: Optional[str] = None,
        event_type: Optional[str] = None,
    ) -> Optional[dict]:
        limit = min(limit, _MAX_LIMIT)

        # 1. Fetch credit_analysis — proposal_id + analysis_id must both match
        result = await self._session.execute(
            select(CreditAnalysisModel).where(
                CreditAnalysisModel.analysis_id == analysis_id,
                CreditAnalysisModel.proposal_id == proposal_id,
            )
        )
        analysis = result.scalar_one_or_none()
        if analysis is None:
            return None

        # 2. Fetch agent_execution (nullable — may not exist yet for PENDING)
        exec_result = await self._session.execute(
            select(AgentExecutionModel).where(AgentExecutionModel.analysis_id == analysis_id)
        )
        execution = exec_result.scalar_one_or_none()

        # 3. Fetch agent_findings
        findings_result = await self._session.execute(
            select(AgentFindingModel).where(AgentFindingModel.analysis_id == analysis_id)
        )
        findings = findings_result.scalars().all()

        # 4. Fetch audit_events with cursor-based pagination
        # policy_snapshot and tools_called_sequence never contain raw API keys or AWS credentials
        # (they store CreditPolicy thresholds and tool function names respectively — NFR-07)
        audit_query = select(AuditEventModel).where(AuditEventModel.analysis_id == analysis_id)
        if event_type is not None:
            audit_query = audit_query.where(AuditEventModel.event_type == event_type)
        if cursor is not None:
            try:
                after_ts, after_id = _decode_cursor(cursor)
                audit_query = audit_query.where(
                    (AuditEventModel.created_at > after_ts)
                    | (
                        (AuditEventModel.created_at == after_ts)
                        & (AuditEventModel.event_id > after_id)
                    )
                )
            except (ValueError, KeyError):
                pass  # Invalid cursor: ignore and return from beginning
        audit_query = audit_query.order_by(
            AuditEventModel.created_at.asc(), AuditEventModel.event_id.asc()
        ).limit(limit + 1)

        audit_result = await self._session.execute(audit_query)
        audit_events = audit_result.scalars().all()

        has_more = len(audit_events) > limit
        page = audit_events[:limit]
        next_cursor = None
        if has_more and page:
            last = page[-1]
            next_cursor = _encode_cursor(last.created_at, last.event_id)

        return {
            "proposal_id": analysis.proposal_id,
            "analysis_id": analysis.analysis_id,
            "status": analysis.status,
            "model_version": execution.model_version if execution else None,
            "prompt_version": execution.prompt_version if execution else None,
            "policy_snapshot": execution.policy_snapshot if execution else None,
            "tools_called_sequence": execution.tools_called_sequence if execution else None,
            "input_tokens": execution.input_tokens if execution else None,
            "output_tokens": execution.output_tokens if execution else None,
            "duration_ms": execution.duration_ms if execution else None,
            "agent_findings": [
                {
                    "finding_type": f.finding_type,
                    "severity": f.severity,
                    "description": f.description,
                    "source_tool": f.source_tool,
                }
                for f in findings
            ],
            "recommendation_text": analysis.recommendation_text,
            "created_at": analysis.created_at,
            "completed_at": analysis.completed_at,
            "audit_events": [
                {
                    "event_id": e.event_id,
                    "event_type": e.event_type,
                    "created_at": e.created_at,
                }
                for e in page
            ],
            "next_cursor": next_cursor,
        }
