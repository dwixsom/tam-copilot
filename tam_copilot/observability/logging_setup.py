"""Structured JSON logging with built-in PII redaction and Cloud Logging integration."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
import sys
from typing import Any

from tam_copilot.config import Settings
from tam_copilot.observability.pii import PiiRedactor

_STANDARD_RECORD_FIELDS = frozenset(
    logging.LogRecord("", 0, "", 0, "", (), None).__dict__.keys()
)


class PiiRedactionFilter(logging.Filter):
    """Logging filter that scrubs PII from log messages and extra structured fields."""

    def __init__(self, redactor: PiiRedactor) -> None:
        super().__init__()
        self._redactor = redactor

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = self._redactor.redact_text(record.msg)
        if record.args:
            if isinstance(record.args, dict):
                record.args = self._redactor.scrub_value(record.args)
            elif isinstance(record.args, tuple):
                record.args = tuple(self._redactor.scrub_value(arg) for arg in record.args)
        for key, value in list(record.__dict__.items()):
            if key not in _STANDARD_RECORD_FIELDS:
                record.__dict__[key] = self._redactor.scrub_value(value)
        return True


class StructuredJsonFormatter(logging.Formatter):
    """Formats Python log records as single-line JSON compatible with Cloud Logging."""

    def __init__(self, redactor: PiiRedactor | None = None) -> None:
        super().__init__()
        self._redactor = redactor

    def format(self, record: logging.LogRecord) -> str:
        message = record.getMessage()
        if self._redactor is not None:
            message = self._redactor.redact_text(message)

        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
            "severity": record.levelname,
            "logger": record.name,
            "message": message,
        }
        for key, value in record.__dict__.items():
            if key in _STANDARD_RECORD_FIELDS or key.startswith("_"):
                continue
            payload[key] = (
                self._redactor.scrub_value(value) if self._redactor is not None else value
            )
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def configure_logging(
    settings: Settings,
    redactor: PiiRedactor,
    level: int = logging.INFO,
) -> logging.Logger:
    """Configures JSON structured logging (and optional Cloud Logging) for TAM Copilot."""
    pkg_logger = logging.getLogger("tam_copilot")
    pkg_logger.setLevel(level)

    if settings.enable_cloud_logging and settings.project_id:
        try:
            import google.cloud.logging as cloud_logging

            client = cloud_logging.Client(project=settings.project_id)
            client.setup_logging(log_level=level)
        except Exception as exc:  # noqa: BLE001
            pkg_logger.warning(
                "Cloud Logging setup failed; using JSON stdout handler",
                extra={"event": "cloud_logging_fallback", "error_type": type(exc).__name__},
            )

    if not any(isinstance(h, logging.StreamHandler) for h in pkg_logger.handlers):
        handler = logging.StreamHandler(stream=sys.stdout)
        handler.setFormatter(StructuredJsonFormatter(redactor=redactor))
        handler.addFilter(PiiRedactionFilter(redactor=redactor))
        pkg_logger.addHandler(handler)
        pkg_logger.propagate = False

    return pkg_logger
