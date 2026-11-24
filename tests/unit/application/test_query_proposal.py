"""Unit tests for QueryProposalUseCase."""
from decimal import Decimal
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from financial_ai.application.query_proposal import ProposalNotFoundError, QueryProposalUseCase
from financial_ai.domain.entities.proposal import CreditProposal, ProposalStatus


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


@pytest.mark.asyncio
async def test_execute_returns_proposal_when_found():
    proposal = _make_proposal()
    repo = AsyncMock()
    repo.get_by_id.return_value = proposal

    use_case = QueryProposalUseCase(repo)
    result = await use_case.execute(proposal.proposal_id)

    assert result == proposal
    repo.get_by_id.assert_awaited_once_with(proposal.proposal_id)


@pytest.mark.asyncio
async def test_execute_raises_not_found_when_missing():
    repo = AsyncMock()
    repo.get_by_id.return_value = None

    use_case = QueryProposalUseCase(repo)
    proposal_id = uuid4()

    with pytest.raises(ProposalNotFoundError):
        await use_case.execute(proposal_id)

    repo.get_by_id.assert_awaited_once_with(proposal_id)


@pytest.mark.asyncio
async def test_execute_preserves_all_fields():
    proposal = _make_proposal(
        status=ProposalStatus.ANALYSIS_REQUESTED,
        num_installments=24,
        employment_tenure_months=36,
    )
    repo = AsyncMock()
    repo.get_by_id.return_value = proposal

    use_case = QueryProposalUseCase(repo)
    result = await use_case.execute(proposal.proposal_id)

    assert result.status == ProposalStatus.ANALYSIS_REQUESTED
    assert result.num_installments == 24
    assert result.employment_tenure_months == 36
