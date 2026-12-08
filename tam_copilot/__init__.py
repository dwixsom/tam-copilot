"""TAM Copilot package.

Exposes `root_agent` and `app` lazily so utility modules and unit tests can be
imported without requiring the full ADK runtime during lightweight checks.
"""

from __future__ import annotations

from typing import Any

__all__ = ["app", "root_agent"]


def __getattr__(name: str) -> Any:
    if name in ("app", "root_agent"):
        from tam_copilot import agent as agent_module

        return getattr(agent_module, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
