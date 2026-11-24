"""Unit tests for QueryReviewsUseCase."""
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from financial_ai.application.query_proposal import ProposalNotFoundError
from financial_ai.application.query_reviews import QueryReviewsUseCase
from financial_ai.domain.entities.human_review import HumanReview, ReviewDecision, ReviewerRole
from financial_ai.domain.entities.proposal import CreditProposal
from decimal import Decimal


def _make_proposal(**kwargs) -> CreditProposal:
    defaults = dict(
        net_monthly_income=Decimal("5000.0000"),
        monthly_subsistence_expenses=Decimal("1000.0000"),
        current_monthly_debt_commitment=Decimal("500.0000"),
        requested_amount=Decimal("10000.0000"),
        monthly_interest_rate=Decimal("0.0150"),
        num_installments=12,
        employment_tenure_months=24,
    )
    defaults.update(kwargs)
    return CreditProposal(**defaults)


def _make_review(**kwargs) -> HumanReview:
    defaults = dict(
        proposal_id=uuid4(),
        analysis_id=uuid4(),
        reviewer_id="analyst-001",
        reviewer_role=ReviewerRole.ANALYST,
        decision=ReviewDecision.APPROVED,
        justification="Debt ratio within policy limits for this application.",
    )
    defaults.update(kwargs)
    return HumanReview(**defaults)


def _make_session_factory(session_mock: AsyncMock) -> MagicMock:
    factory = MagicMock()
    cm = MagicMock()
    cm.__aenter__ = AsyncMock(return_value=session_mock)
    cm.__aexit__ = AsyncMock(return_value=False)
    factory.return_value = cm
    return factory


async def test_execute_returns_empty_list_when_no_reviews():
    proposal = _make_proposal()
    proposal_repo = AsyncMock()
    proposal_repo.get_by_id.return_value = proposal
    review_repo = AsyncMock()
    review_repo.find_by_proposal_id.return_value = []
    session = AsyncMock()
    session_factory = _make_session_factory(session)

    use_case = QueryReviewsUseCase(proposal_repo, review_repo, session_factory)
    result = await use_case.execute(proposal.proposal_id)

    assert result == []
    review_repo.find_by_proposal_id.assert_awaited_once_with(session, proposal.proposal_id)


async def test_execute_returns_reviews_when_present():
    proposal = _make_proposal()
    review = _make_review(proposal_id=proposal.proposal_id)
    proposal_repo = AsyncMock()
    proposal_repo.get_by_id.return_value = proposal
    review_repo = AsyncMock()
    review_repo.find_by_proposal_id.return_value = [review]
    session = AsyncMock()
    session_factory = _make_session_factory(session)

    use_case = QueryReviewsUseCase(proposal_repo, review_repo, session_factory)
    result = await use_case.execute(proposal.proposal_id)

    assert len(result) == 1
    assert result[0] == review


async def test_execute_raises_not_found_when_proposal_missing():
    proposal_id = uuid4()
    proposal_repo = AsyncMock()
    proposal_repo.get_by_id.return_value = None
    review_repo = AsyncMock()
    session = AsyncMock()
    session_factory = _make_session_factory(session)

    use_case = QueryReviewsUseCase(proposal_repo, review_repo, session_factory)

    with pytest.raises(ProposalNotFoundError):
        await use_case.execute(proposal_id)

    review_repo.find_by_proposal_id.assert_not_awaited()


async def test_execute_returns_multiple_reviews_in_order():
    proposal = _make_proposal()
    review1 = _make_review(proposal_id=proposal.proposal_id, reviewer_id="analyst-001")
    review2 = _make_review(
        proposal_id=proposal.proposal_id,
        reviewer_id="manager-001",
        reviewer_role=ReviewerRole.MANAGER,
        decision=ReviewDecision.ESCALATED,
        justification="Escalated due to borderline debt ratio in this case.",
    )
    proposal_repo = AsyncMock()
    proposal_repo.get_by_id.return_value = proposal
    review_repo = AsyncMock()
    review_repo.find_by_proposal_id.return_value = [review1, review2]
    session = AsyncMock()
    session_factory = _make_session_factory(session)

    use_case = QueryReviewsUseCase(proposal_repo, review_repo, session_factory)
    result = await use_case.execute(proposal.proposal_id)

    assert len(result) == 2
    assert result[0].reviewer_id == "analyst-001"
    assert result[1].reviewer_id == "manager-001"


async def test_execute_passes_correct_proposal_id_to_repos():
    proposal_id = uuid4()
    proposal = _make_proposal(proposal_id=proposal_id)
    proposal_repo = AsyncMock()
    proposal_repo.get_by_id.return_value = proposal
    review_repo = AsyncMock()
    review_repo.find_by_proposal_id.return_value = []
    session = AsyncMock()
    session_factory = _make_session_factory(session)

    use_case = QueryReviewsUseCase(proposal_repo, review_repo, session_factory)
    await use_case.execute(proposal_id)

    proposal_repo.get_by_id.assert_awaited_once_with(session, proposal_id)
    review_repo.find_by_proposal_id.assert_awaited_once_with(session, proposal_id)
