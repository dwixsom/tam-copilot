output "runtime_service_account" {
  description = "Least-privilege service account email for TAM Copilot."
  value       = google_service_account.tam_copilot_runtime.email
}

output "staging_bucket_uri" {
  description = "GCS staging bucket URI for Vertex AI Agent Engine deployments."
  value       = "gs://${google_storage_bucket.staging.name}"
}

output "cloud_run_service_url" {
  description = "Cloud Run endpoint URL for TAM Copilot."
  value       = google_cloud_run_v2_service.tam_copilot.uri
}
