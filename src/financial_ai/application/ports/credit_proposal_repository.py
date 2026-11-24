from abc import ABC, abstractmethod
from uuid import UUID

from financial_ai.domain.entities.proposal import CreditProposal


class AbstractCreditProposalRepository(ABC):
    @abstractmethod
    async def get_by_id(self, proposal_id: UUID) -> CreditProposal | None: ...
