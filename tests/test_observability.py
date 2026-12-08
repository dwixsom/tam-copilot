"""Unit tests for PII redaction, structured JSON logging, and intent/outcome telemetry."""

from __future__ import annotations

import asyncio
import json
import logging
from types import SimpleNamespace

from tam_copilot.observability.logging_setup import (
    PiiRedactionFilter,
    StructuredJsonFormatter,
)
from tam_copilot.observability.pii import PiiRedactor
from tam_copilot.observability.telemetry_plugin import TelemetryAuditPlugin


def test_pii_redactor_scrubs_emails_phones_ssns_cards_and_nested_dicts() -> None:
    redactor = PiiRedactor()
    sample = (
        "Escalate for platform-lead@customer1.example.com, phone 415-555-0199, "
        "SSN 123-45-6789, billing 01AB23-45CD67-89EF01."
    )
    scrubbed = redactor.redact_text(sample)

    assert "customer1.example.com" not in scrubbed
    assert "415-555-0199" not in scrubbed
    assert "123-45-6789" not in scrubbed
    assert "01AB23-45CD67-89EF01" not in scrubbed
    assert "[REDACTED_EMAIL]" in scrubbed
    assert "[REDACTED_PHONE]" in scrubbed
    assert "[REDACTED_SSN]" in scrubbed
    assert "[REDACTED_BILLING_ID]" in scrubbed

    nested = redactor.scrub_value({"owner": "cto@customer2.example.com", "tags": ["P1"]})
    assert nested["owner"] == "[REDACTED_EMAIL]"
    assert nested["tags"] == ["P1"]


def test_structured_json_formatter_emits_valid_redacted_json() -> None:
    redactor = PiiRedactor()
    formatter = StructuredJsonFormatter(redactor=redactor)
    log_filter = PiiRedactionFilter(redactor=redactor)

    record = logging.LogRecord(
        name="tam_copilot.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=42,
        msg="Notified vp-infra@customer1.example.com",
        args=(),
        exc_info=None,
    )
    record.account_id = "acct-customer-1"
    record.contact = "vp-infra@customer1.example.com"
    assert log_filter.filter(record) is True

    parsed = json.loads(formatter.format(record))
    assert parsed["severity"] == "INFO"
    assert parsed["account_id"] == "acct-customer-1"
    assert parsed["contact"] == "[REDACTED_EMAIL]"
    assert "customer1.example.com" not in parsed["message"]


def test_telemetry_plugin_correlates_intent_and_outcome_with_latency() -> None:
    redactor = PiiRedactor()
    captured: list[dict[str, object]] = []

    class CaptureHandler(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            formatter = StructuredJsonFormatter(redactor=redactor)
            captured.append(json.loads(formatter.format(record)))

    target_logger = logging.getLogger("tam_copilot.observability.telemetry_plugin")
    handler = CaptureHandler()
    target_logger.addHandler(handler)
    target_logger.setLevel(logging.INFO)

    try:
        plugin = TelemetryAuditPlugin(redactor=redactor)
        tool = SimpleNamespace(name="send_customer_advisory")
        tool_ctx = SimpleNamespace(
            invocation_id="inv-42",
            function_call_id="fc-1",
            session=SimpleNamespace(id="sess-9"),
        )

        async def _run() -> None:
            await plugin.before_tool_callback(
                tool=tool,
                tool_args={
                    "account_id": "acct-customer-1",
                    "body": "Contact platform-lead@customer1.example.com",
                },
                tool_context=tool_ctx,
            )
            await plugin.after_tool_callback(
                tool=tool,
                tool_args={},
                tool_context=tool_ctx,
                result={"status": "ok"},
            )

        asyncio.run(_run())
    finally:
        target_logger.removeHandler(handler)

    assert len(captured) == 2
    intent_log, outcome_log = captured
    assert intent_log["event"] == "tool_intent"
    assert outcome_log["event"] == "tool_outcome"
    assert intent_log["call_id"] == outcome_log["call_id"]
    assert outcome_log["outcome_status"] == "ok"
    assert float(outcome_log["latency_ms"]) >= 0.0
    assert "customer1.example.com" not in json.dumps(intent_log)
