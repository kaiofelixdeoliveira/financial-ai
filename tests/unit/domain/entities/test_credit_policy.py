"""Unit tests for the CreditPolicy domain entity."""
from decimal import Decimal
from uuid import UUID

import pytest
from pydantic import ValidationError

from financial_ai.domain.entities.credit_policy import CreditPolicy


VALID_KWARGS = dict(
    version="v1.0",
    max_debt_ratio=Decimal("0.40"),
    review_debt_ratio_threshold=Decimal("0.30"),
)


class TestCreditPolicyCreation:
    def test_valid_policy_creates_instance(self):
        policy = CreditPolicy(**VALID_KWARGS)
        assert policy.version == "v1.0"
        assert policy.max_debt_ratio == Decimal("0.40")
        assert policy.review_debt_ratio_threshold == Decimal("0.30")
        assert policy.is_active is True
        assert policy.min_income_required is None
        assert isinstance(policy.policy_id, UUID)

    def test_with_min_income_required(self):
        policy = CreditPolicy(**VALID_KWARGS, min_income_required=Decimal("3000.00"))
        assert policy.min_income_required == Decimal("3000.00")

    def test_is_frozen(self):
        policy = CreditPolicy(**VALID_KWARGS)
        with pytest.raises(ValidationError):
            policy.version = "v2.0"  # type: ignore[misc]

    def test_is_active_defaults_true(self):
        policy = CreditPolicy(**VALID_KWARGS)
        assert policy.is_active is True

    def test_is_active_can_be_false(self):
        policy = CreditPolicy(**VALID_KWARGS, is_active=False)
        assert policy.is_active is False

    def test_policy_id_is_unique_per_instance(self):
        p1 = CreditPolicy(**VALID_KWARGS)
        p2 = CreditPolicy(**VALID_KWARGS)
        assert p1.policy_id != p2.policy_id


class TestCreditPolicyValidation:
    def test_max_debt_ratio_zero_raises(self):
        with pytest.raises(ValidationError):
            CreditPolicy(**{**VALID_KWARGS, "max_debt_ratio": Decimal("0")})

    def test_max_debt_ratio_negative_raises(self):
        with pytest.raises(ValidationError):
            CreditPolicy(**{**VALID_KWARGS, "max_debt_ratio": Decimal("-0.10")})

    def test_review_threshold_zero_raises(self):
        with pytest.raises(ValidationError):
            CreditPolicy(**{**VALID_KWARGS, "review_debt_ratio_threshold": Decimal("0")})

    def test_review_threshold_negative_raises(self):
        with pytest.raises(ValidationError):
            CreditPolicy(
                **{**VALID_KWARGS, "review_debt_ratio_threshold": Decimal("-0.10")}
            )

    def test_review_threshold_equal_to_max_raises(self):
        with pytest.raises(ValidationError):
            CreditPolicy(
                **{
                    **VALID_KWARGS,
                    "max_debt_ratio": Decimal("0.40"),
                    "review_debt_ratio_threshold": Decimal("0.40"),
                }
            )

    def test_review_threshold_above_max_raises(self):
        with pytest.raises(ValidationError):
            CreditPolicy(
                **{
                    **VALID_KWARGS,
                    "max_debt_ratio": Decimal("0.40"),
                    "review_debt_ratio_threshold": Decimal("0.50"),
                }
            )

    def test_float_max_debt_ratio_raises(self):
        with pytest.raises(ValidationError):
            CreditPolicy(**{**VALID_KWARGS, "max_debt_ratio": 0.40})  # type: ignore[arg-type]

    def test_float_review_threshold_raises(self):
        with pytest.raises(ValidationError):
            CreditPolicy(**{**VALID_KWARGS, "review_debt_ratio_threshold": 0.30})  # type: ignore[arg-type]

    def test_min_income_required_zero_raises(self):
        with pytest.raises(ValidationError):
            CreditPolicy(**VALID_KWARGS, min_income_required=Decimal("0"))

    def test_min_income_required_negative_raises(self):
        with pytest.raises(ValidationError):
            CreditPolicy(**VALID_KWARGS, min_income_required=Decimal("-100"))

    def test_float_min_income_required_raises(self):
        with pytest.raises(ValidationError):
            CreditPolicy(**VALID_KWARGS, min_income_required=3000.0)  # type: ignore[arg-type]

    def test_version_required(self):
        kwargs = {k: v for k, v in VALID_KWARGS.items() if k != "version"}
        with pytest.raises(ValidationError):
            CreditPolicy(**kwargs)


class TestCreditPolicyNaNAndInfinity:
    def test_nan_max_debt_ratio_raises(self):
        with pytest.raises(ValidationError):
            CreditPolicy(**{**VALID_KWARGS, "max_debt_ratio": Decimal("NaN")})

    def test_infinity_max_debt_ratio_raises(self):
        with pytest.raises(ValidationError):
            CreditPolicy(**{**VALID_KWARGS, "max_debt_ratio": Decimal("Infinity")})

    def test_nan_review_threshold_raises(self):
        with pytest.raises(ValidationError):
            CreditPolicy(
                **{**VALID_KWARGS, "review_debt_ratio_threshold": Decimal("NaN")}
            )

    def test_nan_min_income_required_raises(self):
        with pytest.raises(ValidationError):
            CreditPolicy(**VALID_KWARGS, min_income_required=Decimal("NaN"))

    def test_infinity_min_income_required_raises(self):
        with pytest.raises(ValidationError):
            CreditPolicy(**VALID_KWARGS, min_income_required=Decimal("Infinity"))


class TestCreditPolicyThresholdEdgeCases:
    def test_review_threshold_just_below_max_is_valid(self):
        policy = CreditPolicy(
            version="v1.0",
            max_debt_ratio=Decimal("0.40"),
            review_debt_ratio_threshold=Decimal("0.3999"),
        )
        assert policy.review_debt_ratio_threshold == Decimal("0.3999")

    def test_very_small_thresholds_valid(self):
        policy = CreditPolicy(
            version="v1.0",
            max_debt_ratio=Decimal("0.0002"),
            review_debt_ratio_threshold=Decimal("0.0001"),
        )
        assert policy.max_debt_ratio == Decimal("0.0002")

    def test_custom_policy_id(self):
        import uuid
        fixed_id = uuid.UUID("12345678-1234-5678-1234-567812345678")
        policy = CreditPolicy(**VALID_KWARGS, policy_id=fixed_id)
        assert policy.policy_id == fixed_id


class TestCreditPolicyImportBoundary:
    def test_no_sqlalchemy_import(self):
        import importlib
        import sys
        mod = sys.modules.get("financial_ai.domain.entities.credit_policy")
        if mod is None:
            mod = importlib.import_module("financial_ai.domain.entities.credit_policy")
        src = __import__("inspect").getsource(mod)
        assert "sqlalchemy" not in src
        assert "boto3" not in src
        assert "langchain" not in src
