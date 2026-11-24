"""E2E evaluation scenarios for the credit analysis pipeline (all mocked — no real Bedrock)."""
from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest

from financial_ai.domain.calculators.debt_ratio_calculator import EligibilitySignal
from financial_ai.domain.entities.credit_policy import CreditPolicy
from financial_ai.domain.services.decision_engine import DecisionEngine

SCENARIOS_DIR = Path(__file__).parent / "scenarios"


def _default_policy() -> CreditPolicy:
    return CreditPolicy(
        version="1.0",
        max_debt_ratio=Decimal("0.40"),
        review_debt_ratio_threshold=Decimal("0.30"),
    )


def _load(name: str) -> dict:
    return json.loads((SCENARIOS_DIR / name).read_text())


class TestDecisionEngineBoundaryScenarios:
    """S1–S5: boundary tests for DecisionEngine using real domain logic."""

    @pytest.mark.parametrize(
        "fixture,expected",
        [
            ("s1_eligible_low_ratio.json", "ELIGIBLE"),
            ("s2_eligible_boundary.json", "ELIGIBLE"),
        ],
    )
    def test_eligible_scenarios(self, fixture: str, expected: str) -> None:
        s = _load(fixture)
        policy = _default_policy()
        engine = DecisionEngine()
        decision = engine.evaluate(
            principal=Decimal(s["principal"]),
            monthly_rate=Decimal(s["monthly_rate"]),
            installment_count=s["installment_count"],
            monthly_income=Decimal(s["monthly_income"]),
            policy=policy,
        )
        assert decision.signal == EligibilitySignal(expected), (
            f"{fixture}: expected {expected}, got {decision.signal}"
        )

    @pytest.mark.parametrize(
        "fixture,expected",
        [
            ("s3_review_just_above_30.json", "REQUIRES_REVIEW"),
            ("s4_review_boundary_40.json", "REQUIRES_REVIEW"),
        ],
    )
    def test_requires_review_scenarios(self, fixture: str, expected: str) -> None:
        s = _load(fixture)
        policy = _default_policy()
        engine = DecisionEngine()
        decision = engine.evaluate(
            principal=Decimal(s["principal"]),
            monthly_rate=Decimal(s["monthly_rate"]),
            installment_count=s["installment_count"],
            monthly_income=Decimal(s["monthly_income"]),
            policy=policy,
        )
        assert decision.signal == EligibilitySignal(expected)

    def test_not_eligible_above_40(self) -> None:
        s = _load("s5_not_eligible_above_40.json")
        policy = _default_policy()
        engine = DecisionEngine()
        decision = engine.evaluate(
            principal=Decimal(s["principal"]),
            monthly_rate=Decimal(s["monthly_rate"]),
            installment_count=s["installment_count"],
            monthly_income=Decimal(s["monthly_income"]),
            policy=policy,
        )
        assert decision.signal == EligibilitySignal.NOT_ELIGIBLE

    def test_debt_ratio_exact_values(self) -> None:
        """Verify DecisionEngine computes ratios matching fixture expected_ratio."""
        for name in [
            "s1_eligible_low_ratio.json",
            "s2_eligible_boundary.json",
            "s3_review_just_above_30.json",
            "s4_review_boundary_40.json",
            "s5_not_eligible_above_40.json",
        ]:
            s = _load(name)
            policy = _default_policy()
            decision = DecisionEngine().evaluate(
                principal=Decimal(s["principal"]),
                monthly_rate=Decimal(s["monthly_rate"]),
                installment_count=s["installment_count"],
                monthly_income=Decimal(s["monthly_income"]),
                policy=policy,
            )
            assert str(decision.debt_ratio) == s["expected_ratio"], (
                f"{name}: expected ratio {s['expected_ratio']}, got {decision.debt_ratio}"
            )


class TestMessageHandlerFailureScenarios:
    """S6–S8: failure scenarios using mocked MessageHandler dependencies."""

    @pytest.mark.asyncio
    async def test_s6_no_active_policy_marks_failed(self) -> None:
        from unittest.mock import AsyncMock, MagicMock

        from financial_ai.domain.entities.analysis import AnalysisStatus
        from financial_ai.worker.message_handler import MessageHandler

        s = _load("s6_no_active_policy.json")
        analysis_id = s["analysis_id"]
        proposal_id = s["proposal_id"]

        analysis_repo = MagicMock()
        analysis_repo.claim_for_processing = AsyncMock(return_value=True)
        analysis_repo.update_status = AsyncMock()

        proposal_repo = MagicMock()
        proposal_repo.get_by_id = AsyncMock(return_value=MagicMock())

        # Simulate no active policy via patching SqlAlchemyCreditPolicyRepository
        from unittest.mock import patch

        mock_policy_repo = MagicMock()
        mock_policy_repo.get_active = AsyncMock(return_value=None)

        session_mock = AsyncMock()
        session_mock.__aenter__ = AsyncMock(return_value=session_mock)
        session_mock.__aexit__ = AsyncMock(return_value=False)
        session_mock.begin = MagicMock(return_value=session_mock)

        session_factory = MagicMock(return_value=session_mock)

        def agent_factory(policy):  # never called when policy is None
            return MagicMock()

        handler = MessageHandler(
            session_factory=session_factory,
            analysis_repo=analysis_repo,
            proposal_repo=proposal_repo,
            agent_factory=agent_factory,
        )

        message = {
            "Body": f'{{"analysisId": "{analysis_id}", "proposalId": "{proposal_id}"}}',
            "MessageId": "test-msg-s6",
        }

        with patch(
            "financial_ai.worker.message_handler.SqlAlchemyCreditPolicyRepository",
            return_value=mock_policy_repo,
        ):
            await handler.handle(message)

        # Must have called update_status with FAILED (not agent)
        analysis_repo.update_status.assert_awaited_once()
        call_args = analysis_repo.update_status.call_args
        assert call_args[0][2] == AnalysisStatus.FAILED

    @pytest.mark.asyncio
    async def test_s7_agent_raises_value_error_marks_failed(self) -> None:
        from unittest.mock import AsyncMock, MagicMock, patch

        from financial_ai.domain.entities.analysis import AnalysisStatus
        from financial_ai.domain.entities.credit_policy import CreditPolicy
        from financial_ai.worker.message_handler import MessageHandler

        s = _load("s7_invalid_llm_output.json")
        analysis_id = s["analysis_id"]
        proposal_id = s["proposal_id"]

        analysis_repo = MagicMock()
        analysis_repo.claim_for_processing = AsyncMock(return_value=True)
        analysis_repo.update_status = AsyncMock()

        proposal_repo = MagicMock()
        proposal_repo.get_by_id = AsyncMock(return_value=MagicMock())

        active_policy = CreditPolicy(
            version="1.0",
            max_debt_ratio=Decimal("0.40"),
            review_debt_ratio_threshold=Decimal("0.30"),
        )
        mock_policy_repo = MagicMock()
        mock_policy_repo.get_active = AsyncMock(return_value=active_policy)

        failing_agent = MagicMock()
        failing_agent.run = AsyncMock(side_effect=ValueError("Malformed LLM output"))

        session_mock = AsyncMock()
        session_mock.__aenter__ = AsyncMock(return_value=session_mock)
        session_mock.__aexit__ = AsyncMock(return_value=False)
        session_mock.begin = MagicMock(return_value=session_mock)
        session_factory = MagicMock(return_value=session_mock)

        handler = MessageHandler(
            session_factory=session_factory,
            analysis_repo=analysis_repo,
            proposal_repo=proposal_repo,
            agent_factory=lambda policy: failing_agent,
        )

        message = {
            "Body": f'{{"analysisId": "{analysis_id}", "proposalId": "{proposal_id}"}}',
            "MessageId": "test-msg-s7",
        }

        with patch(
            "financial_ai.worker.message_handler.SqlAlchemyCreditPolicyRepository",
            return_value=mock_policy_repo,
        ):
            await handler.handle(message)

        analysis_repo.update_status.assert_awaited_once()
        assert analysis_repo.update_status.call_args[0][2] == AnalysisStatus.FAILED

    @pytest.mark.asyncio
    async def test_s8_bedrock_timeout_marks_failed(self) -> None:
        from unittest.mock import AsyncMock, MagicMock, patch

        from financial_ai.domain.entities.analysis import AnalysisStatus
        from financial_ai.domain.entities.credit_policy import CreditPolicy
        from financial_ai.worker.message_handler import MessageHandler

        s = _load("s8_bedrock_timeout.json")
        analysis_id = s["analysis_id"]
        proposal_id = s["proposal_id"]

        analysis_repo = MagicMock()
        analysis_repo.claim_for_processing = AsyncMock(return_value=True)
        analysis_repo.update_status = AsyncMock()

        proposal_repo = MagicMock()
        proposal_repo.get_by_id = AsyncMock(return_value=MagicMock())

        active_policy = CreditPolicy(
            version="1.0",
            max_debt_ratio=Decimal("0.40"),
            review_debt_ratio_threshold=Decimal("0.30"),
        )
        mock_policy_repo = MagicMock()
        mock_policy_repo.get_active = AsyncMock(return_value=active_policy)

        timeout_agent = MagicMock()
        timeout_agent.run = AsyncMock(side_effect=TimeoutError("Bedrock timed out"))

        session_mock = AsyncMock()
        session_mock.__aenter__ = AsyncMock(return_value=session_mock)
        session_mock.__aexit__ = AsyncMock(return_value=False)
        session_mock.begin = MagicMock(return_value=session_mock)
        session_factory = MagicMock(return_value=session_mock)

        handler = MessageHandler(
            session_factory=session_factory,
            analysis_repo=analysis_repo,
            proposal_repo=proposal_repo,
            agent_factory=lambda policy: timeout_agent,
        )

        message = {
            "Body": f'{{"analysisId": "{analysis_id}", "proposalId": "{proposal_id}"}}',
            "MessageId": "test-msg-s8",
        }

        with patch(
            "financial_ai.worker.message_handler.SqlAlchemyCreditPolicyRepository",
            return_value=mock_policy_repo,
        ):
            await handler.handle(message)

        analysis_repo.update_status.assert_awaited_once()
        assert analysis_repo.update_status.call_args[0][2] == AnalysisStatus.FAILED
