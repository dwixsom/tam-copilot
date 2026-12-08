"""Vertex AI Agent Engine deployment wrapper with managed tracing enabled."""

from __future__ import annotations

import logging
from typing import Any

from tam_copilot.agent import root_agent
from tam_copilot.config import Settings, load_settings

logger = logging.getLogger(__name__)


def build_adk_app() -> Any:
    """Wraps root_agent in Vertex AI AdkApp with managed Cloud Trace telemetry enabled."""
    from vertexai.preview.reasoning_engines import AdkApp

    return AdkApp(
        agent=root_agent,
        enable_tracing=True,
    )


def deploy_to_agent_engine(settings: Settings | None = None) -> Any:
    """Deploys TAM Copilot to Vertex AI Agent Engine using Application Default Credentials."""
    import vertexai

    resolved = settings or load_settings()
    if not resolved.project_id or not resolved.staging_bucket:
        raise ValueError(
            "GOOGLE_CLOUD_PROJECT and STAGING_BUCKET must be set before deploying to Agent Engine."
        )

    client = vertexai.Client(project=resolved.project_id, location=resolved.location)
    remote_agent = client.agent_engines.create(
        agent=build_adk_app(),
        config={
            "display_name": "TAM Copilot",
            "staging_bucket": resolved.staging_bucket,
            "requirements": [
                "google-adk[db]>=1.4.0",
                "google-genai>=1.20.0",
                "pydantic>=2.7.0",
                "google-cloud-logging>=3.11.0",
                "google-cloud-dlp>=3.24.0",
                "google-cloud-secret-manager>=2.21.0",
                "opentelemetry-exporter-gcp-trace>=1.7.0",
            ],
            "env_vars": {
                "GOOGLE_CLOUD_AGENT_ENGINE_ENABLE_TELEMETRY": "true",
                "ENABLE_CLOUD_LOGGING": "true",
                "ENABLE_CLOUD_TRACE": "true",
                "GCP_DLP_ENABLED": "true",
                "TAM_MODEL_FAST": resolved.model_fast,
                "TAM_MODEL_REASONING": resolved.model_reasoning,
            },
        },
    )
    logger.info(
        "Deployed TAM Copilot to Vertex AI Agent Engine",
        extra={
            "event": "agent_engine_deployed",
            "resource_name": getattr(remote_agent, "resource_name", "unknown"),
        },
    )
    return remote_agent
