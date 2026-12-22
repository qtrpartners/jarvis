terraform {
  required_version = ">= 1.13, < 2.0"
  required_providers { aws = { source = "hashicorp/aws", version = "~> 5.0" } }
  backend "s3" {
    encrypt      = true
    use_lockfile = true
    # Set key=jarvis/<env>/network.tfstate in the reviewed backend file.
  }
}
variable "configuration" {
  type = object({
    env                = string
    account_id         = string
    region             = string
    availability_zones = list(string)
    vpc_cidr           = string
    state_bucket       = string
    buckets            = object({ data = string, airflow_logs = string, scratch = string, backup = string })
  })
  validation {
    condition = (contains(["dev", "stage", "prod"], var.configuration.env) &&
      can(regex("^[0-9]{12}$", var.configuration.account_id)) &&
      startswith(var.configuration.state_bucket, "qtr-jarvis-${var.configuration.env}-tfstate-${var.configuration.account_id}-") &&
    alltrue([for bucket in values(var.configuration.buckets) : startswith(bucket, "jarvis-${var.configuration.env}-")]))
    error_message = "Network inputs must identify the reviewed account and one explicit environment."
  }
}
provider "aws" {
  region              = var.configuration.region
  allowed_account_ids = [var.configuration.account_id]
  default_tags {
    tags = { Application = "jarvis", Environment = var.configuration.env, ManagedBy = "terraform" }
  }
}
module "network" {
  source              = "../../../aws/network"
  env                 = var.configuration.env
  account_id          = var.configuration.account_id
  region              = var.configuration.region
  availability_zones  = var.configuration.availability_zones
  vpc_cidr            = var.configuration.vpc_cidr
  storage_bucket_arns = concat([for bucket in values(var.configuration.buckets) : "arn:aws:s3:::${bucket}"], ["arn:aws:s3:::${var.configuration.state_bucket}"])
}
output "network_contract" {
  value = {
    environment       = var.configuration.env
    account_id        = var.configuration.account_id
    region            = var.configuration.region
    vpc_id            = module.network.vpc_id
    subnet_ids        = module.network.subnet_ids
    subnet_cidrs      = module.network.subnet_cidrs
    s3_prefix_list_id = module.network.s3_prefix_list_id
    endpoint_services = module.network.endpoint_services
  }
}
