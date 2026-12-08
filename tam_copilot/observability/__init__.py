"""Structured logging, OpenTelemetry tracing, and PII redaction for TAM Copilot."""

from tam_copilot.observability.logging_setup import (
    PiiRedactionFilter,
    StructuredJsonFormatter,
    configure_logging,
)
from tam_copilot.observability.pii import PiiRedactor
from tam_copilot.observability.telemetry_plugin import TelemetryAuditPlugin
from tam_copilot.observability.tracing import configure_tracing, get_tracer

__all__ = [
    "PiiRedactionFilter",
    "PiiRedactor",
    "StructuredJsonFormatter",
    "TelemetryAuditPlugin",
    "configure_logging",
    "configure_tracing",
    "get_tracer",
]
