terraform {
  required_version = ">= 1.13, < 2.0"
  required_providers {
    aws    = { source = "hashicorp/aws", version = "~> 5.0" }
    random = { source = "hashicorp/random", version = "~> 3.6" }
  }
}
variable "env" {
  type = string
  validation {
    condition     = contains(["dev", "stage", "prod"], var.env)
    error_message = "Select an explicit environment."
  }
}
variable "configuration" {
  type = object({
    account_id         = string
    region             = string
    availability_zones = list(string)
    vpc_cidr           = string
    network = object({
      environment       = string
      account_id        = string
      region            = string
      vpc_id            = string
      subnet_ids        = list(string)
      subnet_cidrs      = list(string)
      s3_prefix_list_id = string
      endpoint_services = list(string)
    })
    buckets                          = object({ data = string, airflow_logs = string, scratch = string, backup = string })
    application_image                = string
    host_ami_ids                     = object({ control = string, feed = string, notebook = string })
    application_cpu_architecture     = optional(string, "X86_64")
    host_instance_types              = optional(object({ control = string, feed = string, notebook = string }), { control = "t3.medium", feed = "t3.small", notebook = "m7i.large" })
    database_instance_class          = optional(string, "db.t4g.micro")
    postgres_engine_version          = string
    rds_ca_cert_identifier           = string
    ca_bundle_path                   = string
    enable_notebook_efs              = optional(bool, false)
    data_access_profile              = optional(string, "")
    data_access_secret_arns_by_role  = optional(map(set(string)), {})
    data_access_secret_names_by_role = optional(map(set(string)), {})
  })
  validation {
    condition = can(regex("^[0-9]{12}$", var.configuration.account_id)) && alltrue([
      for bucket in values(var.configuration.buckets) : startswith(bucket, "jarvis-${var.env}-")
    ]) && length(toset(values(var.configuration.buckets))) == 4
    error_message = "Use the reviewed account and four distinct environment-scoped bucket names."
  }
  validation {
    condition = (
      var.configuration.network.environment == var.env &&
      var.configuration.network.account_id == var.configuration.account_id &&
      var.configuration.network.region == var.configuration.region &&
      length(var.configuration.network.subnet_ids) == 2 &&
      length(toset(var.configuration.network.subnet_ids)) == 2 &&
      length(var.configuration.network.subnet_cidrs) == 2
    )
    error_message = "Use the accepted network-root outputs for this exact environment, account and region."
  }
}

module "admission" {
  source                    = "../admission"
  env                       = var.env
  region                    = var.configuration.region
  vpc_id                    = var.configuration.network.vpc_id
  private_subnet_ids        = var.configuration.network.subnet_ids
  worker_security_group_ids = module.platform.worker_security_group_ids
  instance_class            = var.configuration.database_instance_class
  engine_version            = var.configuration.postgres_engine_version
  ca_cert_identifier        = var.configuration.rds_ca_cert_identifier
  sslrootcert               = var.configuration.ca_bundle_path
}
module "platform" {
  source                            = "./.."
  env                               = var.env
  region                            = var.configuration.region
  name_prefix                       = "jarvis-${var.env}"
  image_repository_name             = "jarvis-${var.env}/base"
  manage_image_repository           = false
  batch_job_name                    = "jarvis-${var.env}-job"
  batch_job_queue                   = "jarvis-${var.env}-queue"
  vpc_id                            = var.configuration.network.vpc_id
  private_subnet_ids                = var.configuration.network.subnet_ids
  private_subnet_availability_zones = var.configuration.availability_zones
  storage_gateway_prefix_list_ids   = [var.configuration.network.s3_prefix_list_id]
  workload_egress_cidr_blocks       = [var.configuration.vpc_cidr]
  bucket_name                       = var.configuration.buckets.data
  airflow_log_bucket_name           = var.configuration.buckets.airflow_logs
  scratch_bucket_name               = var.configuration.buckets.scratch
  backup_bucket_name                = var.configuration.buckets.backup
  application_image                 = var.configuration.application_image
  application_cpu_architecture      = var.configuration.application_cpu_architecture
  control_ami_id                    = var.configuration.host_ami_ids.control
  feed_ami_id                       = var.configuration.host_ami_ids.feed
  notebook_ami_id                   = var.configuration.host_ami_ids.notebook
  control_instance_type             = var.configuration.host_instance_types.control
  feed_instance_type                = var.configuration.host_instance_types.feed
  notebook_instance_type            = var.configuration.host_instance_types.notebook
  postgres_engine_version           = var.configuration.postgres_engine_version
  rds_ca_cert_identifier            = var.configuration.rds_ca_cert_identifier
  db_instance_class                 = var.configuration.database_instance_class
  resource_admission                = module.admission.profile
  data_access_profile               = var.configuration.data_access_profile
  data_access_secret_arns_by_role   = var.configuration.data_access_secret_arns_by_role
  data_access_secret_names_by_role  = var.configuration.data_access_secret_names_by_role
  enable_notebook_efs               = var.configuration.enable_notebook_efs
  notebook_egress = concat([for cidr in var.configuration.network.subnet_cidrs :
    { cidr = cidr, protocol = "tcp", port = 443 }], [for cidr in var.configuration.network.subnet_cidrs :
    { cidr = cidr, protocol = "tcp", port = 5432 }], [
    { cidr = "${cidrhost(var.configuration.vpc_cidr, 2)}/32", protocol = "udp", port = 53 },
    { cidr = "${cidrhost(var.configuration.vpc_cidr, 2)}/32", protocol = "tcp", port = 53 },
  ])
}

output "platform" { value = module.platform }
output "admission_initialization_contract" { value = module.admission.initialization_contract }
output "network_contract" {
  value = { vpc_id = var.configuration.network.vpc_id, subnet_ids = var.configuration.network.subnet_ids,
  endpoint_services = var.configuration.network.endpoint_services, public_default_routes = 0 }
}

check "production_durable_notebooks" {
  assert {
    condition     = var.env != "prod" || var.configuration.enable_notebook_efs
    error_message = "Production requires durable, backed-up notebook storage."
  }
}
