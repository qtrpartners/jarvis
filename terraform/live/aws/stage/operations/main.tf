terraform {
  required_version = ">= 1.13, < 2.0"
  required_providers { aws = { source = "hashicorp/aws", version = "~> 5.0" } }
  backend "s3" {
    key          = "jarvis/stage/operations.tfstate"
    encrypt      = true
    use_lockfile = true
  }
}
variable "configuration" { type = any }
provider "aws" {
  region              = var.configuration.region
  allowed_account_ids = [var.configuration.account_id]
  default_tags {
    tags = { Application = "jarvis", Environment = "stage", ManagedBy = "terraform" }
  }
}
module "operations" {
  source                 = "../../../../aws/operations"
  environment            = "stage"
  region                 = var.configuration.region
  account_id             = var.configuration.account_id
  image                  = var.configuration.image
  hosts                  = var.configuration.hosts
  databases              = var.configuration.databases
  scratch_bucket         = var.configuration.scratch_bucket
  scratch_kms_key        = var.configuration.scratch_kms_key
  queue_arn              = var.configuration.queue_arn
  execution_role_arn     = var.configuration.execution_role_arn
  vpc_id                 = var.configuration.vpc_id
  control_security_group = var.configuration.control_security_group
  notebook_volume        = var.configuration.notebook_volume
  notebook_snapshot_time = lookup(var.configuration, "notebook_snapshot_time", "06:00")
  alarm_actions          = lookup(var.configuration, "alarm_actions", [])
  alarms_enabled         = lookup(var.configuration, "alarms_enabled", false)
}
output "operations" { value = module.operations }
