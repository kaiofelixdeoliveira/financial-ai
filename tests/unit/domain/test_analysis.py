from datetime import datetime, timezone
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from financial_ai.domain.entities import (
    AnalysisStatus,
    CreditAnalysis,
    OutboxEvent,
    OutboxEventStatus,
    ProposalStatus,
)


# ---------------------------------------------------------------------------
# AnalysisStatus enum
# ---------------------------------------------------------------------------

def test_analysis_status_values():
    assert set(AnalysisStatus) == {
        AnalysisStatus.PENDING,
        AnalysisStatus.PROCESSING,
        AnalysisStatus.COMPLETED,
        AnalysisStatus.FAILED,
    }


def test_analysis_status_string_values():
    assert AnalysisStatus.PENDING == "PENDING"
    assert AnalysisStatus.PROCESSING == "PROCESSING"
    assert AnalysisStatus.COMPLETED == "COMPLETED"
    assert AnalysisStatus.FAILED == "FAILED"


# ---------------------------------------------------------------------------
# OutboxEventStatus enum
# ---------------------------------------------------------------------------

def test_outbox_event_status_values():
    assert set(OutboxEventStatus) == {
        OutboxEventStatus.PENDING,
        OutboxEventStatus.PUBLISHED,
        OutboxEventStatus.FAILED,
    }


def test_outbox_event_status_string_values():
    assert OutboxEventStatus.PENDING == "PENDING"
    assert OutboxEventStatus.PUBLISHED == "PUBLISHED"
    assert OutboxEventStatus.FAILED == "FAILED"


# ---------------------------------------------------------------------------
# No ambiguous overlap between ProposalStatus and AnalysisStatus
# ---------------------------------------------------------------------------

def test_analysis_status_non_pending_values_not_in_proposal_status():
    proposal_str_values = {str(v) for v in ProposalStatus}
    analysis_non_pending = {str(v) for v in AnalysisStatus if v != AnalysisStatus.PENDING}
    assert analysis_non_pending.isdisjoint(proposal_str_values), (
        f"AnalysisStatus non-PENDING values overlap with ProposalStatus: "
        f"{analysis_non_pending & proposal_str_values}"
    )


def test_proposal_status_non_pending_values_not_in_analysis_status():
    analysis_str_values = {str(v) for v in AnalysisStatus}
    proposal_non_pending = {str(v) for v in ProposalStatus if v != ProposalStatus.PENDING}
    assert proposal_non_pending.isdisjoint(analysis_str_values), (
        f"ProposalStatus non-PENDING values overlap with AnalysisStatus: "
        f"{proposal_non_pending & analysis_str_values}"
    )


# ---------------------------------------------------------------------------
# CreditAnalysis construction
# ---------------------------------------------------------------------------

def _valid_analysis(**overrides) -> CreditAnalysis:
    defaults = {"proposal_id": uuid4()}
    defaults.update(overrides)
    return CreditAnalysis(**defaults)


def test_credit_analysis_default_construction():
    proposal_id = uuid4()
    analysis = CreditAnalysis(proposal_id=proposal_id)

    assert isinstance(analysis.analysis_id, UUID)
    assert analysis.proposal_id == proposal_id
    assert analysis.status == AnalysisStatus.PENDING
    assert isinstance(analysis.created_at, datetime)
    assert isinstance(analysis.updated_at, datetime)


def test_credit_analysis_created_at_is_timezone_aware():
    analysis = _valid_analysis()
    assert analysis.created_at.tzinfo is not None
    assert analysis.updated_at.tzinfo is not None


def test_credit_analysis_auto_generates_unique_ids():
    a1 = _valid_analysis()
    a2 = _valid_analysis()
    assert a1.analysis_id != a2.analysis_id


def test_credit_analysis_explicit_analysis_id():
    fixed_id = uuid4()
    analysis = CreditAnalysis(proposal_id=uuid4(), analysis_id=fixed_id)
    assert analysis.analysis_id == fixed_id


def test_credit_analysis_explicit_status():
    analysis = CreditAnalysis(proposal_id=uuid4(), status=AnalysisStatus.PROCESSING)
    assert analysis.status == AnalysisStatus.PROCESSING


def test_credit_analysis_all_status_values_accepted():
    for status in AnalysisStatus:
        analysis = CreditAnalysis(proposal_id=uuid4(), status=status)
        assert analysis.status == status


def test_credit_analysis_missing_proposal_id_raises():
    with pytest.raises(ValidationError) as exc_info:
        CreditAnalysis()
    assert "proposal_id" in str(exc_info.value)


def test_credit_analysis_is_frozen():
    analysis = _valid_analysis()
    with pytest.raises(ValidationError):
        analysis.status = AnalysisStatus.COMPLETED  # type: ignore[misc]


def test_credit_analysis_invalid_proposal_id_raises():
    with pytest.raises(ValidationError):
        CreditAnalysis(proposal_id="not-a-uuid")


# ---------------------------------------------------------------------------
# OutboxEvent construction
# ---------------------------------------------------------------------------

def _valid_outbox(**overrides) -> OutboxEvent:
    defaults = {
        "analysis_id": uuid4(),
        "proposal_id": uuid4(),
        "correlation_id": uuid4(),
    }
    defaults.update(overrides)
    return OutboxEvent(**defaults)


def test_outbox_event_default_construction():
    analysis_id = uuid4()
    proposal_id = uuid4()
    correlation_id = uuid4()

    event = OutboxEvent(
        analysis_id=analysis_id,
        proposal_id=proposal_id,
        correlation_id=correlation_id,
    )

    assert isinstance(event.event_id, UUID)
    assert event.analysis_id == analysis_id
    assert event.proposal_id == proposal_id
    assert event.correlation_id == correlation_id
    assert event.status == OutboxEventStatus.PENDING
    assert isinstance(event.created_at, datetime)
    assert event.published_at is None
    assert event.locked_until is None
    assert event.retry_count == 0
    assert event.max_retries == 3
    assert event.last_error is None


def test_outbox_event_created_at_is_timezone_aware():
    event = _valid_outbox()
    assert event.created_at.tzinfo is not None


def test_outbox_event_auto_generates_unique_ids():
    e1 = _valid_outbox()
    e2 = _valid_outbox()
    assert e1.event_id != e2.event_id


def test_outbox_event_explicit_event_id():
    fixed_id = uuid4()
    event = _valid_outbox(event_id=fixed_id)
    assert event.event_id == fixed_id


def test_outbox_event_explicit_status():
    event = _valid_outbox(status=OutboxEventStatus.PUBLISHED)
    assert event.status == OutboxEventStatus.PUBLISHED


def test_outbox_event_all_status_values_accepted():
    for status in OutboxEventStatus:
        event = _valid_outbox(status=status)
        assert event.status == status


def test_outbox_event_missing_analysis_id_raises():
    with pytest.raises(ValidationError) as exc_info:
        OutboxEvent(proposal_id=uuid4(), correlation_id=uuid4())
    assert "analysis_id" in str(exc_info.value)


def test_outbox_event_missing_proposal_id_raises():
    with pytest.raises(ValidationError) as exc_info:
        OutboxEvent(analysis_id=uuid4(), correlation_id=uuid4())
    assert "proposal_id" in str(exc_info.value)


def test_outbox_event_missing_correlation_id_raises():
    with pytest.raises(ValidationError) as exc_info:
        OutboxEvent(analysis_id=uuid4(), proposal_id=uuid4())
    assert "correlation_id" in str(exc_info.value)


def test_outbox_event_negative_retry_count_raises():
    with pytest.raises(ValidationError):
        _valid_outbox(retry_count=-1)


def test_outbox_event_zero_max_retries_raises():
    with pytest.raises(ValidationError):
        _valid_outbox(max_retries=0)


def test_outbox_event_retry_count_zero_is_valid():
    event = _valid_outbox(retry_count=0)
    assert event.retry_count == 0


def test_outbox_event_max_retries_one_is_valid():
    event = _valid_outbox(max_retries=1)
    assert event.max_retries == 1


def test_outbox_event_optional_fields_can_be_set():
    now = datetime.now(timezone.utc)
    event = _valid_outbox(
        published_at=now,
        locked_until=now,
        last_error="sqs timeout",
        retry_count=2,
    )
    assert event.published_at == now
    assert event.locked_until == now
    assert event.last_error == "sqs timeout"
    assert event.retry_count == 2


def test_outbox_event_is_frozen():
    event = _valid_outbox()
    with pytest.raises(ValidationError):
        event.status = OutboxEventStatus.PUBLISHED  # type: ignore[misc]


def test_outbox_event_invalid_analysis_id_raises():
    with pytest.raises(ValidationError):
        OutboxEvent(analysis_id="bad", proposal_id=uuid4(), correlation_id=uuid4())
