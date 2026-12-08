"""Runtime secret resolution backed by Google Cloud Secret Manager."""

from __future__ import annotations

import logging
import os

from tam_copilot.config import Settings

logger = logging.getLogger(__name__)


class SecretLoader:
    """Loads integration secrets from Secret Manager with env-var fallback for local dev."""

    def __init__(self, settings: Settings) -> None:
        self._project_id = settings.project_id

    def get_secret(
        self,
        secret_name: str,
        env_var: str | None = None,
        version: str = "latest",
    ) -> str | None:
        """Fetches a secret value from Secret Manager or local environment variables.

        Args:
            secret_name: Secret Manager secret ID (not the secret value).
            env_var: Optional environment variable override for local testing.
            version: Secret version label (defaults to "latest").

        Returns:
            The resolved secret string, or None when unconfigured.
        """
        if env_var:
            local_val = os.getenv(env_var)
            if local_val:
                return local_val

        if not self._project_id or not secret_name:
            return None

        try:
            from google.cloud import secretmanager

            client = secretmanager.SecretManagerServiceClient()
            resource_name = (
                f"projects/{self._project_id}/secrets/{secret_name}/versions/{version}"
            )
            response = client.access_secret_version(request={"name": resource_name})
            return response.payload.data.decode("utf-8")
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "Secret Manager lookup unavailable; continuing in synthetic mode",
                extra={
                    "event": "secret_lookup_fallback",
                    "secret_name": secret_name,
                    "error_type": type(exc).__name__,
                },
            )
            return None
