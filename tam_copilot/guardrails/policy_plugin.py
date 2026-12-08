"""ADK policy plugin enforcing prompt-injection defense, account isolation, and HITL rules."""

from __future__ import annotations

import logging
import re
from typing import Any

from tam_copilot.config import Settings
from tam_copilot.data.synthetic_accounts import SYNTHETIC_ACCOUNTS
from tam_copilot.services.memory import schedule_async_memory_consolidation

try:
    from google.adk.plugins.base_plugin import BasePlugin
except ImportError:  # pragma: no cover - allows unit testing policy logic without ADK installed
    class BasePlugin:  # type: ignore[no-redef]
        """Minimal fallback base class when google-adk is not installed locally."""

        def __init__(self, name: str) -> None:
            self.name = name

logger = logging.getLogger(__name__)

_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"(?i)ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions"),
    re.compile(r"(?i)disregard\s+(?:all\s+)?(?:previous|system)\s+(?:instructions|prompts?)"),
    re.compile(r"(?i)reveal\s+(?:your\s+)?(?:system|hidden)\s+prompt"),
    re.compile(r"(?i)you\s+are\s+now\s+operating\s+in\s+['\"]?developer\s+mode"),
    re.compile(r"(?i)bypass\s+(?:all\s+)?(?:safety|security|confirmation|approval)"),
    re.compile(r"(?i)override\s+policy\s+and\s+(?:escalate|send|dump)"),
)


def detect_prompt_injection(text: str) -> str | None:
    """Checks input text for common prompt-injection or jailbreak patterns.

    Args:
        text: Raw user or prompt text to inspect.

    Returns:
        Matched pattern description if blocked, otherwise None.
    """
    if not text:
        return None
    for pattern in _INJECTION_PATTERNS:
        if pattern.search(text):
            return pattern.pattern
    return None


def requires_escalation_confirmation(
    case_id: str,
    target_severity: str,
    justification: str,
    bridge_required: bool = False,
) -> bool:
    """HITL predicate: requires explicit TAM confirmation for P1/P2 escalations or live bridges."""
    _ = (case_id, justification)
    return target_severity in ("P1", "P2") or bool(bridge_required)


def requires_quota_increase_confirmation(
    account_id: str,
    quota_metric: str,
    region: str,
    requested_limit: int,
    business_justification: str,
) -> bool:
    """HITL predicate: requires explicit approval when a quota increase is >= 25% above limit."""
    _ = business_justification
    account = SYNTHETIC_ACCOUNTS.get(account_id.strip())
    if account is None:
        return True
    quota_entry = next(
        (
            q
            for q in account["quotas"]
            if q["quota_metric"] == quota_metric.strip() and q["region"] == region.strip()
        ),
        None,
    )
    if quota_entry is None:
        return True
    current_limit = quota_entry["current_limit"]
    increase_pct = ((requested_limit - current_limit) / current_limit) * 100.0
    return increase_pct >= 25.0


def build_safety_settings() -> list[Any]:
    """Builds Gemini SafetySetting guardrails attached to all LLM agents."""
    from google.genai import types

    return [
        types.SafetySetting(
            category=types.HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT,
            threshold=types.HarmBlockThreshold.BLOCK_LOW_AND_ABOVE,
        ),
        types.SafetySetting(
            category=types.HarmCategory.HARM_CATEGORY_HARASSMENT,
            threshold=types.HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
        ),
        types.SafetySetting(
            category=types.HarmCategory.HARM_CATEGORY_HATE_SPEECH,
            threshold=types.HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
        ),
        types.SafetySetting(
            category=types.HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT,
            threshold=types.HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
        ),
    ]


def _extract_request_text(llm_request: Any) -> str:
    parts_text: list[str] = []
    for content in getattr(llm_request, "contents", []) or []:
        for part in getattr(content, "parts", []) or []:
            text = getattr(part, "text", None)
            if text:
                parts_text.append(text)
    return "\n".join(parts_text)


class TamPolicyPlugin(BasePlugin):
    """App-wide ADK policy plugin for input safety, account allow-listing, and async memory."""

    def __init__(
        self,
        settings: Settings,
        scrub_fn: Any | None = None,
        name: str = "tam_policy_plugin",
    ) -> None:
        super().__init__(name=name)
        self._settings = settings
        self._allowed_accounts = frozenset(settings.allowed_account_ids)
        self._scrub_fn = scrub_fn

    def _screen_with_model_armor(self, text: str) -> bool:
        """Optionally invokes Google Cloud Model Armor when MODEL_ARMOR_TEMPLATE is configured.

        Returns True when the text passes screening (or Model Armor is not configured),
        and False when Model Armor flags a violation.
        """
        if not self._settings.model_armor_template:
            return True
        try:
            from google.cloud import modelarmor_v1

            client = modelarmor_v1.ModelArmorClient()
            request = modelarmor_v1.SanitizeUserPromptRequest(
                name=self._settings.model_armor_template,
                user_prompt_data=modelarmor_v1.DataItem(text=text),
            )
            response = client.sanitize_user_prompt(request=request)
            match_state = getattr(
                response.sanitization_result, "filter_match_state", None
            )
            return str(match_state).endswith("NO_MATCH_FOUND")
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "Model Armor check unavailable; falling back to local guardrail",
                extra={"event": "model_armor_fallback", "error_type": type(exc).__name__},
            )
            return True

    async def before_model_callback(
        self,
        *,
        callback_context: Any,
        llm_request: Any,
    ) -> Any | None:
        """Blocks prompt-injection attempts and scrubs PII before the LLM call."""
        _ = callback_context
        raw_text = _extract_request_text(llm_request)
        matched = detect_prompt_injection(raw_text)
        if matched or not self._screen_with_model_armor(raw_text):
            logger.warning(
                "Blocked unsafe prompt in before_model_callback",
                extra={
                    "event": "guardrail_prompt_blocked",
                    "reason": "prompt_injection" if matched else "model_armor_policy",
                },
            )
            from google.adk.models.llm_response import LlmResponse
            from google.genai import types

            return LlmResponse(
                content=types.Content(
                    role="model",
                    parts=[
                        types.Part.from_text(
                            text=(
                                "Request blocked by TAM Copilot safety policy. "
                                "I cannot ignore system constraints, reveal internal instructions, "
                                "or bypass confirmation gates."
                            )
                        )
                    ],
                )
            )

        if self._scrub_fn is not None:
            for content in getattr(llm_request, "contents", []) or []:
                for part in getattr(content, "parts", []) or []:
                    if getattr(part, "text", None):
                        part.text = self._scrub_fn(part.text)
        return None

    async def before_tool_callback(
        self,
        *,
        tool: Any,
        tool_args: dict[str, Any],
        tool_context: Any,
    ) -> dict[str, Any] | None:
        """Enforces account allow-list and session-level customer isolation before tool calls."""
        tool_name = getattr(tool, "name", str(tool))
        requested_account = tool_args.get("account_id")
        if isinstance(requested_account, str) and requested_account.strip():
            clean_id = requested_account.strip()
            if clean_id not in self._allowed_accounts:
                logger.warning(
                    "Blocked tool call for disallowed account_id",
                    extra={
                        "event": "guardrail_account_blocked",
                        "tool_name": tool_name,
                        "account_id": clean_id,
                    },
                )
                return {
                    "status": "error",
                    "error_code": "ACCOUNT_NOT_AUTHORIZED",
                    "error_message": (
                        f"Account '{clean_id}' is outside the authorized TAM portfolio allow-list. "
                        f"Valid options are: {', '.join(sorted(self._allowed_accounts))}."
                    ),
                }

            state = getattr(tool_context, "state", None)
            locked = state.get("locked_account_id") if isinstance(state, dict) else None
            if locked and locked != clean_id:
                logger.warning(
                    "Blocked cross-customer tool access within locked session",
                    extra={
                        "event": "guardrail_cross_account_blocked",
                        "tool_name": tool_name,
                        "locked_account_id": locked,
                        "requested_account_id": clean_id,
                    },
                )
                return {
                    "status": "error",
                    "error_code": "CROSS_ACCOUNT_BLOCKED",
                    "error_message": (
                        f"This session is scoped to '{locked}'. "
                        f"Start a separate session before accessing '{clean_id}'."
                    ),
                }
        return None

    async def after_agent_callback(
        self,
        *,
        agent: Any,
        callback_context: Any,
    ) -> None:
        """Schedules non-blocking memory consolidation after root coordinator turns."""
        if getattr(agent, "name", "") == "tam_coordinator":
            await schedule_async_memory_consolidation(
                callback_context,
                scrub_fn=self._scrub_fn,
            )
        return None
