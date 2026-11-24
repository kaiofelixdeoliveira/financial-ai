"""story 3.9 — analysis result persistence and audit events

Revision ID: d4e5f6a7b8c9
Revises: c3d4e5f6a7b8
Create Date: 2026-11-04 00:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "d4e5f6a7b8c9"
down_revision: Union[str, None] = "c3d4e5f6a7b8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add result columns to credit_analysis (nullable; write-once after COMPLETED)
    op.add_column(
        "credit_analysis",
        sa.Column("recommendation_text", sa.Text(), nullable=True),
    )
    op.add_column(
        "credit_analysis",
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_table(
        "agent_execution",
        sa.Column("execution_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("analysis_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("model_version", sa.Text(), nullable=True),
        sa.Column("prompt_version", sa.Text(), nullable=True),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column(
            "tools_called_sequence",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default="[]",
        ),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.Column(
            "policy_snapshot",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("execution_id"),
    )
    op.create_index(
        "ix_agent_execution_analysis_id",
        "agent_execution",
        ["analysis_id"],
    )

    op.create_table(
        "agent_finding",
        sa.Column("finding_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("analysis_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("finding_type", sa.String(50), nullable=False),
        sa.Column("severity", sa.String(20), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("source_tool", sa.String(100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("finding_id"),
    )
    op.create_index(
        "ix_agent_finding_analysis_id",
        "agent_finding",
        ["analysis_id"],
    )

    op.create_table(
        "audit_event",
        sa.Column("event_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("analysis_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("event_type", sa.String(50), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("event_id"),
    )
    op.create_index(
        "ix_audit_event_analysis_id",
        "audit_event",
        ["analysis_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_audit_event_analysis_id", table_name="audit_event")
    op.drop_table("audit_event")
    op.drop_index("ix_agent_finding_analysis_id", table_name="agent_finding")
    op.drop_table("agent_finding")
    op.drop_index("ix_agent_execution_analysis_id", table_name="agent_execution")
    op.drop_table("agent_execution")
    op.drop_column("credit_analysis", "completed_at")
    op.drop_column("credit_analysis", "recommendation_text")
