"""Unit tests for SecretLoader env fallback and Secret Manager resolution."""

from __future__ import annotations

import os

from tam_copilot.config import Settings
from tam_copilot.services.secrets import SecretLoader


def test_secret_loader_uses_env_fallback_without_hardcoded_secrets() -> None:
    loader = SecretLoader(Settings(project_id=""))
    key = "TAM_TEST_EPHEMERAL_VAR"
    os.environ[key] = "local-dev-placeholder"
    try:
        assert loader.get_secret("tam-advisory-webhook-token", env_var=key) == "local-dev-placeholder"
    finally:
        os.environ.pop(key, None)

    assert loader.get_secret("tam-advisory-webhook-token", env_var=key) is None
