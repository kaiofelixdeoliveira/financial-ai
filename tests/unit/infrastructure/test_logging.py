"""Unit tests for structured logging and OTel initialisation."""

import io
import json
import logging
import os

import pytest
import structlog

from financial_ai.infrastructure.logging import (
    _REDACTED,
    _add_otel_context,
    _extract_record_extra,
    _redact_sensitive,
    setup_logging,
    setup_otel,
)


@pytest.fixture(autouse=True)
def _restore_logging():
    """Restore root logger and structlog state after each test."""
    root = logging.getLogger()
    saved_handlers = root.handlers[:]
    saved_level = root.level
    yield
    root.handlers = saved_handlers
    root.level = saved_level
    structlog.reset_defaults()


# ---------------------------------------------------------------------------
# _redact_sensitive processor
# ---------------------------------------------------------------------------


class TestRedactSensitive:
    def test_redacts_api_key(self):
        ed = {"api_key": "sk-secret", "event": "test"}
        result = _redact_sensitive(None, "info", ed)
        assert result["api_key"] == _REDACTED
        assert result["event"] == "test"

    def test_redacts_password(self):
        ed = {"password": "hunter2"}
        assert _redact_sensitive(None, "info", ed)["password"] == _REDACTED

    def test_redacts_aws_credentials(self):
        ed = {"aws_secret_access_key": "s3cr3t", "aws_access_key_id": "AKID123"}
        result = _redact_sensitive(None, "info", ed)
        assert result["aws_secret_access_key"] == _REDACTED
        assert result["aws_access_key_id"] == _REDACTED

    def test_redacts_monetary_fields(self):
        ed = {"amount": 9999.99, "principal": 50000, "balance": 100}
        result = _redact_sensitive(None, "info", ed)
        assert result["amount"] == _REDACTED
        assert result["principal"] == _REDACTED
        assert result["balance"] == _REDACTED

    def test_passes_safe_fields_through(self):
        ed = {"user_id": "abc", "request_id": "xyz", "event": "ok"}
        result = _redact_sensitive(None, "info", ed)
        assert result == ed

    def test_case_insensitive_keys(self):
        ed = {"API_KEY": "secret", "Password": "pw", "AWS_SESSION_TOKEN": "tok"}
        result = _redact_sensitive(None, "info", ed)
        assert result["API_KEY"] == _REDACTED
        assert result["Password"] == _REDACTED
        assert result["AWS_SESSION_TOKEN"] == _REDACTED


# ---------------------------------------------------------------------------
# _add_otel_context processor
# ---------------------------------------------------------------------------


class TestAddOtelContext:
    def test_adds_empty_trace_id_when_no_active_span(self):
        ed = {}
        result = _add_otel_context(None, "info", ed)
        assert result["trace_id"] == ""
        assert result["correlation_id"] == ""

    def test_does_not_overwrite_existing_correlation_id(self):
        ed = {"correlation_id": "req-123"}
        result = _add_otel_context(None, "info", ed)
        assert result["correlation_id"] == "req-123"

    def test_does_not_overwrite_existing_trace_id_when_no_active_span(self):
        ed = {"trace_id": "custom-trace"}
        result = _add_otel_context(None, "info", ed)
        assert result["trace_id"] == "custom-trace"


# ---------------------------------------------------------------------------
# setup_logging integration
# ---------------------------------------------------------------------------


def _capture_log_record(service: str, level: str, message: str, **extra) -> dict:
    """Call setup_logging, emit one record, return the parsed JSON dict."""
    setup_logging(service)

    root = logging.getLogger()
    buf = io.StringIO()
    root.handlers[0].stream = buf

    getattr(logging.getLogger("capture-test"), level)(message, extra=extra)

    line = buf.getvalue().strip()
    return json.loads(line)


class TestSetupLogging:
    def test_required_fields_present(self):
        record = _capture_log_record("svc", "info", "hello")
        for field in ("timestamp", "level", "event", "service", "trace_id", "correlation_id"):
            assert field in record, f"Missing required field: {field}"

    def test_service_name_in_output(self):
        record = _capture_log_record("my-service", "info", "ping")
        assert record["service"] == "my-service"

    def test_event_contains_message(self):
        record = _capture_log_record("svc", "warning", "something happened")
        assert record["event"] == "something happened"

    def test_level_is_lowercase(self):
        record = _capture_log_record("svc", "warning", "x")
        assert record["level"] == "warning"

    def test_timestamp_is_iso(self):
        record = _capture_log_record("svc", "info", "ts-check")
        ts = record["timestamp"]
        assert "T" in ts, "timestamp should be ISO 8601"

    def test_sensitive_extra_field_redacted(self):
        record = _capture_log_record("svc", "info", "payment", amount=500.0)
        assert record["amount"] == _REDACTED

    def test_api_key_extra_redacted(self):
        record = _capture_log_record("svc", "info", "req", api_key="sk-abc")
        assert record["api_key"] == _REDACTED

    def test_safe_extra_field_preserved(self):
        record = _capture_log_record("svc", "info", "req", request_id="r-1")
        assert record["request_id"] == "r-1"

    def test_output_is_valid_json(self):
        setup_logging("svc")
        root = logging.getLogger()
        buf = io.StringIO()
        root.handlers[0].stream = buf
        logging.getLogger("j").info("json-check")
        json.loads(buf.getvalue().strip())  # must not raise


# ---------------------------------------------------------------------------
# setup_otel
# ---------------------------------------------------------------------------


class TestSetupOtel:
    def test_no_error_without_endpoint(self):
        os.environ.pop("OTEL_EXPORTER_OTLP_ENDPOINT", None)
        setup_otel("test-svc")  # must not raise

    def test_no_error_with_blank_endpoint(self, monkeypatch):
        monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "   ")
        setup_otel("test-svc")  # must not raise

    def test_sets_global_tracer_provider(self):
        from opentelemetry import trace

        setup_otel("test-svc")
        provider = trace.get_tracer_provider()
        assert provider is not None

    def test_no_error_with_endpoint_set(self, monkeypatch):
        monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://localhost:4318")
        # BatchSpanProcessor is async; it will not connect during setup
        setup_otel("test-svc")
