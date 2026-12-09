from uuid import UUID

from financial_ai.application.ports.credit_proposal_repository import (
    AbstractCreditProposalRepository,
)
from financial_ai.domain.entities.proposal import CreditProposal


class ProposalNotFoundError(Exception):
    pass


class QueryProposalUseCase:
    def __init__(self, repository: AbstractCreditProposalRepository) -> None:
        self._repository = repository

    async def execute(self, proposal_id: UUID) -> CreditProposal:
        proposal = await self._repository.get_by_id(proposal_id)
        if proposal is None:
            raise ProposalNotFoundError(f"Proposal {proposal_id} not found")
        return proposal
