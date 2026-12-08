"""Persistent session/memory factories, compaction configs, and async memory consolidation."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from tam_copilot.config import Settings

logger = logging.getLogger(__name__)

# Strong references keep background asyncio tasks alive until completion.
_BACKGROUND_TASKS: set[asyncio.Task[Any]] = set()


def build_compaction_config(settings: Settings) -> Any:
    """Builds ADK EventsCompactionConfig to bound long multi-turn session history."""
    from google.adk.apps.app import EventsCompactionConfig

    return EventsCompactionConfig(
        compaction_interval=settings.compaction_interval,
        overlap_size=settings.compaction_overlap,
        token_threshold=settings.compaction_token_threshold,
        event_retention_size=settings.compaction_event_retention,
    )


def build_context_cache_config() -> Any:
    """Builds ADK ContextCacheConfig to reuse large system/account prefixes across turns."""
    from google.adk.agents.context_cache_config import ContextCacheConfig

    return ContextCacheConfig(
        cache_intervals=10,
        ttl_seconds=1800,
        min_tokens=2048,
    )


def build_session_service(settings: Settings) -> Any:
    """Creates a persistent ADK session backend (Vertex AI Agent Engine or SQL database).

    Prefers VertexAiSessionService when AGENT_ENGINE_ID is configured; otherwise uses
    DatabaseSessionService backed by PostgreSQL or local SQLite so state survives restarts.
    """
    if settings.agent_engine_id:
        from google.adk.sessions import VertexAiSessionService

        logger.info(
            "Initializing VertexAiSessionService",
            extra={
                "event": "session_service_init",
                "backend": "vertex_ai",
                "location": settings.location,
            },
        )
        return VertexAiSessionService(
            project=settings.project_id or None,
            location=settings.location,
            agent_engine_id=settings.agent_engine_id,
        )

    from google.adk.sessions import DatabaseSessionService

    logger.info(
        "Initializing DatabaseSessionService",
        extra={
            "event": "session_service_init",
            "backend": "database",
        },
    )
    return DatabaseSessionService(db_url=settings.session_service_uri)


def build_memory_service(settings: Settings) -> Any:
    """Creates a persistent long-term memory backend for cross-session TAM recall."""
    if settings.agent_engine_id:
        from google.adk.memory import VertexAiMemoryBankService

        logger.info(
            "Initializing VertexAiMemoryBankService",
            extra={
                "event": "memory_service_init",
                "backend": "vertex_ai_memory_bank",
                "location": settings.location,
            },
        )
        return VertexAiMemoryBankService(
            project=settings.project_id or None,
            location=settings.location,
            agent_engine_id=settings.agent_engine_id,
        )

    from google.adk.memory import SqliteMemoryService

    logger.info(
        "Initializing SqliteMemoryService",
        extra={
            "event": "memory_service_init",
            "backend": "sqlite",
        },
    )
    return SqliteMemoryService(db_path=settings.memory_db_path)


async def _consolidate_session_to_memory(
    memory_service: Any,
    session: Any,
    scrub_fn: Any | None = None,
) -> None:
    """Persists a completed session into long-term memory after optional PII scrubbing."""
    try:
        if scrub_fn is not None and hasattr(session, "events"):
            for event in getattr(session, "events", []) or []:
                content = getattr(event, "content", None)
                for part in getattr(content, "parts", []) or []:
                    if getattr(part, "text", None):
                        part.text = scrub_fn(part.text)

        await memory_service.add_session_to_memory(session)
        logger.info(
            "Async memory consolidation completed",
            extra={
                "event": "memory_consolidation_complete",
                "session_id": getattr(session, "id", "unknown"),
            },
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "Async memory consolidation failed",
            extra={
                "event": "memory_consolidation_error",
                "session_id": getattr(session, "id", "unknown"),
                "error_type": type(exc).__name__,
            },
        )


async def schedule_async_memory_consolidation(
    callback_context: Any,
    scrub_fn: Any | None = None,
) -> None:
    """ADK after_agent_callback that schedules memory ingestion off the user request path.

    Spawns a background asyncio task so expensive Memory Bank generation never adds latency
    to the TAM's interactive turn.
    """
    invocation_context = getattr(callback_context, "_invocation_context", None)
    if invocation_context is None:
        return None

    memory_service = getattr(invocation_context, "memory_service", None)
    session = getattr(invocation_context, "session", None)
    if memory_service is None or session is None:
        return None

    task = asyncio.create_task(
        _consolidate_session_to_memory(memory_service, session, scrub_fn=scrub_fn)
    )
    _BACKGROUND_TASKS.add(task)
    task.add_done_callback(_BACKGROUND_TASKS.discard)

    logger.info(
        "Scheduled background memory consolidation task",
        extra={
            "event": "memory_consolidation_scheduled",
            "session_id": getattr(session, "id", "unknown"),
        },
    )
    return None
