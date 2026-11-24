from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock
from uuid import UUID, uuid4

import pytest

from financial_ai.application.register_proposal import RegisterProposalUseCase
from financial_ai.domain.entities.proposal import CreditProposal, ProposalStatus


_VALID_DATA = {
    "net_monthly_income": Decimal("5000.00"),
    "monthly_subsistence_expenses": Decimal("1000.00"),
    "current_monthly_debt_commitment": Decimal("500.00"),
    "requested_amount": Decimal("10000.00"),
    "monthly_interest_rate": Decimal("0.05"),
    "num_installments": 12,
    "employment_tenure_months": 24,
}


def _mock_session_factory(saved_proposal: CreditProposal):
    mock_session = AsyncMock()

    # begin() must return an async context manager directly (not a coroutine),
    # so use a plain MagicMock as the callable.
    begin_cm = MagicMock()
    begin_cm.__aenter__ = AsyncMock(return_value=None)
    begin_cm.__aexit__ = AsyncMock(return_value=False)
    mock_session.begin = MagicMock(return_value=begin_cm)

    session_cm = MagicMock()
    session_cm.__aenter__ = AsyncMock(return_value=mock_session)
    session_cm.__aexit__ = AsyncMock(return_value=False)

    session_factory = MagicMock(return_value=session_cm)
    return session_factory, mock_session


class TestRegisterProposalUseCaseExecute:
    async def test_returns_proposal_id_uuid(self):
        proposal = CreditProposal(**_VALID_DATA)
        session_factory, mock_session = _mock_session_factory(proposal)

        mock_repo = AsyncMock()
        mock_repo.save = AsyncMock(return_value=proposal)

        use_case = RegisterProposalUseCase(mock_repo, session_factory)
        proposal_id, correlation_id = await use_case.execute(_VALID_DATA)

        assert isinstance(proposal_id, UUID)
        assert isinstance(correlation_id, UUID)

    async def test_proposal_id_matches_created_proposal(self):
        proposal = CreditProposal(**_VALID_DATA)
        session_factory, mock_session = _mock_session_factory(proposal)

        mock_repo = AsyncMock()
        mock_repo.save = AsyncMock(return_value=proposal)

        use_case = RegisterProposalUseCase(mock_repo, session_factory)
        proposal_id, _correlation_id = await use_case.execute(_VALID_DATA)

        assert proposal_id == proposal.proposal_id

    async def test_calls_repo_save_with_correlation_id(self):
        proposal = CreditProposal(**_VALID_DATA)
        session_factory, mock_session = _mock_session_factory(proposal)

        mock_repo = AsyncMock()
        mock_repo.save = AsyncMock(return_value=proposal)

        use_case = RegisterProposalUseCase(mock_repo, session_factory)
        _proposal_id, correlation_id = await use_case.execute(_VALID_DATA)

        mock_repo.save.assert_awaited_once()
        call_kwargs = mock_repo.save.call_args.kwargs
        assert call_kwargs["correlation_id"] == correlation_id

    async def test_correlation_id_is_uuid(self):
        proposal = CreditProposal(**_VALID_DATA)
        session_factory, _ = _mock_session_factory(proposal)

        mock_repo = AsyncMock()
        mock_repo.save = AsyncMock(return_value=proposal)

        use_case = RegisterProposalUseCase(mock_repo, session_factory)
        _proposal_id, correlation_id = await use_case.execute(_VALID_DATA)

        assert isinstance(correlation_id, UUID)

    async def test_each_call_generates_unique_correlation_id(self):
        proposal = CreditProposal(**_VALID_DATA)
        session_factory1, _ = _mock_session_factory(proposal)
        session_factory2, _ = _mock_session_factory(proposal)

        mock_repo = AsyncMock()
        mock_repo.save = AsyncMock(return_value=proposal)

        use_case1 = RegisterProposalUseCase(mock_repo, session_factory1)
        use_case2 = RegisterProposalUseCase(mock_repo, session_factory2)

        _, cid1 = await use_case1.execute(_VALID_DATA)
        _, cid2 = await use_case2.execute(_VALID_DATA)

        assert cid1 != cid2

    async def test_raises_validation_error_for_invalid_data(self):
        from pydantic import ValidationError

        session_factory, _ = _mock_session_factory(MagicMock())
        mock_repo = AsyncMock()

        use_case = RegisterProposalUseCase(mock_repo, session_factory)

        with pytest.raises(ValidationError):
            await use_case.execute({**_VALID_DATA, "net_monthly_income": Decimal("-1")})

    async def test_raises_validation_error_for_missing_field(self):
        from pydantic import ValidationError

        session_factory, _ = _mock_session_factory(MagicMock())
        mock_repo = AsyncMock()

        use_case = RegisterProposalUseCase(mock_repo, session_factory)
        incomplete = {k: v for k, v in _VALID_DATA.items() if k != "requested_amount"}

        with pytest.raises(ValidationError):
            await use_case.execute(incomplete)
