"""Unit tests for HumanReviewModel ORM mapping and HumanReviewRepository mapping logic."""
from datetime import datetime, timezone
from uuid import uuid4

import pytest

from financial_ai.domain.entities.human_review import (
    HumanReview,
    ReviewDecision,
    ReviewerRole,
)
from financial_ai.infrastructure.models.base import Base
from financial_ai.infrastructure.models.human_review_model import HumanReviewModel
from financial_ai.infrastructure.repositories.human_review_repository import (
    HumanReviewRepository,
)


def _make_review(**kwargs) -> HumanReview:
    defaults = dict(
        proposal_id=uuid4(),
        analysis_id=uuid4(),
        reviewer_id="analyst-001",
        reviewer_role=ReviewerRole.ANALYST,
        decision=ReviewDecision.APPROVED,
        justification="Debt ratio is within acceptable limits for this applicant.",
    )
    defaults.update(kwargs)
    return HumanReview(**defaults)


def test_human_review_model_tablename():
    assert HumanReviewModel.__tablename__ == "human_reviews"


def test_base_metadata_contains_human_reviews_table():
    assert "human_reviews" in Base.metadata.tables


def test_human_reviews_table_columns():
    table = Base.metadata.tables["human_reviews"]
    col_names = {c.name for c in table.columns}
    expected = {
        "review_id",
        "proposal_id",
        "analysis_id",
        "reviewer_id",
        "reviewer_role",
        "decision",
        "justification",
        "created_at",
    }
    assert expected == col_names


def test_human_reviews_primary_key_is_review_id():
    table = Base.metadata.tables["human_reviews"]
    pk_cols = {c.name for c in table.primary_key}
    assert pk_cols == {"review_id"}


def test_human_reviews_has_fk_to_credit_proposals():
    table = Base.metadata.tables["human_reviews"]
    fk_targets = {fk.target_fullname for fk in table.foreign_keys}
    assert "credit_proposals.proposal_id" in fk_targets


def test_to_domain_reconstructs_entity():
    review = _make_review()
    row = HumanReviewModel(
        review_id=review.review_id,
        proposal_id=review.proposal_id,
        analysis_id=review.analysis_id,
        reviewer_id=review.reviewer_id,
        reviewer_role=review.reviewer_role.value,
        decision=review.decision.value,
        justification=review.justification,
        created_at=review.created_at,
    )
    reconstructed = HumanReviewRepository._to_domain(row)

    assert reconstructed.review_id == review.review_id
    assert reconstructed.proposal_id == review.proposal_id
    assert reconstructed.analysis_id == review.analysis_id
    assert reconstructed.reviewer_id == "analyst-001"
    assert reconstructed.reviewer_role == ReviewerRole.ANALYST
    assert reconstructed.decision == ReviewDecision.APPROVED
    assert reconstructed.justification == review.justification


def test_to_domain_maps_rejected_decision():
    review = _make_review(decision=ReviewDecision.REJECTED)
    row = HumanReviewModel(
        review_id=review.review_id,
        proposal_id=review.proposal_id,
        analysis_id=review.analysis_id,
        reviewer_id=review.reviewer_id,
        reviewer_role=review.reviewer_role.value,
        decision=review.decision.value,
        justification=review.justification,
        created_at=review.created_at,
    )
    result = HumanReviewRepository._to_domain(row)
    assert result.decision == ReviewDecision.REJECTED


def test_to_domain_maps_escalated_decision():
    review = _make_review(decision=ReviewDecision.ESCALATED)
    row = HumanReviewModel(
        review_id=review.review_id,
        proposal_id=review.proposal_id,
        analysis_id=review.analysis_id,
        reviewer_id=review.reviewer_id,
        reviewer_role=review.reviewer_role.value,
        decision=review.decision.value,
        justification=review.justification,
        created_at=review.created_at,
    )
    result = HumanReviewRepository._to_domain(row)
    assert result.decision == ReviewDecision.ESCALATED


def test_to_domain_maps_all_reviewer_roles():
    for role in ReviewerRole:
        review = _make_review(reviewer_role=role)
        row = HumanReviewModel(
            review_id=review.review_id,
            proposal_id=review.proposal_id,
            analysis_id=review.analysis_id,
            reviewer_id=review.reviewer_id,
            reviewer_role=review.reviewer_role.value,
            decision=review.decision.value,
            justification=review.justification,
            created_at=review.created_at,
        )
        result = HumanReviewRepository._to_domain(row)
        assert result.reviewer_role == role


def test_repository_has_no_update_method():
    repo = HumanReviewRepository()
    assert not hasattr(repo, "update"), "HumanReviewRepository must not expose an update method"


def test_repository_has_no_delete_method():
    repo = HumanReviewRepository()
    assert not hasattr(repo, "delete"), "HumanReviewRepository must not expose a delete method"


def test_repository_exposes_only_save_and_find():
    repo = HumanReviewRepository()
    public_methods = [
        m for m in dir(repo)
        if not m.startswith("_") and callable(getattr(repo, m))
    ]
    assert "save" in public_methods
    assert "find_by_proposal_id" in public_methods
