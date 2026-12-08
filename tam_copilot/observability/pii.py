"""Active PII and secret redaction via Cloud DLP (SDP) with deterministic regex fallback."""

from __future__ import annotations

import logging
import re
from typing import Any

from tam_copilot.config import Settings

logger = logging.getLogger(__name__)

_PII_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "[REDACTED_EMAIL]",
        re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    ),
    (
        "[REDACTED_SSN]",
        re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
    ),
    (
        "[REDACTED_CARD]",
        re.compile(r"\b(?:\d[ -]*?){13,16}\b"),
    ),
    (
        "[REDACTED_PHONE]",
        re.compile(r"(?<!\w)(?:\+?1[-.\s]?)?(?:\(\d{3}\)|\d{3})[-.\s]\d{3}[-.\s]\d{4}\b"),
    ),
    (
        "[REDACTED_TOKEN]",
        re.compile(
            r"\b(?:AIza[0-9A-Za-z\-_]{35}|gh[pousr]_[A-Za-z0-9]{20,}|Bearer\s+[A-Za-z0-9._\-]{16,})\b"
        ),
    ),
    (
        "[REDACTED_BILLING_ID]",
        re.compile(r"\b[0-9A-F]{6}-[0-9A-F]{6}-[0-9A-F]{6}\b"),
    ),
)

_DLP_INFO_TYPES: tuple[str, ...] = (
    "EMAIL_ADDRESS",
    "PHONE_NUMBER",
    "US_SOCIAL_SECURITY_NUMBER",
    "CREDIT_CARD_NUMBER",
)


class PiiRedactor:
    """Scrubs sensitive customer PII before logging, LLM submission, or memory persistence."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._project_id = settings.project_id if settings else ""
        self._dlp_enabled = bool(settings and settings.gcp_dlp_enabled and self._project_id)
        self._dlp_client: Any | None = None

    def _get_dlp_client(self) -> Any | None:
        if not self._dlp_enabled:
            return None
        if self._dlp_client is None:
            try:
                from google.cloud import dlp_v2

                self._dlp_client = dlp_v2.DlpServiceClient()
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "Cloud DLP unavailable; continuing with local regex redaction",
                    extra={"event": "dlp_init_fallback", "error_type": type(exc).__name__},
                )
                self._dlp_enabled = False
                return None
        return self._dlp_client

    def _deidentify_with_dlp(self, text: str) -> str:
        client = self._get_dlp_client()
        if client is None:
            return text
        try:
            parent = f"projects/{self._project_id}/locations/global"
            inspect_config = {
                "info_types": [{"name": name} for name in _DLP_INFO_TYPES],
            }
            deidentify_config = {
                "info_type_transformations": {
                    "transformations": [
                        {
                            "primitive_transformation": {
                                "replace_with_info_type_config": {}
                            }
                        }
                    ]
                }
            }
            response = client.deidentify_content(
                request={
                    "parent": parent,
                    "deidentify_config": deidentify_config,
                    "inspect_config": inspect_config,
                    "item": {"value": text},
                }
            )
            return response.item.value
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "Cloud DLP deidentify_content failed; applying local redaction",
                extra={"event": "dlp_deidentify_fallback", "error_type": type(exc).__name__},
            )
            return text

    def redact_text(self, text: str) -> str:
        """Redacts PII and secret-like tokens from a string."""
        if not text:
            return text
        cleaned = self._deidentify_with_dlp(text) if self._dlp_enabled else text
        for replacement, pattern in _PII_PATTERNS:
            cleaned = pattern.sub(replacement, cleaned)
        return cleaned

    def scrub_value(self, value: Any) -> Any:
        """Recursively redacts PII inside strings, dicts, lists, and tuples."""
        if isinstance(value, str):
            return self.redact_text(value)
        if isinstance(value, dict):
            return {k: self.scrub_value(v) for k, v in value.items()}
        if isinstance(value, list):
            return [self.scrub_value(item) for item in value]
        if isinstance(value, tuple):
            return tuple(self.scrub_value(item) for item in value)
        return value
