# TAM Copilot

Multi-agent Technical Account Manager (TAM) assistant built with Google's Agent Development Kit (ADK). It helps a Cloud TAM triage active support cases, check 30-day SLO error-budget burn, inspect regional quota headroom, generate customer-ready QBR briefs, and execute high-stakes escalations or advisories behind explicit human confirmation.

All accounts (`acct-customer-1`, `acct-customer-2`, `acct-customer-3`), contacts (`@example.com`), tickets, SLOs, and quotas in this repository are strictly synthetic.

## Architecture

```text
                      +------------------------------------+
                      | tam_coordinator (gemini-2.5-flash) |
                      +-----------------+------------------+
                                       |
          +----------------------------+----------------------------+
          |                            |                            |
          v                            v                            v
+-------------------+     +-------------------------+    +-------------------------+
| case_triage_agent |     | qbr_prep_pipeline       |    | escalation_comms_agent  |
| (gemini-2.5-flash)|     | (SequentialAgent)       |    | (gemini-2.5-pro)        |
|                   |     |  1. qbr_analyst_agent   |    |                         |
| - PreloadMemory   |     |     (gemini-2.5-pro,    |    | HITL-gated tools:       |
| - health summary  |     |      output_schema=     |    | - escalate_support_case |
| - open cases      |     |      QbrBrief)          |    | - request_quota_increase|
| - SLO burn rate   |     |  2. qbr_critic_agent    |    | - send_customer_advisory|
| - quota headroom  |     |     (gemini-2.5-flash,  |    +-------------------------+
+-------------------+     |      include_contents=  |
                          |      "none")            |
                          +-------------------------+

App Plugins:
  GlobalInstructionPlugin -> TamPolicyPlugin -> TelemetryAuditPlugin
  -> ReflectAndRetryToolPlugin -> LoggingPlugin
```

## Key Design Choices

- **Typed tools & guided recovery (`tam_copilot/models.py`, `tam_copilot/tools/account_tools.py`):** Every tool uses `verb_object` naming, Google-style `Args:`/`Returns:` docstrings, Pydantic v2 validation (`Enum`, `Literal`, regex/range `Field` constraints), and structured `{"status": "error", "error_code": ..., "error_message": ...}` payloads that tell the model how to recover instead of raising raw tracebacks.
- **Bounded context & persistent async memory (`tam_copilot/services/memory.py`):** Configured with `EventsCompactionConfig` (interval + token threshold) and `ContextCacheConfig`, backed by `VertexAiSessionService` / `DatabaseSessionService` and `VertexAiMemoryBankService` / `SqliteMemoryService`. Completed sessions are scrubbed and persisted off the request path via `asyncio.create_task` in `after_agent_callback`.
- **Policy guardrails & HITL (`tam_copilot/guardrails/policy_plugin.py`):** `TamPolicyPlugin` screens prompts for injection patterns (and optional Cloud Model Armor templates), enforces an account portfolio allow-list plus single-customer session isolation, and applies Gemini `SafetySetting` thresholds. Mutating tools require explicit confirmation (`require_confirmation=True` for customer advisories, P1/P2/bridge predicate for escalations, and >=25% increase predicate for quota requests) with `ResumabilityConfig(is_resumable=True)`.
- **Observability & PII redaction (`tam_copilot/observability/`):** Single-line JSON logging (`StructuredJsonFormatter` + optional Cloud Logging), correlated `tool_intent` / `tool_outcome` records with latency via `TelemetryAuditPlugin`, OpenTelemetry `CloudTraceSpanExporter` spans + `AdkApp(enable_tracing=True)`, and `PiiRedactor` (optional Cloud DLP `deidentify_content` plus deterministic regex fallback) applied across logs, model inputs, and memory writes.
- **Evals, IaC & Secrets (`evaluations/`, `terraform/`, `tam_copilot/services/secrets.py`):** Golden ADK evalset with `test_config.json` thresholds (`tool_trajectory_avg_score >= 0.8`, `response_match_score >= 0.7`), Secret Manager lookup via `SecretLoader` (`.env` gitignored), Terraform provisioning least-privilege IAM + Cloud Run + Secret Manager, plus Cloud Build and GitHub Actions CI.

## Quickstart

```bash
cp .env.example .env
# Edit .env with your GCP project ID if running against Vertex AI

python3 -m venv .venv
source .venv/bin/activate
make install
```

Run unit tests and eval-schema checks locally:

```bash
make test
```

Run the interactive ADK Dev UI or CLI (with persistent local SQLite sessions and Cloud Trace export when configured):

```bash
make web
# or
make run
```

Run the ADK regression evaluation suite against the golden dataset:

```bash
make eval
# or via pytest
RUN_LIVE_EVALS=1 pytest tests/test_evals.py
```

## Deployment

### Vertex AI Agent Engine

```bash
make deploy-agent-engine PROJECT_ID=<your-project-id> REGION=us-central1
```

Or programmatically via `deployment/agent_engine_app.py` (`AdkApp(agent=root_agent, enable_tracing=True)`).

### Terraform & Cloud Run

```bash
cd terraform
terraform init
terraform plan \
  -var="project_id=<your-project-id>" \
  -var="container_image=us-central1-docker.pkg.dev/<your-project-id>/tam-copilot/tam-copilot:latest"
```

Or deploy directly via Cloud Build (`cloudbuild.yaml`) or `make deploy-cloud-run`.
