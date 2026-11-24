from abc import ABC, abstractmethod
from typing import Optional
from uuid import UUID


class AbstractAuditQueryRepository(ABC):
    @abstractmethod
    async def get_audit(
        self,
        proposal_id: UUID,
        analysis_id: UUID,
        limit: int,
        cursor: Optional[str],
        event_type: Optional[str],
    ) -> Optional[dict]: ...
