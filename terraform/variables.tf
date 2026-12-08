variable "project_id" {
  description = "Google Cloud project ID for TAM Copilot resources."
  type        = string
}

variable "region" {
  description = "Primary Google Cloud region."
  type        = string
  default     = "us-central1"
}

variable "container_image" {
  description = "Artifact Registry image URI for the TAM Copilot Cloud Run service."
  type        = string
}

variable "session_service_uri" {
  description = "Persistent session database URI (e.g., Cloud SQL PostgreSQL connection string)."
  type        = string
  default     = "sqlite+aiosqlite:///tmp/tam_copilot_sessions.db"
}
