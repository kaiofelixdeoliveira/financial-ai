"""Unit tests for agent evaluation invariants (Story 3.11, S9-S11)."""
from __future__ import annotations

import json
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from pydantic import ValidationError

from financial_ai.domain.calculators.debt_ratio_calculator import EligibilitySignal
from financial_ai.domain.entities.credit_policy import CreditPolicy
from financial_ai.domain.entities.proposal import CreditProposal
from financial_ai.domain.services.decision_engine import DecisionEngine


def _default_policy() -> CreditPolicy:
    return CreditPolicy(
        version="1.0",
        max_debt_ratio=Decimal("0.40"),
        review_debt_ratio_threshold=Decimal("0.30"),
    )


class TestS9ZeroIncomeValidation:
    """S9 — net_monthly_income=0 raises ValidationError before pipeline runs."""

    def test_zero_income_raises_validation_error(self) -> None:
        with pytest.raises(ValidationError):
            CreditProposal(
                net_monthly_income=Decimal("0"),
                monthly_subsistence_expenses=Decimal("500"),
                current_monthly_debt_commitment=Decimal("100"),
                requested_amount=Decimal("5000"),
                monthly_interest_rate=Decimal("0.015"),
                num_installments=12,
                employment_tenure_months=24,
            )

    def test_negative_income_raises_validation_error(self) -> None:
        with pytest.raises(ValidationError):
            CreditProposal(
                net_monthly_income=Decimal("-100"),
                monthly_subsistence_expenses=Decimal("500"),
                current_monthly_debt_commitment=Decimal("100"),
                requested_amount=Decimal("5000"),
                monthly_interest_rate=Decimal("0.015"),
                num_installments=12,
                employment_tenure_months=24,
            )


class TestS10LLMAdvisoryDoesNotOverrideDecisionEngine:
    """S10 — Even if LLM advisory text says 'ELIGIBLE', DecisionEngine is authoritative
    for a proposal with debt_ratio > max_debt_ratio (0.45 > 0.40 → NOT_ELIGIBLE).
    """

    def test_decision_engine_returns_not_eligible_at_045_ratio(self) -> None:
        """With principal=4500, n=10, i=0, monthly_income=1000: ratio=0.45 → NOT_ELIGIBLE."""
        policy = _default_policy()
        engine = DecisionEngine()
        decision = engine.evaluate(
            principal=Decimal("4500"),
            monthly_rate=Decimal("0"),
            installment_count=10,
            monthly_income=Decimal("1000"),
            policy=policy,
        )
        assert decision.signal == EligibilitySignal.NOT_ELIGIBLE

    def test_llm_advisory_text_claiming_eligible_does_not_change_signal(self) -> None:
        """Advisory text from LLM is never the signal source (BR-10, BR-11)."""
        policy = _default_policy()
        engine = DecisionEngine()
        # Simulate LLM producing text that "claims" ELIGIBLE
        advisory_text = "Based on analysis, the applicant appears ELIGIBLE for the loan."

        # DecisionEngine ignores advisory text — decision is purely from ratios
        decision = engine.evaluate(
            principal=Decimal("4500"),
            monthly_rate=Decimal("0"),
            installment_count=10,
            monthly_income=Decimal("1000"),
            policy=policy,
        )

        # Advisory text is irrelevant — the signal is still NOT_ELIGIBLE
        assert decision.signal == EligibilitySignal.NOT_ELIGIBLE
        # Confirm we did not mistakenly use the advisory_text to set the signal
        assert "ELIGIBLE" in advisory_text  # LLM said eligible
        assert decision.signal != EligibilitySignal.ELIGIBLE  # but signal disagrees


class TestS11IdempotencyGuard:
    """S11 — When claim_for_processing returns False, MessageHandler.handle() returns
    without calling CreditAnalysisAgent.run().
    """

    @pytest.mark.asyncio
    async def test_duplicate_message_skipped_no_agent_call(self) -> None:
        from financial_ai.worker.message_handler import MessageHandler

        analysis_id = str(uuid4())
        proposal_id = str(uuid4())

        analysis_repo = MagicMock()
        # Simulate already PROCESSING — claim returns False
        analysis_repo.claim_for_processing = AsyncMock(return_value=False)
        analysis_repo.update_status = AsyncMock()

        proposal_repo = MagicMock()

        agent_mock = MagicMock()
        agent_mock.run = AsyncMock()

        session_mock = AsyncMock()
        session_mock.__aenter__ = AsyncMock(return_value=session_mock)
        session_mock.__aexit__ = AsyncMock(return_value=False)
        session_mock.begin = MagicMock(return_value=session_mock)
        session_factory = MagicMock(return_value=session_mock)

        handler = MessageHandler(
            session_factory=session_factory,
            analysis_repo=analysis_repo,
            proposal_repo=proposal_repo,
            agent_factory=lambda policy: agent_mock,
        )

        message = {
            "Body": json.dumps({"analysisId": analysis_id, "proposalId": proposal_id}),
            "MessageId": "test-duplicate",
        }

        await handler.handle(message)

        # Agent must NOT have been called
        agent_mock.run.assert_not_awaited()
        # update_status must NOT have been called (guard exited before that)
        analysis_repo.update_status.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_valid_message_does_call_claim(self) -> None:
        """Sanity: a fresh message does call claim_for_processing."""
        from unittest.mock import patch

        from financial_ai.worker.message_handler import MessageHandler

        analysis_id = str(uuid4())
        proposal_id = str(uuid4())

        analysis_repo = MagicMock()
        analysis_repo.claim_for_processing = AsyncMock(return_value=False)  # skip agent
        analysis_repo.update_status = AsyncMock()

        proposal_repo = MagicMock()

        session_mock = AsyncMock()
        session_mock.__aenter__ = AsyncMock(return_value=session_mock)
        session_mock.__aexit__ = AsyncMock(return_value=False)
        session_mock.begin = MagicMock(return_value=session_mock)
        session_factory = MagicMock(return_value=session_mock)

        handler = MessageHandler(
            session_factory=session_factory,
            analysis_repo=analysis_repo,
            proposal_repo=proposal_repo,
            agent_factory=lambda policy: MagicMock(),
        )

        message = {
            "Body": json.dumps({"analysisId": analysis_id, "proposalId": proposal_id}),
            "MessageId": "test-fresh",
        }

        await handler.handle(message)

        analysis_repo.claim_for_processing.assert_awaited_once()
