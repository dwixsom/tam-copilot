"""Unit tests for configuration and async off-path memory consolidation."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

from tam_copilot.config import load_settings
from tam_copilot.services.memory import (
    _BACKGROUND_TASKS,
    schedule_async_memory_consolidation,
)


def test_load_settings_defaults_use_persistent_backends_and_dual_models() -> None:
    settings = load_settings()

    assert settings.model_fast != settings.model_reasoning
    assert "sqlite" in settings.session_service_uri or "postgresql" in settings.session_service_uri
    assert settings.compaction_interval > 0
    assert settings.compaction_token_threshold > 0
    assert "acct-customer-1" in settings.allowed_account_ids


def test_schedule_async_memory_consolidation_runs_in_background_and_scrubs() -> None:
    recorded_texts: list[str] = []

    class FakeMemoryService:
        async def add_session_to_memory(self, session: object) -> None:
            await asyncio.sleep(0.01)
            for event in getattr(session, "events", []):
                for part in event.content.parts:
                    recorded_texts.append(part.text)

    async def _run() -> None:
        part = SimpleNamespace(text="Contact platform-lead@customer1.example.com")
        session = SimpleNamespace(
            id="sess-101",
            events=[SimpleNamespace(content=SimpleNamespace(parts=[part]))],
        )
        inv_ctx = SimpleNamespace(memory_service=FakeMemoryService(), session=session)
        cb_ctx = SimpleNamespace(_invocation_context=inv_ctx)

        await schedule_async_memory_consolidation(
            cb_ctx,
            scrub_fn=lambda text: text.replace(
                "platform-lead@customer1.example.com", "[REDACTED_EMAIL]"
            ),
        )
        # Task is scheduled asynchronously without blocking the callback return.
        assert len(_BACKGROUND_TASKS) == 1
        await asyncio.gather(*list(_BACKGROUND_TASKS))
        assert len(_BACKGROUND_TASKS) == 0

    asyncio.run(_run())
    assert recorded_texts == ["Contact [REDACTED_EMAIL]"]
