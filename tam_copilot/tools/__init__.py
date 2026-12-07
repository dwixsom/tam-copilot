"""Domain tools for Cloud TAM account triage, capacity checks, and gated customer actions."""

from tam_copilot.tools.account_tools import (
    check_slo_burn_rate,
    escalate_support_case,
    get_account_health_summary,
    inspect_quota_headroom,
    list_open_support_cases,
    request_quota_increase,
    send_customer_advisory,
)

__all__ = [
    "check_slo_burn_rate",
    "escalate_support_case",
    "get_account_health_summary",
    "inspect_quota_headroom",
    "list_open_support_cases",
    "request_quota_increase",
    "send_customer_advisory",
]
