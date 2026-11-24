from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from financial_ai.domain.entities.proposal import CreditProposal, ProposalStatus
from financial_ai.infrastructure.models.credit_proposal_model import CreditProposalModel


class CreditProposalRepository:
    async def get_by_id(
        self, session: AsyncSession, proposal_id: UUID
    ) -> CreditProposal | None:
        result = await session.execute(
            select(CreditProposalModel).where(
                CreditProposalModel.proposal_id == proposal_id
            )
        )
        row = result.scalar_one_or_none()
        if row is None:
            return None
        return self._to_domain(row)

    async def claim_for_analysis(
        self, session: AsyncSession, proposal_id: UUID
    ) -> UUID | None:
        """Conditionally update status PENDING→ANALYSIS_REQUESTED.

        Returns the proposal's correlation_id (generating a fresh one if NULL)
        when the row was updated, or None if no PENDING row matched (proposal
        absent or status already beyond PENDING).
        """
        from uuid import uuid4 as _uuid4
        stmt = (
            update(CreditProposalModel)
            .where(
                CreditProposalModel.proposal_id == proposal_id,
                CreditProposalModel.status == ProposalStatus.PENDING.value,
            )
            .values(status=ProposalStatus.ANALYSIS_REQUESTED.value)
            .returning(
                CreditProposalModel.proposal_id,
                CreditProposalModel.correlation_id,
            )
        )
        result = await session.execute(stmt)
        row = result.one_or_none()
        if row is None:
            return None
        _pid, corr_id = row
        return corr_id if corr_id is not None else _uuid4()

    async def save(
        self,
        session: AsyncSession,
        proposal: CreditProposal,
        *,
        correlation_id: UUID | None = None,
    ) -> CreditProposal:
        row = await session.get(CreditProposalModel, proposal.proposal_id)
        if row is None:
            row = CreditProposalModel()
            session.add(row)
        self._from_domain(proposal, row)
        if correlation_id is not None:
            row.correlation_id = correlation_id
        await session.flush()
        return self._to_domain(row)

    @staticmethod
    def _to_domain(row: CreditProposalModel) -> CreditProposal:
        return CreditProposal(
            proposal_id=row.proposal_id,
            status=ProposalStatus(row.status),
            net_monthly_income=row.net_monthly_income,
            monthly_subsistence_expenses=row.monthly_subsistence_expenses,
            current_monthly_debt_commitment=row.current_monthly_debt_commitment,
            requested_amount=row.requested_amount,
            monthly_interest_rate=row.monthly_interest_rate,
            num_installments=row.num_installments,
            employment_tenure_months=row.employment_tenure_months,
        )

    @staticmethod
    def _from_domain(proposal: CreditProposal, row: CreditProposalModel) -> None:
        row.proposal_id = proposal.proposal_id
        row.status = proposal.status.value
        row.net_monthly_income = proposal.net_monthly_income
        row.monthly_subsistence_expenses = proposal.monthly_subsistence_expenses
        row.current_monthly_debt_commitment = proposal.current_monthly_debt_commitment
        row.requested_amount = proposal.requested_amount
        row.monthly_interest_rate = proposal.monthly_interest_rate
        row.num_installments = proposal.num_installments
        row.employment_tenure_months = proposal.employment_tenure_months
