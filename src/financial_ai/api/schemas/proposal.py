from decimal import Decimal

from pydantic import BaseModel


class CreateProposalRequest(BaseModel):
    net_monthly_income: Decimal
    monthly_subsistence_expenses: Decimal
    current_monthly_debt_commitment: Decimal
    requested_amount: Decimal
    monthly_interest_rate: Decimal
    num_installments: int
    employment_tenure_months: int
