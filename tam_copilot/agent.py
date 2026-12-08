"""Multi-agent ADK application wiring for TAM Copilot.

Exposes `root_agent`, `app`, and `build_runner` at the package entry point so both
`adk run tam_copilot` / `adk web` and managed Agent Engine deployments load cleanly.
"""

from __future__ import annotations

from typing import Any

from google.adk import Agent, Runner
from google.adk.agents import LlmAgent, SequentialAgent
from google.adk.apps import App, ResumabilityConfig
from google.adk.plugins import (
    GlobalInstructionPlugin,
    LoggingPlugin,
    ReflectAndRetryToolPlugin,
)
from google.adk.tools import FunctionTool
from google.adk.tools.preload_memory_tool import PreloadMemoryTool
from google.genai import types

from tam_copilot.config import Settings, load_settings
from tam_copilot.guardrails import (
    TamPolicyPlugin,
    build_safety_settings,
    requires_escalation_confirmation,
    requires_quota_increase_confirmation,
)
from tam_copilot.models import QbrBrief
from tam_copilot.observability import (
    PiiRedactor,
    TelemetryAuditPlugin,
    configure_logging,
    configure_tracing,
)
from tam_copilot.prompts import (
    CASE_TRIAGE_INSTRUCTION,
    COORDINATOR_INSTRUCTION,
    ESCALATION_COMMS_INSTRUCTION,
    GLOBAL_TAM_INSTRUCTION,
    QBR_ANALYST_INSTRUCTION,
    QBR_CRITIC_INSTRUCTION,
)
from tam_copilot.services.memory import (
    build_compaction_config,
    build_context_cache_config,
    build_memory_service,
    build_session_service,
)
from tam_copilot.tools import (
    check_slo_burn_rate,
    escalate_support_case,
    get_account_health_summary,
    inspect_quota_headroom,
    list_open_support_cases,
    request_quota_increase,
    send_customer_advisory,
)


def _content_config(temperature: float = 0.2) -> types.GenerateContentConfig:
    return types.GenerateContentConfig(
        temperature=temperature,
        safety_settings=build_safety_settings(),
    )


def build_agents(settings: Settings) -> Agent:
    """Constructs the multi-agent hierarchy with strategic Flash/Pro model routing."""
    # Fast Flash model for low-latency ticket, SLO, and quota triage
    case_triage_agent = LlmAgent(
        name="case_triage_agent",
        model=settings.model_fast,
        description=(
            "Looks up customer account health summaries, open support cases, "
            "SLO error-budget burn rates, and regional cloud quota headroom."
        ),
        instruction=CASE_TRIAGE_INSTRUCTION,
        generate_content_config=_content_config(temperature=0.1),
        tools=[
            PreloadMemoryTool(),
            FunctionTool(get_account_health_summary),
            FunctionTool(list_open_support_cases),
            FunctionTool(check_slo_burn_rate),
            FunctionTool(inspect_quota_headroom),
        ],
    )

    # Higher-capability Pro model for structured QBR brief synthesis (strict output_schema)
    qbr_analyst_agent = LlmAgent(
        name="qbr_analyst_agent",
        model=settings.model_reasoning,
        description="Synthesizes account telemetry and support history into a structured QbrBrief.",
        instruction=QBR_ANALYST_INSTRUCTION,
        generate_content_config=_content_config(temperature=0.2),
        output_schema=QbrBrief,
        output_key="draft_qbr_brief",
    )

    # Fast critic verifies risk-to-action coverage and executive readiness (isolated context)
    qbr_critic_agent = LlmAgent(
        name="qbr_critic_agent",
        model=settings.model_fast,
        description="Audits draft QBR briefs for risk coverage, priority accuracy, and customer safety.",
        instruction=QBR_CRITIC_INSTRUCTION,
        generate_content_config=_content_config(temperature=0.1),
        include_contents="none",
    )

    qbr_prep_pipeline = SequentialAgent(
        name="qbr_prep_pipeline",
        description=(
            "Runs a two-stage QBR readiness pipeline: structured executive brief synthesis "
            "followed by an automated customer-readiness critic review."
        ),
        sub_agents=[qbr_analyst_agent, qbr_critic_agent],
    )

    # Pro model for customer communications and HITL-gated operational actions
    escalation_comms_agent = LlmAgent(
        name="escalation_comms_agent",
        model=settings.model_reasoning,
        description=(
            "Handles support case escalations, regional quota increase requests, and "
            "external customer advisories with mandatory human-in-the-loop confirmation."
        ),
        instruction=ESCALATION_COMMS_INSTRUCTION,
        generate_content_config=_content_config(temperature=0.2),
        tools=[
            FunctionTool(list_open_support_cases),
            FunctionTool(inspect_quota_headroom),
            FunctionTool(
                escalate_support_case,
                require_confirmation=requires_escalation_confirmation,
            ),
            FunctionTool(
                request_quota_increase,
                require_confirmation=requires_quota_increase_confirmation,
            ),
            FunctionTool(
                send_customer_advisory,
                require_confirmation=True,
            ),
        ],
    )

    return Agent(
        name="tam_coordinator",
        model=settings.model_fast,
        description="Primary TAM Copilot coordinator routing requests to specialist sub-agents.",
        instruction=COORDINATOR_INSTRUCTION,
        generate_content_config=_content_config(temperature=0.1),
        sub_agents=[
            case_triage_agent,
            qbr_prep_pipeline,
            escalation_comms_agent,
        ],
    )


def build_app(settings: Settings | None = None, extra_plugins: list[Any] | None = None) -> App:
    """Creates the top-level ADK App with plugins, compaction, caching, and HITL resumability."""
    resolved = settings or load_settings()
    redactor = PiiRedactor(resolved)
    configure_logging(resolved, redactor=redactor)
    tracer = configure_tracing(resolved)
    coordinator = build_agents(resolved)
    plugins: list[Any] = [
        GlobalInstructionPlugin(global_instruction=GLOBAL_TAM_INSTRUCTION),
        TamPolicyPlugin(settings=resolved, scrub_fn=redactor.redact_text),
        TelemetryAuditPlugin(redactor=redactor, tracer=tracer),
        ReflectAndRetryToolPlugin(max_retries=3),
        LoggingPlugin(),
    ]
    if extra_plugins:
        plugins.extend(extra_plugins)

    return App(
        name=resolved.app_name,
        root_agent=coordinator,
        plugins=plugins,
        events_compaction_config=build_compaction_config(resolved),
        context_cache_config=build_context_cache_config(),
        resumability_config=ResumabilityConfig(is_resumable=True),
    )


def build_runner(settings: Settings | None = None) -> Runner:
    """Creates a Runner backed by persistent session and memory services."""
    resolved = settings or load_settings()
    adk_app = build_app(resolved)
    return Runner(
        app=adk_app,
        session_service=build_session_service(resolved),
        memory_service=build_memory_service(resolved),
    )


_SETTINGS = load_settings()
app = build_app(_SETTINGS)
root_agent = app.root_agent
