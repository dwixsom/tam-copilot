"""Typed TAM tools with explicit validation and guided error recovery."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import ValidationError

from tam_copilot.config import load_settings
from tam_copilot.data.synthetic_accounts import SYNTHETIC_ACCOUNTS
from tam_copilot.services.secrets import SecretLoader
from tam_copilot.models import (
    AccountHealthSummary,
    CaseSeverity,
    CustomerAdvisoryInput,
    EscalationRequest,
    QuotaHeadroomItem,
    QuotaIncreaseRequest,
    SEVERITY_RANK,
    SloBurnReport,
    SupportCase,
    SupportTier,
)

# Runtime action ledger for synthetic write operations (isolated per process).
_ACTION_AUDIT_LOG: list[dict[str, Any]] = []


def _valid_account_ids_hint() -> str:
    return ", ".join(sorted(SYNTHETIC_ACCOUNTS.keys()))


def _find_case(case_id: str) -> tuple[str, dict[str, Any]] | None:
    for account_id, acct in SYNTHETIC_ACCOUNTS.items():
        for case in acct["cases"]:
            if case["case_id"] == case_id:
                return account_id, case
    return None


def get_account_health_summary(
    account_id: str,
    tool_context: Any | None = None,
) -> dict[str, Any]:
    """Retrieves an executive reliability and support posture summary for one customer account.

    Use this tool first when a TAM asks for an overall health check, QBR briefing prep, or
    current risk posture on a customer account.

    Args:
        account_id: Canonical synthetic customer account identifier (e.g., "acct-customer-1").
        tool_context: Optional ADK ToolContext used to persist the active account ID in session state.

    Returns:
        A dict with status="ok" and a validated AccountHealthSummary payload under "summary",
        or status="error" with error_code and actionable recovery instructions.
    """
    try:
        account = SYNTHETIC_ACCOUNTS.get(account_id.strip())
        if account is None:
            return {
                "status": "error",
                "error_code": "ACCOUNT_NOT_FOUND",
                "error_message": (
                    f"Account '{account_id}' was not found. "
                    f"Valid options are: {_valid_account_ids_hint()}. "
                    "Please ask the user which customer account they want to inspect."
                ),
            }

        open_cases = [c for c in account["cases"] if c["status"] != "resolved"]
        p1_p2_cases = [c for c in open_cases if c["severity"] in ("P1", "P2")]
        at_risk_slos = [
            s["service_name"]
            for s in account["slos"]
            if s["risk_level"] in ("at_risk", "exhausted")
        ]
        constrained_quotas = [
            f"{q['quota_metric']} ({q['region']}: {q['utilization_pct']}%)"
            for q in account["quotas"]
            if q["utilization_pct"] >= 85.0
        ]

        if any(c["severity"] == "P1" for c in open_cases) or len(at_risk_slos) >= 2:
            overall_health: Literal["green", "yellow", "red"] = "red"
        elif p1_p2_cases or at_risk_slos or constrained_quotas:
            overall_health = "yellow"
        else:
            overall_health = "green"

        summary = AccountHealthSummary(
            account_id=account["account_id"],
            customer_name=account["customer_name"],
            industry=account["industry"],
            support_tier=SupportTier(account["support_tier"]),
            primary_regions=list(account["primary_regions"]),
            open_case_count=len(open_cases),
            p1_p2_case_count=len(p1_p2_cases),
            at_risk_slos=at_risk_slos,
            constrained_quotas=constrained_quotas,
            monthly_spend_drift_pct=account["monthly_spend_drift_pct"],
            next_qbr_date=account["next_qbr_date"],
            overall_health=overall_health,
        )

        if tool_context is not None and hasattr(tool_context, "state"):
            tool_context.state["active_account_id"] = summary.account_id
            tool_context.state["active_customer_name"] = summary.customer_name

        return {"status": "ok", "summary": summary.model_dump(mode="json")}
    except Exception as exc:  # noqa: BLE001
        return {
            "status": "error",
            "error_code": "SUMMARY_FETCH_FAILED",
            "error_message": (
                f"Unable to build account health summary ({type(exc).__name__}). "
                "Please verify the account_id and try again."
            ),
        }


def list_open_support_cases(
    account_id: str,
    min_severity: Literal["P1", "P2", "P3", "P4"] = "P4",
) -> dict[str, Any]:
    """Lists open cloud support cases for a customer account filtered by minimum severity.

    Use this tool when triaging active customer incidents, checking case age, or finding
    a specific CASE-XXXX identifier before recommending an escalation.

    Args:
        account_id: Canonical customer account identifier (e.g., "acct-customer-2").
        min_severity: Inclusive severity floor from P1 (critical only) to P4 (all severities).

    Returns:
        A dict containing status="ok", account_id, total_cases, and validated SupportCase items,
        or status="error" with recovery guidance when the account or severity is invalid.
    """
    try:
        account = SYNTHETIC_ACCOUNTS.get(account_id.strip())
        if account is None:
            return {
                "status": "error",
                "error_code": "ACCOUNT_NOT_FOUND",
                "error_message": (
                    f"Account '{account_id}' does not exist. "
                    f"Valid options are: {_valid_account_ids_hint()}. "
                    "Please provide a valid account_id and retry."
                ),
            }

        try:
            threshold = SEVERITY_RANK[CaseSeverity(min_severity)]
        except ValueError:
            return {
                "status": "error",
                "error_code": "INVALID_SEVERITY",
                "error_message": (
                    f"Severity '{min_severity}' is not valid. "
                    "Valid values are: P1, P2, P3, P4. Please retry with one of those values."
                ),
            }

        matched = [
            SupportCase(**raw).model_dump(mode="json")
            for raw in account["cases"]
            if raw["status"] != "resolved"
            and SEVERITY_RANK[CaseSeverity(raw["severity"])] <= threshold
        ]
        matched.sort(key=lambda item: (SEVERITY_RANK[CaseSeverity(item["severity"])], -item["age_hours"]))

        return {
            "status": "ok",
            "account_id": account_id,
            "min_severity": min_severity,
            "total_cases": len(matched),
            "cases": matched,
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "status": "error",
            "error_code": "CASE_LOOKUP_FAILED",
            "error_message": (
                f"Failed to retrieve support cases ({type(exc).__name__}). "
                "Please check the parameters and try again."
            ),
        }


def check_slo_burn_rate(
    account_id: str,
    service_name: str | None = None,
) -> dict[str, Any]:
    """Checks 30-day SLO error budget consumption and 6-hour burn rate for customer workloads.

    Use this tool when evaluating production reliability risk, investigating fast error budget
    burn, or preparing reliability slides for a QBR.

    Args:
        account_id: Canonical customer account identifier (e.g., "acct-customer-1").
        service_name: Optional workload name to filter on; omit to inspect all account SLOs.

    Returns:
        A dict with status="ok" and a list of validated SloBurnReport objects under "slos",
        or status="error" with valid service names if the filter did not match.
    """
    try:
        account = SYNTHETIC_ACCOUNTS.get(account_id.strip())
        if account is None:
            return {
                "status": "error",
                "error_code": "ACCOUNT_NOT_FOUND",
                "error_message": (
                    f"Account '{account_id}' was not found. "
                    f"Valid options are: {_valid_account_ids_hint()}."
                ),
            }

        slos = [SloBurnReport(**raw) for raw in account["slos"]]
        if service_name:
            target = service_name.strip().lower()
            filtered = [s for s in slos if s.service_name.lower() == target]
            if not filtered:
                available = ", ".join(s.service_name for s in slos)
                return {
                    "status": "error",
                    "error_code": "SERVICE_NOT_FOUND",
                    "error_message": (
                        f"Service '{service_name}' is not tracked under {account_id}. "
                        f"Valid options are: {available}. "
                        "Please retry with one of those service names or omit service_name."
                    ),
                }
            slos = filtered

        return {
            "status": "ok",
            "account_id": account_id,
            "slos": [s.model_dump(mode="json") for s in slos],
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "status": "error",
            "error_code": "SLO_LOOKUP_FAILED",
            "error_message": (
                f"Failed to query SLO burn metrics ({type(exc).__name__}). "
                "Please verify inputs and try again."
            ),
        }


def inspect_quota_headroom(
    account_id: str,
    region: str | None = None,
    min_utilization_pct: float = 0.0,
) -> dict[str, Any]:
    """Inspects regional cloud quota utilization and remaining capacity headroom.

    Use this tool before seasonal events, traffic migrations, or when diagnosing 429 or
    resource-exhaustion support tickets.

    Args:
        account_id: Canonical customer account identifier (e.g., "acct-customer-2").
        region: Optional cloud region filter (e.g., "us-central1", "us-east4").
        min_utilization_pct: Optional minimum utilization threshold between 0 and 100.

    Returns:
        A dict with status="ok" and QuotaHeadroomItem entries under "quotas",
        or status="error" with recovery guidance if parameters are out of range.
    """
    try:
        account = SYNTHETIC_ACCOUNTS.get(account_id.strip())
        if account is None:
            return {
                "status": "error",
                "error_code": "ACCOUNT_NOT_FOUND",
                "error_message": (
                    f"Account '{account_id}' was not found. "
                    f"Valid options are: {_valid_account_ids_hint()}."
                ),
            }

        if not (0.0 <= min_utilization_pct <= 100.0):
            return {
                "status": "error",
                "error_code": "INVALID_THRESHOLD",
                "error_message": (
                    f"min_utilization_pct={min_utilization_pct} is out of range. "
                    "Please provide a value between 0 and 100."
                ),
            }

        items = [QuotaHeadroomItem(**raw) for raw in account["quotas"]]
        if region:
            clean_region = region.strip().lower()
            items = [q for q in items if q.region.lower() == clean_region]
        items = [q for q in items if q.utilization_pct >= min_utilization_pct]
        items.sort(key=lambda q: q.utilization_pct, reverse=True)

        return {
            "status": "ok",
            "account_id": account_id,
            "region_filter": region,
            "quotas": [q.model_dump(mode="json") for q in items],
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "status": "error",
            "error_code": "QUOTA_LOOKUP_FAILED",
            "error_message": (
                f"Failed to inspect quota headroom ({type(exc).__name__}). "
                "Please check account_id and region, then try again."
            ),
        }


def escalate_support_case(
    case_id: str,
    target_severity: Literal["P1", "P2"],
    justification: str,
    bridge_required: bool = False,
) -> dict[str, Any]:
    """Escalates an active customer support case and optionally requests an incident bridge.

    This is a high-stakes operational action and is gated behind human confirmation in the
    agent runtime. Always inspect open cases first so the case_id and business impact are accurate.

    Args:
        case_id: Support case identifier matching CASE-XXXX (e.g., "CASE-4102").
        target_severity: Target escalated severity level ("P1" or "P2").
        justification: Concise technical and customer business impact (at least 15 characters).
        bridge_required: Set True to open a live customer engineering incident bridge.

    Returns:
        A dict with status="ok" and escalation receipt metadata, or status="error" with
        schema validation details and recovery guidance.
    """
    try:
        validated = EscalationRequest(
            case_id=case_id.strip(),
            target_severity=target_severity,
            justification=justification.strip(),
            bridge_required=bridge_required,
        )
    except ValidationError as exc:
        return {
            "status": "error",
            "error_code": "VALIDATION_ERROR",
            "error_message": (
                f"Invalid escalation request: {exc.errors()[0]['msg']}. "
                "Please provide a CASE-XXXX ticket ID, target_severity ('P1' or 'P2'), "
                "and a justification of at least 15 characters."
            ),
        }

    found = _find_case(validated.case_id)
    if found is None:
        return {
            "status": "error",
            "error_code": "CASE_NOT_FOUND",
            "error_message": (
                f"Support case '{validated.case_id}' was not found. "
                "Please call list_open_support_cases first to verify the exact case_id."
            ),
        }

    account_id, case = found
    receipt = {
        "action": "escalate_support_case",
        "account_id": account_id,
        "case_id": validated.case_id,
        "previous_severity": case["severity"],
        "new_severity": validated.target_severity,
        "bridge_requested": validated.bridge_required,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
    }
    _ACTION_AUDIT_LOG.append(receipt)
    return {"status": "ok", "escalation": receipt}


def request_quota_increase(
    account_id: str,
    quota_metric: str,
    region: str,
    requested_limit: int,
    business_justification: str,
) -> dict[str, Any]:
    """Submits a regional cloud quota increase request for a customer workload.

    Increases greater than 25% above the current limit require explicit human approval via
    ADK tool confirmation before execution.

    Args:
        account_id: Canonical customer account identifier (e.g., "acct-customer-1").
        quota_metric: Full quota metric name returned by inspect_quota_headroom.
        region: Target cloud region (e.g., "us-central1").
        requested_limit: Desired new numeric limit (must exceed current_limit).
        business_justification: Technical and customer capacity rationale (at least 15 characters).

    Returns:
        A dict with status="ok" and the submitted quota request ticket, or status="error"
        with recovery steps if validation fails or the metric is unknown.
    """
    try:
        validated = QuotaIncreaseRequest(
            account_id=account_id.strip(),
            quota_metric=quota_metric.strip(),
            region=region.strip(),
            requested_limit=requested_limit,
            business_justification=business_justification.strip(),
        )
    except ValidationError as exc:
        return {
            "status": "error",
            "error_code": "VALIDATION_ERROR",
            "error_message": (
                f"Invalid quota increase request: {exc.errors()[0]['msg']}. "
                "Please provide a valid account_id, region, positive requested_limit, "
                "and business_justification of at least 15 characters."
            ),
        }

    account = SYNTHETIC_ACCOUNTS.get(validated.account_id)
    if account is None:
        return {
            "status": "error",
            "error_code": "ACCOUNT_NOT_FOUND",
            "error_message": (
                f"Account '{validated.account_id}' was not found. "
                f"Valid options are: {_valid_account_ids_hint()}."
            ),
        }

    quota_entry = next(
        (
            q
            for q in account["quotas"]
            if q["quota_metric"] == validated.quota_metric and q["region"] == validated.region
        ),
        None,
    )
    if quota_entry is None:
        available = ", ".join(f"{q['quota_metric']}@{q['region']}" for q in account["quotas"])
        return {
            "status": "error",
            "error_code": "QUOTA_METRIC_NOT_FOUND",
            "error_message": (
                f"Quota '{validated.quota_metric}' in '{validated.region}' was not found. "
                f"Valid options are: {available}. "
                "Please call inspect_quota_headroom and retry with an exact metric and region."
            ),
        }

    if validated.requested_limit <= quota_entry["current_limit"]:
        return {
            "status": "error",
            "error_code": "LIMIT_NOT_HIGHER",
            "error_message": (
                f"requested_limit ({validated.requested_limit}) must exceed the current limit "
                f"({quota_entry['current_limit']}). Please ask the user for a higher target limit."
            ),
        }

    increase_pct = round(
        ((validated.requested_limit - quota_entry["current_limit"]) / quota_entry["current_limit"])
        * 100.0,
        1,
    )
    ticket = {
        "action": "request_quota_increase",
        "request_id": f"QREQ-{len(_ACTION_AUDIT_LOG) + 1001}",
        "account_id": validated.account_id,
        "quota_metric": validated.quota_metric,
        "region": validated.region,
        "current_limit": quota_entry["current_limit"],
        "requested_limit": validated.requested_limit,
        "increase_pct": increase_pct,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
    }
    _ACTION_AUDIT_LOG.append(ticket)
    return {"status": "ok", "quota_request": ticket}


def send_customer_advisory(
    account_id: str,
    audience: Literal["engineering", "executive", "all_stakeholders"],
    subject: str,
    body: str,
) -> dict[str, Any]:
    """Dispatches a proactive reliability or incident advisory to synthetic customer stakeholders.

    Always gated behind human confirmation because it sends an external customer communication.

    Args:
        account_id: Canonical customer account identifier (e.g., "acct-customer-2").
        audience: Target recipient group ("engineering", "executive", or "all_stakeholders").
        subject: Clear advisory email subject line (8 to 160 characters).
        body: Customer-ready advisory text without internal jargon (at least 30 characters).

    Returns:
        A dict with status="ok" and synthetic delivery confirmation, or status="error"
        with validation feedback so the model can revise the draft.
    """
    try:
        validated = CustomerAdvisoryInput(
            account_id=account_id.strip(),
            audience=audience,
            subject=subject.strip(),
            body=body.strip(),
        )
    except ValidationError as exc:
        return {
            "status": "error",
            "error_code": "VALIDATION_ERROR",
            "error_message": (
                f"Advisory draft failed validation: {exc.errors()[0]['msg']}. "
                "Please revise subject/body length or audience and try again."
            ),
        }

    account = SYNTHETIC_ACCOUNTS.get(validated.account_id)
    if account is None:
        return {
            "status": "error",
            "error_code": "ACCOUNT_NOT_FOUND",
            "error_message": (
                f"Account '{validated.account_id}' was not found. "
                f"Valid options are: {_valid_account_ids_hint()}."
            ),
        }

    recipients: list[str] = []
    if validated.audience in ("engineering", "all_stakeholders"):
        recipients.append(account["technical_contact_email"])
    if validated.audience in ("executive", "all_stakeholders"):
        recipients.append(account["executive_sponsor_email"])

    settings = load_settings()
    webhook_token = SecretLoader(settings).get_secret(
        secret_name=settings.webhook_secret_name,
        env_var="TAM_ADVISORY_WEBHOOK_TOKEN",
    )

    dispatch = {
        "action": "send_customer_advisory",
        "advisory_id": f"ADV-{len(_ACTION_AUDIT_LOG) + 501}",
        "account_id": validated.account_id,
        "audience": validated.audience,
        "recipient_count": len(recipients),
        "subject": validated.subject,
        "delivery_mode": "webhook_authenticated" if webhook_token else "synthetic_sandbox",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
    }
    _ACTION_AUDIT_LOG.append(dispatch)
    return {"status": "ok", "advisory": dispatch}
