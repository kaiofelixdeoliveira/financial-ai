from abc import ABC, abstractmethod
from typing import Optional
from uuid import UUID


class AbstractHistoryQueryRepository(ABC):
    @abstractmethod
    async def get_history(self, proposal_id: UUID, limit: int) -> Optional[dict]:
        """Return execution history for a proposal.

        Returns None when the proposal_id does not exist.
        Returns a dict with 'analyses' list (possibly empty) when the proposal exists.
        """
