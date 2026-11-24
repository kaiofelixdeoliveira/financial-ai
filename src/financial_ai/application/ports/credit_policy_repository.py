from abc import ABC, abstractmethod
from typing import Optional
from uuid import UUID

from financial_ai.domain.entities.credit_policy import CreditPolicy


class AbstractCreditPolicyRepository(ABC):
    @abstractmethod
    async def get_active(self) -> Optional[CreditPolicy]:
        """Return the single active policy, or None if none exists."""

    @abstractmethod
    async def get_by_id(self, policy_id: UUID) -> Optional[CreditPolicy]:
        """Return a policy by its ID, or None."""

    @abstractmethod
    async def save(self, policy: CreditPolicy) -> None:
        """Persist a new policy row. Rows are immutable — never call again for same ID."""
