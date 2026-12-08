variable "subscription_id" {
  type        = string
  description = "Azure subscription to deploy into"
  default     = "00000000-0000-0000-0000-000000000000"
}

variable "name" {
  type    = string
  default = "tca"
}

variable "location" {
  type        = string
  description = "EU region: claims and medical data stay in the EU"
  default     = "germanywestcentral"
}

variable "openai_location" {
  type    = string
  default = "swedencentral"
}

variable "small_model" {
  type    = string
  default = "gpt-4o-mini"
}

variable "large_model" {
  type    = string
  default = "gpt-4o"
}

variable "app_namespace" {
  type    = string
  default = "claims"
}
