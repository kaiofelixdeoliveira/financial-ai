"""Unit tests for SubmitHumanReviewUseCase."""
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4


import pytest

from financial_ai.application.submit_human_review import (
    AnalysisNotCompletedError,
    AnalysisNotFoundError,
    AnalysisProposalMismatchError,
    ProposalNotFoundError,
    SubmitHumanReviewUseCase,
)
from financial_ai.domain.entities.analysis import AnalysisStatus, CreditAnalysis
from financial_ai.domain.entities.human_review import HumanReview, ReviewDecision, ReviewerRole
from financial_ai.domain.entities.proposal import CreditProposal


def _make_proposal(proposal_id=None) -> CreditProposal:
    from decimal import Decimal
    return CreditProposal(
        proposal_id=proposal_id or uuid4(),
        net_monthly_income=Decimal("5000"),
        monthly_subsistence_expenses=Decimal("1000"),
        current_monthly_debt_commitment=Decimal("500"),
        requested_amount=Decimal("10000"),
        monthly_interest_rate=Decimal("0.02"),
        num_installments=12,
        employment_tenure_months=24,
    )


def _make_analysis(proposal_id, analysis_id=None, status=AnalysisStatus.COMPLETED) -> CreditAnalysis:
    return CreditAnalysis(
        analysis_id=analysis_id or uuid4(),
        proposal_id=proposal_id,
        status=status,
    )


def _make_session_factory(session_mock):
    @asynccontextmanager
    async def factory():
        yield session_mock
    return factory


def _make_use_case(proposal=None, analysis=None, saved_review=None):
    proposal_repo = AsyncMock()
    analysis_repo = AsyncMock()
    review_repo = AsyncMock()

    proposal_repo.get_by_id.return_value = proposal
    analysis_repo.get_by_id.return_value = analysis

    # session.begin() must return an async context manager — AsyncMock supports __aenter__/__aexit__
    session_mock = MagicMock()
    session_mock.begin = MagicMock(return_value=AsyncMock())

    @asynccontextmanager
    async def session_factory():
        yield session_mock

    if saved_review is not None:
        review_repo.save.return_value = saved_review

    return SubmitHumanReviewUseCase(
        session_factory, proposal_repo, analysis_repo, review_repo
    ), proposal_repo, analysis_repo, review_repo


def _review_kwargs(proposal_id, analysis_id):
    return dict(
        proposal_id=proposal_id,
        analysis_id=analysis_id,
        reviewer_id="analyst-001",
        reviewer_role=ReviewerRole.ANALYST,
        decision=ReviewDecision.APPROVED,
        justification="Debt ratio is within acceptable policy limits for this applicant.",
    )


async def test_execute_returns_saved_review_on_success():
    proposal_id = uuid4()
    analysis_id = uuid4()
    proposal = _make_proposal(proposal_id)
    analysis = _make_analysis(proposal_id, analysis_id)

    use_case, _, _, review_repo = _make_use_case(proposal=proposal, analysis=analysis)
    saved = HumanReview(
        proposal_id=proposal_id,
        analysis_id=analysis_id,
        reviewer_id="analyst-001",
        reviewer_role=ReviewerRole.ANALYST,
        decision=ReviewDecision.APPROVED,
        justification="Debt ratio is within acceptable policy limits for this applicant.",
    )
    review_repo.save.return_value = saved

    result = await use_case.execute(**_review_kwargs(proposal_id, analysis_id))

    assert result.proposal_id == proposal_id
    assert result.analysis_id == analysis_id
    assert result.decision == ReviewDecision.APPROVED
    review_repo.save.assert_called_once()


async def test_execute_raises_proposal_not_found_when_proposal_missing():
    proposal_id = uuid4()
    analysis_id = uuid4()
    use_case, *_ = _make_use_case(proposal=None, analysis=None)

    with pytest.raises(ProposalNotFoundError):
        await use_case.execute(**_review_kwargs(proposal_id, analysis_id))


async def test_execute_raises_analysis_not_found_when_analysis_missing():
    proposal_id = uuid4()
    analysis_id = uuid4()
    proposal = _make_proposal(proposal_id)
    use_case, *_ = _make_use_case(proposal=proposal, analysis=None)

    with pytest.raises(AnalysisNotFoundError):
        await use_case.execute(**_review_kwargs(proposal_id, analysis_id))


async def test_execute_raises_mismatch_when_analysis_belongs_to_different_proposal():
    proposal_id = uuid4()
    analysis_id = uuid4()
    other_proposal_id = uuid4()
    proposal = _make_proposal(proposal_id)
    analysis = _make_analysis(other_proposal_id, analysis_id)  # different proposal
    use_case, *_ = _make_use_case(proposal=proposal, analysis=analysis)

    with pytest.raises(AnalysisProposalMismatchError):
        await use_case.execute(**_review_kwargs(proposal_id, analysis_id))


async def test_execute_raises_not_completed_when_analysis_pending():
    proposal_id = uuid4()
    analysis_id = uuid4()
    proposal = _make_proposal(proposal_id)
    analysis = _make_analysis(proposal_id, analysis_id, status=AnalysisStatus.PENDING)
    use_case, *_ = _make_use_case(proposal=proposal, analysis=analysis)

    with pytest.raises(AnalysisNotCompletedError):
        await use_case.execute(**_review_kwargs(proposal_id, analysis_id))


async def test_execute_raises_not_completed_when_analysis_processing():
    proposal_id = uuid4()
    analysis_id = uuid4()
    proposal = _make_proposal(proposal_id)
    analysis = _make_analysis(proposal_id, analysis_id, status=AnalysisStatus.PROCESSING)
    use_case, *_ = _make_use_case(proposal=proposal, analysis=analysis)

    with pytest.raises(AnalysisNotCompletedError):
        await use_case.execute(**_review_kwargs(proposal_id, analysis_id))


async def test_execute_raises_not_completed_when_analysis_failed():
    proposal_id = uuid4()
    analysis_id = uuid4()
    proposal = _make_proposal(proposal_id)
    analysis = _make_analysis(proposal_id, analysis_id, status=AnalysisStatus.FAILED)
    use_case, *_ = _make_use_case(proposal=proposal, analysis=analysis)

    with pytest.raises(AnalysisNotCompletedError):
        await use_case.execute(**_review_kwargs(proposal_id, analysis_id))


async def test_execute_passes_all_fields_to_repository():
    proposal_id = uuid4()
    analysis_id = uuid4()
    proposal = _make_proposal(proposal_id)
    analysis = _make_analysis(proposal_id, analysis_id)
    use_case, _, _, review_repo = _make_use_case(proposal=proposal, analysis=analysis)

    saved = HumanReview(
        proposal_id=proposal_id,
        analysis_id=analysis_id,
        reviewer_id="manager-007",
        reviewer_role=ReviewerRole.MANAGER,
        decision=ReviewDecision.REJECTED,
        justification="Debt ratio exceeds the maximum allowed threshold for this product.",
    )
    review_repo.save.return_value = saved

    result = await use_case.execute(
        proposal_id=proposal_id,
        analysis_id=analysis_id,
        reviewer_id="manager-007",
        reviewer_role=ReviewerRole.MANAGER,
        decision=ReviewDecision.REJECTED,
        justification="Debt ratio exceeds the maximum allowed threshold for this product.",
    )

    assert result.reviewer_role == ReviewerRole.MANAGER
    assert result.decision == ReviewDecision.REJECTED
    _, call_kwargs = review_repo.save.call_args
    submitted = call_kwargs.get("review") if "review" in call_kwargs else review_repo.save.call_args[0][1]
    assert submitted.reviewer_id == "manager-007"
