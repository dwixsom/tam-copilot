"""Fictional enterprise account dataset used by TAM Copilot.

All accounts, contacts, workloads, cases, and metrics are strictly synthetic.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any

SYNTHETIC_ACCOUNTS: dict[str, dict[str, Any]] = {
    "acct-customer-1": {
        "account_id": "acct-customer-1",
        "customer_name": "Customer 1",
        "industry": "Logistics & Supply Chain",
        "support_tier": "premium",
        "primary_regions": ["us-central1", "us-east4"],
        "monthly_spend_drift_pct": 14.2,
        "next_qbr_date": "2027-01-22",
        "technical_contact_email": "platform-lead@customer1.example.com",
        "executive_sponsor_email": "vp-infra@customer1.example.com",
        "cases": [
            {
                "case_id": "CASE-4102",
                "account_id": "acct-customer-1",
                "severity": "P2",
                "status": "in_progress",
                "product": "GKE Autopilot",
                "summary": "Intermittent pod IP exhaustion during peak regional dispatch surge in us-central1.",
                "age_hours": 9.5,
                "owner_email": "sre-oncall@customer1.example.com",
            },
            {
                "case_id": "CASE-4119",
                "account_id": "acct-customer-1",
                "severity": "P3",
                "status": "open",
                "product": "Cloud SQL for PostgreSQL",
                "summary": "Read replica replication lag spikes above 8s during overnight ETL batch.",
                "age_hours": 34.0,
                "owner_email": "dba-team@customer1.example.com",
            },
        ],
        "slos": [
            {
                "service_name": "dispatch-routing-api",
                "slo_target_pct": 99.95,
                "current_availability_pct": 99.91,
                "error_budget_remaining_pct": 18.0,
                "burn_rate_6h": 4.2,
                "risk_level": "at_risk",
            },
            {
                "service_name": "shipment-tracking-portal",
                "slo_target_pct": 99.9,
                "current_availability_pct": 99.96,
                "error_budget_remaining_pct": 74.5,
                "burn_rate_6h": 0.6,
                "risk_level": "healthy",
            },
        ],
        "quotas": [
            {
                "quota_metric": "gke.googleapis.com/regional_pod_ip_ranges",
                "region": "us-central1",
                "current_usage": 44,
                "current_limit": 50,
                "utilization_pct": 88.0,
            },
            {
                "quota_metric": "compute.googleapis.com/cpus",
                "region": "us-central1",
                "current_usage": 1420,
                "current_limit": 2000,
                "utilization_pct": 71.0,
            },
            {
                "quota_metric": "bigquery.googleapis.com/reservation_slots",
                "region": "us-east4",
                "current_usage": 1600,
                "current_limit": 2500,
                "utilization_pct": 64.0,
            },
        ],
    },
    "acct-customer-2": {
        "account_id": "acct-customer-2",
        "customer_name": "Customer 2",
        "industry": "Retail & E-Commerce",
        "support_tier": "premium",
        "primary_regions": ["us-east4", "us-west1"],
        "monthly_spend_drift_pct": 27.8,
        "next_qbr_date": "2027-01-15",
        "technical_contact_email": "cloud-arch@customer2.example.com",
        "executive_sponsor_email": "cto@customer2.example.com",
        "cases": [
            {
                "case_id": "CASE-4187",
                "account_id": "acct-customer-2",
                "severity": "P1",
                "status": "escalated",
                "product": "Cloud Run",
                "summary": "Checkout webhook latency p99 exceeded 3.5s after regional traffic shift.",
                "age_hours": 2.2,
                "owner_email": "checkout-sre@customer2.example.com",
            },
            {
                "case_id": "CASE-4205",
                "account_id": "acct-customer-2",
                "severity": "P2",
                "status": "open",
                "product": "Vertex AI",
                "summary": "429 quota errors on recommendation embeddings endpoint during flash sale.",
                "age_hours": 5.0,
                "owner_email": "ml-platform@customer2.example.com",
            },
        ],
        "slos": [
            {
                "service_name": "checkout-service",
                "slo_target_pct": 99.99,
                "current_availability_pct": 99.94,
                "error_budget_remaining_pct": 6.5,
                "burn_rate_6h": 7.8,
                "risk_level": "at_risk",
            },
            {
                "service_name": "catalog-search",
                "slo_target_pct": 99.95,
                "current_availability_pct": 99.95,
                "error_budget_remaining_pct": 42.0,
                "burn_rate_6h": 1.4,
                "risk_level": "watch",
            },
        ],
        "quotas": [
            {
                "quota_metric": "aiplatform.googleapis.com/online_prediction_requests_per_minute",
                "region": "us-east4",
                "current_usage": 2790,
                "current_limit": 3000,
                "utilization_pct": 93.0,
            },
            {
                "quota_metric": "run.googleapis.com/max_instances_per_region",
                "region": "us-east4",
                "current_usage": 860,
                "current_limit": 1000,
                "utilization_pct": 86.0,
            },
        ],
    },
    "acct-customer-3": {
        "account_id": "acct-customer-3",
        "customer_name": "Customer 3",
        "industry": "Healthcare & Life Sciences",
        "support_tier": "enhanced",
        "primary_regions": ["us-central1", "europe-west4"],
        "monthly_spend_drift_pct": -2.4,
        "next_qbr_date": "2027-02-05",
        "technical_contact_email": "security-ops@customer3.example.com",
        "executive_sponsor_email": "vp-eng@customer3.example.com",
        "cases": [
            {
                "case_id": "CASE-4221",
                "account_id": "acct-customer-3",
                "severity": "P4",
                "status": "pending_customer",
                "product": "BigQuery",
                "summary": "Guidance request on CMEK key rotation schedule for analytics datasets.",
                "age_hours": 48.0,
                "owner_email": "data-gov@customer3.example.com",
            },
        ],
        "slos": [
            {
                "service_name": "lab-results-ingestion",
                "slo_target_pct": 99.95,
                "current_availability_pct": 99.99,
                "error_budget_remaining_pct": 91.0,
                "burn_rate_6h": 0.2,
                "risk_level": "healthy",
            },
        ],
        "quotas": [
            {
                "quota_metric": "bigquery.googleapis.com/reservation_slots",
                "region": "europe-west4",
                "current_usage": 520,
                "current_limit": 1500,
                "utilization_pct": 34.7,
            },
        ],
    },
}


def get_account_store() -> dict[str, dict[str, Any]]:
    """Returns a deep copy of the synthetic account store for safe mutation/testing."""
    return deepcopy(SYNTHETIC_ACCOUNTS)
