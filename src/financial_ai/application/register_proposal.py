from typing import Any
from uuid import UUID, uuid4

from financial_ai.domain.entities.proposal import CreditProposal


class RegisterProposalUseCase:
    def __init__(self, repo: Any, session_factory: Any) -> None:
        self._repo = repo
        self._session_factory = session_factory

    async def execute(self, data: dict[str, Any]) -> tuple[UUID, UUID]:
        correlation_id = uuid4()
        proposal = CreditProposal(**data)
        async with self._session_factory() as session:
            async with session.begin():
                saved = await self._repo.save(session, proposal, correlation_id=correlation_id)
        return saved.proposal_id, correlation_id
