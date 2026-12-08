"""OpenTelemetry distributed tracing setup with Cloud Trace export."""

from __future__ import annotations

from contextlib import nullcontext
import logging
from typing import Any

from tam_copilot.config import Settings

logger = logging.getLogger(__name__)
_TRACING_CONFIGURED = False


class _NoOpSpan:
    """Fallback span when OpenTelemetry packages are not installed locally."""

    def set_attribute(self, key: str, value: Any) -> None:
        _ = (key, value)

    def record_exception(self, exc: BaseException) -> None:
        _ = exc

    def end(self) -> None:
        return None


class _NoOpTracer:
    """Fallback tracer returning no-op spans in minimal local test environments."""

    def start_span(self, name: str, **kwargs: Any) -> _NoOpSpan:
        _ = (name, kwargs)
        return _NoOpSpan()

    def start_as_current_span(self, name: str, **kwargs: Any) -> Any:
        _ = (name, kwargs)
        return nullcontext(_NoOpSpan())


def configure_tracing(settings: Settings) -> Any:
    """Configures OpenTelemetry TracerProvider and optional CloudTraceSpanExporter."""
    global _TRACING_CONFIGURED
    try:
        from opentelemetry import trace
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
    except ImportError:
        return _NoOpTracer()

    if not _TRACING_CONFIGURED:
        provider = TracerProvider(
            resource=Resource.create({"service.name": settings.app_name})
        )
        if settings.enable_cloud_trace and settings.project_id:
            try:
                from opentelemetry.exporter.cloud_trace import CloudTraceSpanExporter

                exporter = CloudTraceSpanExporter(project_id=settings.project_id)
                provider.add_span_processor(BatchSpanProcessor(exporter))
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "CloudTraceSpanExporter unavailable; continuing with local OTel spans",
                    extra={"event": "cloud_trace_fallback", "error_type": type(exc).__name__},
                )
        trace.set_tracer_provider(provider)
        _TRACING_CONFIGURED = True

    return trace.get_tracer(settings.app_name)


def get_tracer(service_name: str = "tam_copilot") -> Any:
    """Returns the active OpenTelemetry tracer or a safe no-op tracer."""
    try:
        from opentelemetry import trace

        return trace.get_tracer(service_name)
    except ImportError:
        return _NoOpTracer()
