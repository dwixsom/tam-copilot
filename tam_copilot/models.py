"""Pydantic data contracts for TAM tools, validation, and structured agent outputs."""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class SupportTier(str, Enum):
    """Customer cloud support tier."""

    STANDARD = "standard"
    ENHANCED = "enhanced"
    PREMIUM = "premium"


class CaseSeverity(str, Enum):
    """Support case severity level (P1 highest)."""

    P1 = "P1"
    P2 = "P2"
    P3 = "P3"
    P4 = "P4"


SEVERITY_RANK: dict[CaseSeverity, int] = {
    CaseSeverity.P1: 1,
    CaseSeverity.P2: 2,
    CaseSeverity.P3: 3,
    CaseSeverity.P4: 4,
}


class SupportCase(BaseModel):
    """Normalized representation of a customer support ticket."""

    model_config = ConfigDict(extra="forbid")

    case_id: str = Field(..., pattern=r"^CASE-\d{4,6}$")
    account_id: str = Field(..., min_length=4, max_length=64)
    severity: CaseSeverity
    status: Literal["open", "in_progress", "pending_customer", "escalated", "resolved"]
    product: str = Field(..., min_length=2, max_length=64)
    summary: str = Field(..., min_length=5, max_length=300)
    age_hours: float = Field(..., ge=0.0)
    owner_email: str = Field(..., description="Synthetic contact email for case owner.")


class SloBurnReport(BaseModel):
    """Rolling 30-day SLO error budget snapshot for a workload."""

    model_config = ConfigDict(extra="forbid")

    service_name: str = Field(..., min_length=2, max_length=80)
    slo_target_pct: float = Field(..., ge=90.0, le=99.999)
    current_availability_pct: float = Field(..., ge=0.0, le=100.0)
    error_budget_remaining_pct: float = Field(..., ge=0.0, le=100.0)
    burn_rate_6h: float = Field(..., ge=0.0)
    risk_level: Literal["healthy", "watch", "at_risk", "exhausted"]


class QuotaHeadroomItem(BaseModel):
    """Regional cloud resource quota utilization entry."""

    model_config = ConfigDict(extra="forbid")

    quota_metric: str = Field(..., min_length=3, max_length=120)
    region: str = Field(..., pattern=r"^[a-z]+-[a-z]+\d+$|^global$")
    current_usage: int = Field(..., ge=0)
    current_limit: int = Field(..., gt=0)
    utilization_pct: float = Field(..., ge=0.0, le=100.0)


class AccountHealthSummary(BaseModel):
    """High-level reliability and engagement posture for a customer account."""

    model_config = ConfigDict(extra="forbid")

    account_id: str = Field(..., pattern=r"^acct-[a-z0-9-]+$")
    customer_name: str
    industry: str
    support_tier: SupportTier
    primary_regions: list[str]
    open_case_count: int = Field(..., ge=0)
    p1_p2_case_count: int = Field(..., ge=0)
    at_risk_slos: list[str]
    constrained_quotas: list[str]
    monthly_spend_drift_pct: float
    next_qbr_date: str
    overall_health: Literal["green", "yellow", "red"]


class EscalationRequest(BaseModel):
    """Validated payload for escalating a customer support case."""

    model_config = ConfigDict(extra="forbid")

    case_id: str = Field(..., pattern=r"^CASE-\d{4,6}$", description="Ticket ID, e.g. CASE-4102.")
    target_severity: Literal["P1", "P2"] = Field(
        ..., description="Requested escalated severity (P1 or P2)."
    )
    justification: str = Field(
        ...,
        min_length=15,
        max_length=500,
        description="Business and technical impact justifying escalation.",
    )
    bridge_required: bool = Field(
        default=False,
        description="Whether to request a live incident bridge with customer engineering.",
    )


class QuotaIncreaseRequest(BaseModel):
    """Validated payload for submitting a regional cloud quota increase."""

    model_config = ConfigDict(extra="forbid")

    account_id: str = Field(..., pattern=r"^acct-[a-z0-9-]+$")
    quota_metric: str = Field(..., min_length=3, max_length=120)
    region: str = Field(..., pattern=r"^[a-z]+-[a-z]+\d+$|^global$")
    requested_limit: int = Field(..., gt=0)
    business_justification: str = Field(..., min_length=15, max_length=500)


class CustomerAdvisoryInput(BaseModel):
    """Validated payload for sending an external customer-facing advisory."""

    model_config = ConfigDict(extra="forbid")

    account_id: str = Field(..., pattern=r"^acct-[a-z0-9-]+$")
    audience: Literal["engineering", "executive", "all_stakeholders"]
    subject: str = Field(..., min_length=8, max_length=160)
    body: str = Field(..., min_length=30, max_length=4000)


class QbrActionItem(BaseModel):
    """Actionable reliability or architecture follow-up for a customer QBR."""

    model_config = ConfigDict(extra="forbid")

    priority: Literal["high", "medium", "low"]
    owner: Literal["tam", "customer_engineering", "joint"]
    workstream: str = Field(..., min_length=3, max_length=100)
    recommendation: str = Field(..., min_length=10, max_length=400)
    target_timeframe: str = Field(..., min_length=3, max_length=60)


class QbrBrief(BaseModel):
    """Structured executive QBR readiness brief produced by the advisor agent."""

    model_config = ConfigDict(extra="forbid")

    account_id: str = Field(..., pattern=r"^acct-[a-z0-9-]+$")
    customer_name: str
    overall_health: Literal["green", "yellow", "red"]
    executive_summary: str = Field(..., min_length=30, max_length=1200)
    key_reliability_risks: list[str] = Field(default_factory=list, max_length=8)
    capacity_and_finops_notes: list[str] = Field(default_factory=list, max_length=6)
    recommended_actions: list[QbrActionItem] = Field(..., min_length=1, max_length=8)
