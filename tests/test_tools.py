"""Unit tests for typed TAM tools and guided error handling."""

from __future__ import annotations

from types import SimpleNamespace

from tam_copilot.tools.account_tools import (
    check_slo_burn_rate,
    escalate_support_case,
    get_account_health_summary,
    inspect_quota_headroom,
    list_open_support_cases,
    request_quota_increase,
    send_customer_advisory,
)


def test_account_health_summary_happy_path_and_state_write() -> None:
    ctx = SimpleNamespace(state={})
    result = get_account_health_summary("acct-customer-2", tool_context=ctx)

    assert result["status"] == "ok"
    summary = result["summary"]
    assert summary["customer_name"] == "Customer 2"
    assert summary["overall_health"] == "red"
    assert summary["p1_p2_case_count"] == 2
    assert ctx.state["active_account_id"] == "acct-customer-2"


def test_account_health_summary_guided_error_on_unknown_account() -> None:
    result = get_account_health_summary("acct-unknown-99")

    assert result["status"] == "error"
    assert result["error_code"] == "ACCOUNT_NOT_FOUND"
    assert "acct-customer-1" in result["error_message"]


def test_list_open_support_cases_filters_by_severity() -> None:
    all_cases = list_open_support_cases("acct-customer-1", min_severity="P4")
    p2_only = list_open_support_cases("acct-customer-1", min_severity="P2")

    assert all_cases["status"] == "ok"
    assert all_cases["total_cases"] == 2
    assert p2_only["total_cases"] == 1
    assert p2_only["cases"][0]["case_id"] == "CASE-4102"


def test_check_slo_burn_rate_unknown_service_suggests_valid_services() -> None:
    result = check_slo_burn_rate("acct-customer-1", service_name="billing-api")

    assert result["status"] == "error"
    assert result["error_code"] == "SERVICE_NOT_FOUND"
    assert "dispatch-routing-api" in result["error_message"]


def test_inspect_quota_headroom_threshold_validation() -> None:
    bad = inspect_quota_headroom("acct-customer-2", min_utilization_pct=150.0)
    assert bad["status"] == "error"
    assert bad["error_code"] == "INVALID_THRESHOLD"

    hot = inspect_quota_headroom("acct-customer-2", min_utilization_pct=90.0)
    assert hot["status"] == "ok"
    assert len(hot["quotas"]) == 1
    assert hot["quotas"][0]["utilization_pct"] == 93.0


def test_escalate_support_case_rejects_bad_format_with_hint() -> None:
    bad = escalate_support_case(
        case_id="4102",
        target_severity="P1",
        justification="Peak traffic impact across regional dispatch.",
    )
    assert bad["status"] == "error"
    assert bad["error_code"] == "VALIDATION_ERROR"
    assert "CASE-XXXX" in bad["error_message"]


def test_request_quota_increase_enforces_higher_limit() -> None:
    too_low = request_quota_increase(
        account_id="acct-customer-1",
        quota_metric="gke.googleapis.com/regional_pod_ip_ranges",
        region="us-central1",
        requested_limit=50,
        business_justification="Need extra pod IP headroom ahead of Q1 traffic peak.",
    )
    assert too_low["status"] == "error"
    assert too_low["error_code"] == "LIMIT_NOT_HIGHER"

    valid = request_quota_increase(
        account_id="acct-customer-1",
        quota_metric="gke.googleapis.com/regional_pod_ip_ranges",
        region="us-central1",
        requested_limit=80,
        business_justification="Need extra pod IP headroom ahead of Q1 traffic peak.",
    )
    assert valid["status"] == "ok"
    assert valid["quota_request"]["increase_pct"] == 60.0


def test_send_customer_advisory_validates_and_dispatches() -> None:
    result = send_customer_advisory(
        account_id="acct-customer-1",
        audience="executive",
        subject="Proactive GKE Capacity & SLO Update",
        body="We observed pod IP utilization reaching 88% in us-central1 and recommend expanding the subnet range before peak volume.",
    )
    assert result["status"] == "ok"
    assert result["advisory"]["recipient_count"] == 1
