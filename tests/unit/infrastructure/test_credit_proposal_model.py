"""Unit tests for CreditProposalModel ORM mapping and CreditProposalRepository mapping logic."""
from decimal import Decimal
from uuid import uuid4

import pytest

from financial_ai.domain.entities.proposal import CreditProposal, ProposalStatus
from financial_ai.infrastructure.models.base import Base
from financial_ai.infrastructure.models.credit_proposal_model import CreditProposalModel
from financial_ai.infrastructure.repositories.credit_proposal_repository import (
    CreditProposalRepository,
)


def _make_proposal(**kwargs) -> CreditProposal:
    defaults = dict(
        net_monthly_income=Decimal("5000.00"),
        monthly_subsistence_expenses=Decimal("1000.00"),
        current_monthly_debt_commitment=Decimal("500.00"),
        requested_amount=Decimal("20000.00"),
        monthly_interest_rate=Decimal("0.0150"),
        num_installments=24,
        employment_tenure_months=36,
    )
    defaults.update(kwargs)
    return CreditProposal(**defaults)


def test_credit_proposal_model_tablename():
    assert CreditProposalModel.__tablename__ == "credit_proposals"


def test_base_metadata_contains_credit_proposals_table():
    assert "credit_proposals" in Base.metadata.tables


def test_credit_proposals_table_columns():
    table = Base.metadata.tables["credit_proposals"]
    col_names = {c.name for c in table.columns}
    expected = {
        "proposal_id",
        "status",
        "net_monthly_income",
        "monthly_subsistence_expenses",
        "current_monthly_debt_commitment",
        "requested_amount",
        "monthly_interest_rate",
        "num_installments",
        "employment_tenure_months",
        "correlation_id",
    }
    assert expected.issubset(col_names)


def test_credit_proposals_primary_key_is_proposal_id():
    table = Base.metadata.tables["credit_proposals"]
    pk_cols = {c.name for c in table.primary_key}
    assert pk_cols == {"proposal_id"}


def test_monetary_columns_are_numeric_19_4():
    table = Base.metadata.tables["credit_proposals"]
    from sqlalchemy import NUMERIC, Numeric
    monetary_cols = [
        "net_monthly_income",
        "monthly_subsistence_expenses",
        "current_monthly_debt_commitment",
        "requested_amount",
        "monthly_interest_rate",
    ]
    for col_name in monetary_cols:
        col = table.c[col_name]
        assert isinstance(col.type, (NUMERIC, Numeric)), (
            f"{col_name} should be NUMERIC, got {type(col.type)}"
        )
        assert col.type.precision == 19, f"{col_name} precision should be 19"
        assert col.type.scale == 4, f"{col_name} scale should be 4"


def test_from_domain_sets_all_fields():
    proposal = _make_proposal()
    row = CreditProposalModel()
    CreditProposalRepository._from_domain(proposal, row)

    assert row.proposal_id == proposal.proposal_id
    assert row.status == "PENDING"
    assert row.net_monthly_income == Decimal("5000.00")
    assert row.monthly_subsistence_expenses == Decimal("1000.00")
    assert row.current_monthly_debt_commitment == Decimal("500.00")
    assert row.requested_amount == Decimal("20000.00")
    assert row.monthly_interest_rate == Decimal("0.0150")
    assert row.num_installments == 24
    assert row.employment_tenure_months == 36


def test_to_domain_reconstructs_entity():
    proposal = _make_proposal()
    row = CreditProposalModel()
    CreditProposalRepository._from_domain(proposal, row)
    reconstructed = CreditProposalRepository._to_domain(row)

    assert reconstructed.proposal_id == proposal.proposal_id
    assert reconstructed.status == ProposalStatus.PENDING
    assert reconstructed.net_monthly_income == Decimal("5000.00")
    assert reconstructed.requested_amount == Decimal("20000.00")
    assert reconstructed.monthly_interest_rate == Decimal("0.0150")
    assert reconstructed.num_installments == 24
    assert reconstructed.employment_tenure_months == 36


def test_round_trip_preserves_all_fields():
    proposal = _make_proposal(
        net_monthly_income=Decimal("9999.9999"),
        monthly_interest_rate=Decimal("0.0001"),
        num_installments=60,
        employment_tenure_months=0,
    )
    row = CreditProposalModel()
    CreditProposalRepository._from_domain(proposal, row)
    result = CreditProposalRepository._to_domain(row)

    assert result.net_monthly_income == Decimal("9999.9999")
    assert result.monthly_interest_rate == Decimal("0.0001")
    assert result.num_installments == 60
    assert result.employment_tenure_months == 0


def test_to_domain_maps_non_pending_status():
    proposal = _make_proposal()
    row = CreditProposalModel()
    CreditProposalRepository._from_domain(proposal, row)
    row.status = "ANALYSIS_REQUESTED"
    result = CreditProposalRepository._to_domain(row)
    assert result.status == ProposalStatus.ANALYSIS_REQUESTED


def test_domain_entity_has_no_sqlalchemy_import():
    """Domain entity must not import SQLAlchemy (import boundary enforcement)."""
    import ast
    from pathlib import Path

    proposal_path = Path(__file__).parents[3] / "src" / "financial_ai" / "domain" / "entities" / "proposal.py"
    source = proposal_path.read_text(encoding="utf-8")
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            else:
                names = [node.module] if node.module else []
            for name in names:
                assert not (name or "").startswith("sqlalchemy"), (
                    f"domain/entities/proposal.py imports sqlalchemy: {name}"
                )
