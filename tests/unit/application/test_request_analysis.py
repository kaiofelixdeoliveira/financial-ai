from unittest.mock import AsyncMock, MagicMock, patch
from uuid import UUID, uuid4

import pytest

from financial_ai.application.query_proposal import ProposalNotFoundError
from financial_ai.application.request_analysis import (
    AnalysisAlreadyRequestedError,
    RequestAnalysisUseCase,
)
from financial_ai.domain.entities.analysis import CreditAnalysis
from financial_ai.domain.entities.proposal import CreditProposal, ProposalStatus


def _make_proposal(proposal_id: UUID | None = None) -> CreditProposal:
    from decimal import Decimal
    return CreditProposal(
        proposal_id=proposal_id or uuid4(),
        net_monthly_income=Decimal("5000"),
        monthly_subsistence_expenses=Decimal("1000"),
        current_monthly_debt_commitment=Decimal("500"),
        requested_amount=Decimal("10000"),
        monthly_interest_rate=Decimal("0.05"),
        num_installments=12,
        employment_tenure_months=24,
    )


def _make_use_case(
    proposal=None,
    correlation_id=None,
) -> tuple[RequestAnalysisUseCase, MagicMock, MagicMock, MagicMock]:
    proposal_repo = MagicMock()
    proposal_repo.get_by_id = AsyncMock(return_value=proposal)
    proposal_repo.claim_for_analysis = AsyncMock(return_value=correlation_id)

    analysis_repo = MagicMock()
    analysis_repo.save = AsyncMock(side_effect=lambda session, a: a)

    outbox_repo_instance = MagicMock()
    outbox_repo_instance.save = AsyncMock()
    outbox_repo_factory = MagicMock(return_value=outbox_repo_instance)

    session = AsyncMock()
    session.__aenter__ = AsyncMock(return_value=session)
    session.__aexit__ = AsyncMock(return_value=False)
    begin_cm = AsyncMock()
    begin_cm.__aenter__ = AsyncMock(return_value=None)
    begin_cm.__aexit__ = AsyncMock(return_value=False)
    session.begin = MagicMock(return_value=begin_cm)

    session_factory = MagicMock(return_value=session)

    use_case = RequestAnalysisUseCase(
        proposal_repo, analysis_repo, outbox_repo_factory, session_factory
    )
    return use_case, proposal_repo, analysis_repo, outbox_repo_instance


class TestRequestAnalysisUseCase:
    async def test_returns_analysis_id_on_success(self):
        proposal_id = uuid4()
        proposal = _make_proposal(proposal_id)
        correlation_id = uuid4()
        use_case, *_ = _make_use_case(proposal=proposal, correlation_id=correlation_id)

        result = await use_case.execute(proposal_id)

        assert isinstance(result, UUID)

    async def test_raises_proposal_not_found_when_proposal_missing(self):
        use_case, *_ = _make_use_case(proposal=None)

        with pytest.raises(ProposalNotFoundError):
            await use_case.execute(uuid4())

    async def test_raises_already_requested_when_claim_returns_none(self):
        proposal_id = uuid4()
        proposal = _make_proposal(proposal_id)
        use_case, *_ = _make_use_case(proposal=proposal, correlation_id=None)

        with pytest.raises(AnalysisAlreadyRequestedError):
            await use_case.execute(proposal_id)

    async def test_saves_analysis_entity(self):
        proposal_id = uuid4()
        proposal = _make_proposal(proposal_id)
        correlation_id = uuid4()
        use_case, proposal_repo, analysis_repo, _ = _make_use_case(
            proposal=proposal, correlation_id=correlation_id
        )

        await use_case.execute(proposal_id)

        analysis_repo.save.assert_awaited_once()
        saved_analysis = analysis_repo.save.call_args[0][1]
        assert saved_analysis.proposal_id == proposal_id

    async def test_saves_outbox_event(self):
        proposal_id = uuid4()
        proposal = _make_proposal(proposal_id)
        correlation_id = uuid4()
        use_case, _, analysis_repo, outbox_repo = _make_use_case(
            proposal=proposal, correlation_id=correlation_id
        )

        await use_case.execute(proposal_id)

        outbox_repo.save.assert_awaited_once()
        saved_event = outbox_repo.save.call_args[0][0]
        assert saved_event.proposal_id == proposal_id
        assert saved_event.correlation_id == correlation_id

    async def test_outbox_event_links_to_analysis(self):
        proposal_id = uuid4()
        proposal = _make_proposal(proposal_id)
        correlation_id = uuid4()
        use_case, _, analysis_repo, outbox_repo = _make_use_case(
            proposal=proposal, correlation_id=correlation_id
        )

        analysis_id = await use_case.execute(proposal_id)

        saved_event = outbox_repo.save.call_args[0][0]
        assert saved_event.analysis_id == analysis_id

    async def test_claims_proposal_with_correct_id(self):
        proposal_id = uuid4()
        proposal = _make_proposal(proposal_id)
        correlation_id = uuid4()
        use_case, proposal_repo, *_ = _make_use_case(
            proposal=proposal, correlation_id=correlation_id
        )

        await use_case.execute(proposal_id)

        proposal_repo.claim_for_analysis.assert_awaited_once()
        call_args = proposal_repo.claim_for_analysis.call_args[0]
        assert call_args[1] == proposal_id

    async def test_does_not_claim_when_proposal_not_found(self):
        use_case, proposal_repo, *_ = _make_use_case(proposal=None)

        with pytest.raises(ProposalNotFoundError):
            await use_case.execute(uuid4())

        proposal_repo.claim_for_analysis.assert_not_awaited()

    async def test_returned_analysis_id_matches_saved_analysis(self):
        proposal_id = uuid4()
        proposal = _make_proposal(proposal_id)
        correlation_id = uuid4()
        use_case, _, analysis_repo, _ = _make_use_case(
            proposal=proposal, correlation_id=correlation_id
        )

        analysis_id = await use_case.execute(proposal_id)

        saved_analysis = analysis_repo.save.call_args[0][1]
        assert saved_analysis.analysis_id == analysis_id

    async def test_outbox_event_status_is_pending(self):
        from financial_ai.domain.entities.analysis import OutboxEventStatus
        proposal_id = uuid4()
        proposal = _make_proposal(proposal_id)
        correlation_id = uuid4()
        use_case, _, _, outbox_repo = _make_use_case(
            proposal=proposal, correlation_id=correlation_id
        )

        await use_case.execute(proposal_id)

        saved_event = outbox_repo.save.call_args[0][0]
        assert saved_event.status == OutboxEventStatus.PENDING
