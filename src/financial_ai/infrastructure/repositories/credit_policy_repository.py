from decimal import Decimal
from typing import Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from financial_ai.application.ports.credit_policy_repository import (
    AbstractCreditPolicyRepository,
)
from financial_ai.domain.entities.credit_policy import CreditPolicy
from financial_ai.infrastructure.models.credit_policy_model import CreditPolicyModel


class SqlAlchemyCreditPolicyRepository(AbstractCreditPolicyRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_active(self) -> Optional[CreditPolicy]:
        result = await self._session.execute(
            select(CreditPolicyModel).where(CreditPolicyModel.is_active.is_(True))
        )
        row = result.scalars().first()
        return _to_domain(row) if row is not None else None

    async def get_by_id(self, policy_id: UUID) -> Optional[CreditPolicy]:
        result = await self._session.execute(
            select(CreditPolicyModel).where(CreditPolicyModel.policy_id == policy_id)
        )
        row = result.scalars().first()
        return _to_domain(row) if row is not None else None

    async def save(self, policy: CreditPolicy) -> None:
        """Stage a new policy row in the current unit-of-work. The caller must commit."""
        row = CreditPolicyModel(
            policy_id=policy.policy_id,
            version=policy.version,
            max_debt_ratio=policy.max_debt_ratio,
            review_debt_ratio_threshold=policy.review_debt_ratio_threshold,
            min_income_required=policy.min_income_required,
            is_active=policy.is_active,
            created_at=policy.created_at,
        )
        self._session.add(row)
        await self._session.flush()


def _to_domain(row: CreditPolicyModel) -> CreditPolicy:
    return CreditPolicy(
        policy_id=row.policy_id,
        version=row.version,
        max_debt_ratio=Decimal(str(row.max_debt_ratio)),
        review_debt_ratio_threshold=Decimal(str(row.review_debt_ratio_threshold)),
        min_income_required=(
            Decimal(str(row.min_income_required))
            if row.min_income_required is not None
            else None
        ),
        is_active=row.is_active,
        created_at=row.created_at,
    )
