"""add credit_proposals table

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-11-02 00:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "b2c3d4e5f6a7"
down_revision: Union[str, None] = "a1b2c3d4e5f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "credit_proposals",
        sa.Column("proposal_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(50), nullable=False),
        sa.Column("net_monthly_income", sa.NUMERIC(19, 4), nullable=False),
        sa.Column("monthly_subsistence_expenses", sa.NUMERIC(19, 4), nullable=False),
        sa.Column("current_monthly_debt_commitment", sa.NUMERIC(19, 4), nullable=False),
        sa.Column("requested_amount", sa.NUMERIC(19, 4), nullable=False),
        sa.Column("monthly_interest_rate", sa.NUMERIC(19, 4), nullable=False),
        sa.Column("num_installments", sa.Integer(), nullable=False),
        sa.Column("employment_tenure_months", sa.Integer(), nullable=False),
        sa.Column("correlation_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.PrimaryKeyConstraint("proposal_id"),
    )


def downgrade() -> None:
    op.drop_table("credit_proposals")
