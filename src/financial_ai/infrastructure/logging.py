"""Structured JSON logging and OpenTelemetry SDK initialisation."""

import logging
import os
from typing import Any

import structlog
from opentelemetry import trace

_REDACTED = "REDACTED"

# Keys whose values must never appear in logs.
# Standard LogRecord attribute names — never promoted as extra fields.
_STDLIB_RECORD_ATTRS = frozenset(
    {
        "args",
        "asctime",
        "created",
        "exc_info",
        "exc_text",
        "filename",
        "funcName",
        "levelname",
        "levelno",
        "lineno",
        "message",
        "module",
        "msecs",
        "msg",
        "name",
        "pathname",
        "process",
        "processName",
        "relativeCreated",
        "stack_info",
        "taskName",
        "thread",
        "threadName",
        # structlog internals
        "_record",
        "_from_structlog",
    }
)

_SENSITIVE_KEYS = frozenset(
    {
        "api_key",
        "apikey",
        "x_api_key",
        "password",
        "db_password",
        "database_url",
        "db_url",
        "aws_secret_access_key",
        "aws_access_key_id",
        "aws_session_token",
        "secret",
        "token",
        "authorization",
        # monetary primitives — redacted at the infrastructure level
        "amount",
        "principal",
        "interest_rate",
        "balance",
    }
)


def _extract_record_extra(_logger: Any, _method: str, event_dict: dict) -> dict:
    """Promote non-standard LogRecord attributes into the structlog event dict."""
    record = event_dict.get("_record")
    if record is not None:
        for key, value in record.__dict__.items():
            if key not in _STDLIB_RECORD_ATTRS and not key.startswith("_"):
                event_dict.setdefault(key, value)
    return event_dict


def _redact_sensitive(_logger: Any, _method: str, event_dict: dict) -> dict:
    for key in list(event_dict):
        if key.lower() in _SENSITIVE_KEYS:
            event_dict[key] = _REDACTED
    return event_dict


def _add_otel_context(_logger: Any, _method: str, event_dict: dict) -> dict:
    span = trace.get_current_span()
    ctx = span.get_span_context()
    if ctx.is_valid:
        event_dict["trace_id"] = format(ctx.trace_id, "032x")
    else:
        event_dict.setdefault("trace_id", "")
    event_dict.setdefault("correlation_id", "")
    return event_dict


def setup_logging(service_name: str) -> None:
    """Configure structlog JSON processor chain for *service_name*.

    Every log record emitted after this call contains:
    ``timestamp``, ``level``, ``event``, ``service``, ``trace_id``,
    ``correlation_id``.  Sensitive field values are replaced with
    ``"REDACTED"``.
    """

    def _add_service(_logger: Any, _method: str, event_dict: dict) -> dict:
        event_dict["service"] = service_name
        return event_dict

    shared_processors: list = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.processors.TimeStamper(fmt="iso"),
        _add_service,
        _add_otel_context,
        _extract_record_extra,
        _redact_sensitive,
        structlog.processors.StackInfoRenderer(),
        structlog.processors.UnicodeDecoder(),
    ]

    structlog.configure(
        processors=shared_processors
        + [structlog.stdlib.ProcessorFormatter.wrap_for_formatter],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )

    formatter = structlog.stdlib.ProcessorFormatter(
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            structlog.processors.JSONRenderer(),
        ],
        foreign_pre_chain=shared_processors,
    )

    handler = logging.StreamHandler()
    handler.setFormatter(formatter)

    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(logging.INFO)


def setup_otel(service_name: str) -> None:
    """Initialise the OpenTelemetry SDK for *service_name*.

    When ``OTEL_EXPORTER_OTLP_ENDPOINT`` is absent the provider is installed
    with no exporters — traces are generated but silently dropped (no-op
    export).
    """
    from opentelemetry.sdk.trace import TracerProvider  # type: ignore[import]
    from opentelemetry.sdk.trace.export import BatchSpanProcessor  # type: ignore[import]
    from opentelemetry.sdk.resources import Resource  # type: ignore[import]

    resource = Resource(attributes={"service.name": service_name})
    provider = TracerProvider(resource=resource)

    endpoint = os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT", "").strip()
    if endpoint:
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import (  # type: ignore[import]
            OTLPSpanExporter,
        )

        provider.add_span_processor(
            BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint))
        )

    trace.set_tracer_provider(provider)
