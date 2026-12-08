output "aks_name" {
  value = azurerm_kubernetes_cluster.this.name
}

output "acr_login_server" {
  value = azurerm_container_registry.this.login_server
}

output "openai_endpoint" {
  value = azurerm_cognitive_account.openai.endpoint
}

output "app_client_id" {
  description = "Client id for the workload-identity service accounts (Helm values: azure.clientId)"
  value       = azurerm_user_assigned_identity.app.client_id
}

output "key_vault_name" {
  value = azurerm_key_vault.this.name
}
