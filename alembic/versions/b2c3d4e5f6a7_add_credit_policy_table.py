"""add credit_policy table

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-11-02 12:00:00.000000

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
        "credit_policy",
        sa.Column(
            "policy_id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            nullable=False,
        ),
        sa.Column("version", sa.String(50), nullable=False, unique=True),
        sa.Column("max_debt_ratio", sa.Numeric(precision=7, scale=4), nullable=False),
        sa.Column(
            "review_debt_ratio_threshold",
            sa.Numeric(precision=7, scale=4),
            nullable=False,
        ),
        sa.Column(
            "min_income_required", sa.Numeric(precision=15, scale=2), nullable=True
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_credit_policy_is_active",
        "credit_policy",
        ["is_active"],
        unique=False,
    )
    # Enforce at most one active policy at the DB level
    op.execute(
        "CREATE UNIQUE INDEX uq_credit_policy_single_active "
        "ON credit_policy (is_active) WHERE is_active = TRUE"
    )
    op.create_index(
        "uq_credit_policy_version",
        "credit_policy",
        ["version"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("uq_credit_policy_version", table_name="credit_policy")
    op.execute("DROP INDEX IF EXISTS uq_credit_policy_single_active")
    op.drop_index("ix_credit_policy_is_active", table_name="credit_policy")
    op.drop_table("credit_policy")
