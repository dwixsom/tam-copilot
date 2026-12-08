"""Environment-driven runtime configuration for TAM Copilot."""

from __future__ import annotations

from dataclasses import dataclass, field
import os

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover - optional when running stdlib-only checks
    def load_dotenv() -> bool:
        return False


def _parse_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _parse_csv(value: str | None, default: tuple[str, ...]) -> tuple[str, ...]:
    if not value:
        return default
    parsed = tuple(item.strip() for item in value.split(",") if item.strip())
    return parsed or default


@dataclass(frozen=True)
class Settings:
    """Immutable application settings resolved from environment variables."""

    app_name: str = "tam_copilot"
    project_id: str = ""
    location: str = "us-central1"
    staging_bucket: str = ""

    # Strategic model routing: Flash for routing/triage, Pro for deep synthesis
    model_fast: str = "gemini-2.5-flash"
    model_reasoning: str = "gemini-2.5-pro"

    # Persistent session & memory backends
    session_service_uri: str = "sqlite+aiosqlite:///./.tam_copilot_sessions.db"
    memory_db_path: str = "./.tam_copilot_memory.db"
    agent_engine_id: str = ""

    # History compaction & context caching parameters
    compaction_interval: int = 6
    compaction_overlap: int = 2
    compaction_token_threshold: int = 24_000
    compaction_event_retention: int = 4

    # Policy, PII, and observability switches
    allowed_account_ids: tuple[str, ...] = field(
        default=("acct-customer-1", "acct-customer-2", "acct-customer-3")
    )
    gcp_dlp_enabled: bool = False
    model_armor_template: str = ""
    enable_cloud_logging: bool = False
    enable_cloud_trace: bool = False
    webhook_secret_name: str = "tam-advisory-webhook-token"


def load_settings() -> Settings:
    """Loads Settings from `.env` (if present locally) and process environment."""
    load_dotenv()
    return Settings(
        project_id=os.getenv("GOOGLE_CLOUD_PROJECT", ""),
        location=os.getenv("GOOGLE_CLOUD_LOCATION", "us-central1"),
        staging_bucket=os.getenv("STAGING_BUCKET", ""),
        model_fast=os.getenv("TAM_MODEL_FAST", "gemini-2.5-flash"),
        model_reasoning=os.getenv("TAM_MODEL_REASONING", "gemini-2.5-pro"),
        session_service_uri=os.getenv(
            "SESSION_SERVICE_URI",
            "sqlite+aiosqlite:///./.tam_copilot_sessions.db",
        ),
        memory_db_path=os.getenv("MEMORY_DB_PATH", "./.tam_copilot_memory.db"),
        agent_engine_id=os.getenv("AGENT_ENGINE_ID", ""),
        compaction_interval=int(os.getenv("COMPACTION_INTERVAL", "6")),
        compaction_overlap=int(os.getenv("COMPACTION_OVERLAP", "2")),
        compaction_token_threshold=int(os.getenv("COMPACTION_TOKEN_THRESHOLD", "24000")),
        compaction_event_retention=int(os.getenv("COMPACTION_EVENT_RETENTION", "4")),
        allowed_account_ids=_parse_csv(
            os.getenv("ALLOWED_ACCOUNT_IDS"),
            default=("acct-customer-1", "acct-customer-2", "acct-customer-3"),
        ),
        gcp_dlp_enabled=_parse_bool(os.getenv("GCP_DLP_ENABLED"), default=False),
        model_armor_template=os.getenv("MODEL_ARMOR_TEMPLATE", ""),
        enable_cloud_logging=_parse_bool(os.getenv("ENABLE_CLOUD_LOGGING"), default=False),
        enable_cloud_trace=_parse_bool(os.getenv("ENABLE_CLOUD_TRACE"), default=False),
        webhook_secret_name=os.getenv("WEBHOOK_SECRET_NAME", "tam-advisory-webhook-token"),
    )
