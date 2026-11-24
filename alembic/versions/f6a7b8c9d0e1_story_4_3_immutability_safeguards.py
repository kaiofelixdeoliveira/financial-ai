"""story 4.3 — audit record immutability safeguards

Revision ID: f6a7b8c9d0e1
Revises: e5f6a7b8c9d0
Create Date: 2026-11-04 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op

revision: str = "f6a7b8c9d0e1"
down_revision: Union[str, None] = "e5f6a7b8c9d0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Trigger: prevent UPDATE and DELETE on audit_event at the DB level (primary enforcement)
    op.execute(
        """
        CREATE OR REPLACE FUNCTION prevent_audit_event_mutation()
        RETURNS TRIGGER AS $$
        BEGIN
          RAISE EXCEPTION 'audit_event rows are immutable';
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE TRIGGER audit_event_immutable
        BEFORE UPDATE OR DELETE ON audit_event
        FOR EACH ROW EXECUTE FUNCTION prevent_audit_event_mutation();
        """
    )

    # Application-user privilege restriction (conditional — role may not exist in all environments)
    op.execute(
        """
        DO $$ BEGIN
          IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'financial_ai_app') THEN
            REVOKE UPDATE, DELETE ON audit_event FROM financial_ai_app;
            REVOKE UPDATE, DELETE ON agent_finding FROM financial_ai_app;
            GRANT INSERT, SELECT ON audit_event TO financial_ai_app;
            GRANT INSERT, SELECT ON agent_finding TO financial_ai_app;
          END IF;
        END $$;
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS audit_event_immutable ON audit_event;")
    op.execute("DROP FUNCTION IF EXISTS prevent_audit_event_mutation();")
    # Note: privilege revocations are intentionally not reversed in downgrade
    # to avoid accidentally re-granting UPDATE/DELETE on a production database.
