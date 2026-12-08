"""ADK plugin capturing correlated tool intent, outcome, latency, and OTel spans."""

from __future__ import annotations

import logging
import time
from typing import Any
import uuid

from tam_copilot.observability.pii import PiiRedactor
from tam_copilot.observability.tracing import get_tracer

try:
    from google.adk.plugins.base_plugin import BasePlugin
except ImportError:  # pragma: no cover - allows stdlib-only unit testing
    class BasePlugin:  # type: ignore[no-redef]
        def __init__(self, name: str) -> None:
            self.name = name

logger = logging.getLogger(__name__)


class TelemetryAuditPlugin(BasePlugin):
    """Logs scrubbed tool intent before execution and correlated outcome/latency after."""

    def __init__(
        self,
        redactor: PiiRedactor,
        tracer: Any | None = None,
        name: str = "tam_telemetry_audit",
    ) -> None:
        super().__init__(name=name)
        self._redactor = redactor
        self._tracer = tracer or get_tracer("tam_copilot")
        self._inflight: dict[str, tuple[str, float, Any]] = {}

    @staticmethod
    def _tracking_key(tool_name: str, tool_context: Any) -> str:
        invocation_id = getattr(tool_context, "invocation_id", None) or "local"
        fn_call_id = getattr(tool_context, "function_call_id", None) or ""
        return f"{invocation_id}:{tool_name}:{fn_call_id}"

    async def before_tool_callback(
        self,
        *,
        tool: Any,
        tool_args: dict[str, Any],
        tool_context: Any,
    ) -> dict[str, Any] | None:
        """Captures planned tool intent and opens a distributed trace span before execution."""
        tool_name = getattr(tool, "name", str(tool))
        call_id = uuid.uuid4().hex[:12]
        start_ts = time.perf_counter()
        session = getattr(tool_context, "session", None)
        session_id = getattr(session, "id", "unknown")
        invocation_id = getattr(tool_context, "invocation_id", "unknown")

        span = self._tracer.start_span(f"tam_copilot.tool.{tool_name}")
        span.set_attribute("tam.call_id", call_id)
        span.set_attribute("tam.tool_name", tool_name)
        span.set_attribute("tam.session_id", str(session_id))
        if isinstance(tool_args.get("account_id"), str):
            span.set_attribute("tam.account_id", tool_args["account_id"])

        key = self._tracking_key(tool_name, tool_context)
        self._inflight[key] = (call_id, start_ts, span)

        logger.info(
            "Tool call intent recorded before execution",
            extra={
                "event": "tool_intent",
                "call_id": call_id,
                "invocation_id": invocation_id,
                "session_id": session_id,
                "tool_name": tool_name,
                "planned_args": self._redactor.scrub_value(tool_args),
            },
        )
        return None

    async def after_tool_callback(
        self,
        *,
        tool: Any,
        tool_args: dict[str, Any],
        tool_context: Any,
        result: dict[str, Any],
    ) -> dict[str, Any] | None:
        """Captures correlated tool outcome and elapsed latency after execution."""
        _ = tool_args
        tool_name = getattr(tool, "name", str(tool))
        key = self._tracking_key(tool_name, tool_context)
        call_id, start_ts, span = self._inflight.pop(
            key, (uuid.uuid4().hex[:12], time.perf_counter(), None)
        )
        latency_ms = round((time.perf_counter() - start_ts) * 1000.0, 2)
        outcome_status = (
            result.get("status", "ok") if isinstance(result, dict) else "ok"
        )
        error_code = result.get("error_code") if isinstance(result, dict) else None
        session = getattr(tool_context, "session", None)
        session_id = getattr(session, "id", "unknown")
        invocation_id = getattr(tool_context, "invocation_id", "unknown")

        if span is not None:
            span.set_attribute("tam.outcome_status", str(outcome_status))
            span.set_attribute("tam.latency_ms", latency_ms)
            if error_code:
                span.set_attribute("tam.error_code", str(error_code))
            span.end()

        logger.info(
            "Tool call outcome recorded after execution",
            extra={
                "event": "tool_outcome",
                "call_id": call_id,
                "invocation_id": invocation_id,
                "session_id": session_id,
                "tool_name": tool_name,
                "outcome_status": outcome_status,
                "error_code": error_code,
                "latency_ms": latency_ms,
            },
        )
        return None

    async def on_tool_error_callback(
        self,
        *,
        tool: Any,
        tool_args: dict[str, Any],
        tool_context: Any,
        error: Exception,
    ) -> dict[str, Any] | None:
        """Closes span and logs correlated failure outcome when a tool raises an exception."""
        _ = tool_args
        tool_name = getattr(tool, "name", str(tool))
        key = self._tracking_key(tool_name, tool_context)
        call_id, start_ts, span = self._inflight.pop(
            key, (uuid.uuid4().hex[:12], time.perf_counter(), None)
        )
        latency_ms = round((time.perf_counter() - start_ts) * 1000.0, 2)
        if span is not None:
            span.set_attribute("tam.outcome_status", "exception")
            span.set_attribute("tam.latency_ms", latency_ms)
            span.record_exception(error)
            span.end()

        logger.error(
            "Tool call failed with unhandled exception",
            extra={
                "event": "tool_outcome",
                "call_id": call_id,
                "tool_name": tool_name,
                "outcome_status": "exception",
                "error_type": type(error).__name__,
                "latency_ms": latency_ms,
            },
        )
        return None
