from abc import ABC, abstractmethod
from typing import Optional
from uuid import UUID


class AbstractAnalysisQueryRepository(ABC):
    @abstractmethod
    async def get_by_proposal_id(self, proposal_id: UUID) -> Optional[dict]: ...
