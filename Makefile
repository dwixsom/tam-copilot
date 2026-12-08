.PHONY: install lint test eval run web deploy-agent-engine deploy-cloud-run tf-plan

PROJECT_ID ?= $(GOOGLE_CLOUD_PROJECT)
REGION ?= us-central1
STAGING_BUCKET ?= gs://$(PROJECT_ID)-tam-copilot-staging
SESSION_SERVICE_URI ?= sqlite+aiosqlite:///./.tam_copilot_sessions.db

install:
	pip install -e ".[dev]"

lint:
	ruff check tam_copilot tests deployment

test:
	pytest -q

eval:
	adk eval tam_copilot evaluations/tam_copilot.evalset.json --config_file_path evaluations/test_config.json --print_detailed_results

run:
	adk run tam_copilot

web:
	adk web --trace_to_cloud --session_service_uri "$(SESSION_SERVICE_URI)" .

deploy-agent-engine:
	adk deploy agent_engine \
		--project="$(PROJECT_ID)" \
		--region="$(REGION)" \
		--staging_bucket="$(STAGING_BUCKET)" \
		--display_name="TAM Copilot" \
		--trace_to_cloud \
		tam_copilot

deploy-cloud-run:
	gcloud run deploy tam-copilot \
		--source=. \
		--region="$(REGION)" \
		--service-account="tam-copilot-runtime@$(PROJECT_ID).iam.gserviceaccount.com" \
		--set-env-vars="GOOGLE_GENAI_USE_VERTEXAI=TRUE,GOOGLE_CLOUD_PROJECT=$(PROJECT_ID),GOOGLE_CLOUD_LOCATION=$(REGION),ENABLE_CLOUD_LOGGING=true,ENABLE_CLOUD_TRACE=true,GCP_DLP_ENABLED=true" \
		--set-secrets="TAM_ADVISORY_WEBHOOK_TOKEN=tam-advisory-webhook-token:latest" \
		--no-allow-unauthenticated

tf-plan:
	cd terraform && terraform init -backend=false && terraform validate
