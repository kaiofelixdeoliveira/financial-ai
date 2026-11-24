"""Unit tests for audit record immutability safeguards (Story 4.3)."""
from __future__ import annotations

import pytest

from financial_ai.domain.exceptions import ImmutabilityViolationError
from financial_ai.infrastructure.persistence.models.audit_event import AuditEventModel
from financial_ai.infrastructure.persistence.repositories.analysis_result_repository import (
    AnalysisResultRepository,
)


class TestAuditEventModelHasNoMutationMethods:
    """DB-level protection is the primary safeguard; this verifies the ORM model
    exposes no update/delete methods that could inadvertently bypass the trigger."""

    def test_audit_event_model_has_no_update_method(self):
        assert not hasattr(AuditEventModel, "update")

    def test_audit_event_model_has_no_delete_method(self):
        assert not hasattr(AuditEventModel, "delete")

    def test_audit_event_model_has_no_save_all_method(self):
        """No bulk-save helpers that could bypass per-row immutability."""
        assert not hasattr(AuditEventModel, "save_all")

    def test_audit_event_model_has_no_bulk_update(self):
        assert not hasattr(AuditEventModel, "bulk_update")


class TestImmutabilityViolationError:
    def test_is_exception_subclass(self):
        assert issubclass(ImmutabilityViolationError, Exception)

    def test_can_be_raised_and_caught(self):
        with pytest.raises(ImmutabilityViolationError, match="immutable"):
            raise ImmutabilityViolationError("record is immutable")

    def test_error_message_preserved(self):
        err = ImmutabilityViolationError("Cannot modify audit record")
        assert "Cannot modify audit record" in str(err)


class TestAnalysisResultRepositoryWriteOnceGuard:
    """Verify AnalysisResultRepository.persist_result raises ImmutabilityViolationError
    when the write-once guard rejects the update (analysis not in PROCESSING state)."""

    @pytest.mark.asyncio
    async def test_persist_result_raises_on_non_processing_status(self):
        """When UPDATE WHERE status='PROCESSING' returns 0 rows, ImmutabilityViolationError is raised."""
        from unittest.mock import AsyncMock, MagicMock
        from uuid import uuid4
        from decimal import Decimal

        from financial_ai.application.credit_analysis_agent import AnalysisRecommendation
        from financial_ai.domain.entities.credit_policy import CreditPolicy

        session = MagicMock()
        execute_result = MagicMock()
        execute_result.scalar_one_or_none.return_value = None  # 0 rows updated
        session.execute = AsyncMock(return_value=execute_result)
        session.add = MagicMock()

        repo = AnalysisResultRepository()
        policy = CreditPolicy(
            version="v1",
            max_debt_ratio=Decimal("0.40"),
            review_debt_ratio_threshold=Decimal("0.30"),
        )
        recommendation = AnalysisRecommendation(
            recommendation_text="advisory", tool_calls_count=1
        )

        with pytest.raises(ImmutabilityViolationError):
            await repo.persist_result(
                session,
                analysis_id=uuid4(),
                proposal_id=uuid4(),
                recommendation=recommendation,
                policy=policy,
                duration_ms=100,
            )
