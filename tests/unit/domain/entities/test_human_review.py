"""Unit tests for HumanReview domain entity."""
import ast
from pathlib import Path
from uuid import uuid4

import pytest
from pydantic import ValidationError

from financial_ai.domain.entities.human_review import (
    HumanReview,
    ReviewDecision,
    ReviewerRole,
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


# --- ReviewDecision enum ---

def test_review_decision_values():
    assert ReviewDecision.APPROVED == "APPROVED"
    assert ReviewDecision.REJECTED == "REJECTED"
    assert ReviewDecision.ESCALATED == "ESCALATED"


def test_review_decision_has_exactly_three_values():
    assert len(ReviewDecision) == 3


# --- ReviewerRole enum ---

def test_reviewer_role_values():
    assert ReviewerRole.ANALYST == "ANALYST"
    assert ReviewerRole.MANAGER == "MANAGER"
    assert ReviewerRole.COMPLIANCE == "COMPLIANCE"


def test_reviewer_role_has_exactly_three_values():
    assert len(ReviewerRole) == 3


# --- Valid construction ---

def test_valid_review_created_successfully():
    review = _make_review()
    assert review.decision == ReviewDecision.APPROVED
    assert review.reviewer_role == ReviewerRole.ANALYST
    assert review.reviewer_id == "analyst-001"
    assert len(review.justification) >= 10


def test_review_id_is_auto_generated():
    r1 = _make_review()
    r2 = _make_review()
    assert r1.review_id != r2.review_id


def test_created_at_is_auto_generated():
    review = _make_review()
    assert review.created_at is not None


def test_all_decisions_accepted():
    for decision in ReviewDecision:
        review = _make_review(decision=decision)
        assert review.decision == decision


def test_all_reviewer_roles_accepted():
    for role in ReviewerRole:
        review = _make_review(reviewer_role=role)
        assert review.reviewer_role == role


# --- Required field validation ---

def test_missing_proposal_id_raises():
    with pytest.raises(ValidationError, match="proposal_id"):
        HumanReview(
            analysis_id=uuid4(),
            reviewer_id="analyst-001",
            reviewer_role=ReviewerRole.ANALYST,
            decision=ReviewDecision.APPROVED,
            justification="Sufficient justification here.",
        )


def test_missing_analysis_id_raises():
    with pytest.raises(ValidationError, match="analysis_id"):
        HumanReview(
            proposal_id=uuid4(),
            reviewer_id="analyst-001",
            reviewer_role=ReviewerRole.ANALYST,
            decision=ReviewDecision.APPROVED,
            justification="Sufficient justification here.",
        )


def test_missing_reviewer_id_raises():
    with pytest.raises(ValidationError, match="reviewer_id"):
        HumanReview(
            proposal_id=uuid4(),
            analysis_id=uuid4(),
            reviewer_role=ReviewerRole.ANALYST,
            decision=ReviewDecision.APPROVED,
            justification="Sufficient justification here.",
        )


def test_missing_reviewer_role_raises():
    with pytest.raises(ValidationError, match="reviewer_role"):
        HumanReview(
            proposal_id=uuid4(),
            analysis_id=uuid4(),
            reviewer_id="analyst-001",
            decision=ReviewDecision.APPROVED,
            justification="Sufficient justification here.",
        )


def test_missing_decision_raises():
    with pytest.raises(ValidationError, match="decision"):
        HumanReview(
            proposal_id=uuid4(),
            analysis_id=uuid4(),
            reviewer_id="analyst-001",
            reviewer_role=ReviewerRole.ANALYST,
            justification="Sufficient justification here.",
        )


def test_missing_justification_raises():
    with pytest.raises(ValidationError, match="justification"):
        HumanReview(
            proposal_id=uuid4(),
            analysis_id=uuid4(),
            reviewer_id="analyst-001",
            reviewer_role=ReviewerRole.ANALYST,
            decision=ReviewDecision.APPROVED,
        )


# --- Justification length validation ---

def test_justification_exactly_10_chars_accepted():
    review = _make_review(justification="1234567890")
    assert review.justification == "1234567890"


def test_justification_9_chars_raises():
    with pytest.raises(ValidationError, match="justification"):
        _make_review(justification="123456789")


def test_justification_empty_raises():
    with pytest.raises(ValidationError, match="justification"):
        _make_review(justification="")


def test_justification_long_accepted():
    long_text = "A" * 500
    review = _make_review(justification=long_text)
    assert len(review.justification) == 500


# --- reviewer_id validation ---

def test_blank_reviewer_id_raises():
    with pytest.raises(ValidationError, match="reviewer_id"):
        _make_review(reviewer_id="   ")


def test_whitespace_only_reviewer_id_raises():
    with pytest.raises(ValidationError, match="reviewer_id"):
        _make_review(reviewer_id="\t\n")


# --- Invalid enum values ---

def test_invalid_decision_raises():
    with pytest.raises(ValidationError):
        _make_review(decision="MANUAL_REVIEW")  # type: ignore


def test_invalid_reviewer_role_raises():
    with pytest.raises(ValidationError):
        _make_review(reviewer_role="ADMIN")  # type: ignore


# --- Immutability ---

def test_review_is_frozen():
    review = _make_review()
    with pytest.raises(Exception):
        review.decision = ReviewDecision.REJECTED  # type: ignore


# --- Import boundary: no SQLAlchemy in domain entity ---

def test_domain_entity_has_no_sqlalchemy_import():
    entity_path = (
        Path(__file__).parents[4]
        / "src"
        / "financial_ai"
        / "domain"
        / "entities"
        / "human_review.py"
    )
    source = entity_path.read_text(encoding="utf-8")
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            else:
                names = [node.module] if node.module else []
            for name in names:
                assert not (name or "").startswith("sqlalchemy"), (
                    f"domain/entities/human_review.py imports sqlalchemy: {name}"
                )
