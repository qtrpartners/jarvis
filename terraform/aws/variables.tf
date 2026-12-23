variable "region" {
  type    = string
  default = "us-east-1"
}

variable "name_prefix" {
  type    = string
  default = null
  validation {
    condition     = var.name_prefix == null || can(regex("^[a-z][a-z0-9-]{2,30}$", var.name_prefix))
    error_message = "Use a bounded environment-scoped resource prefix."
  }
}
variable "manage_image_repository" {
  type    = bool
  default = true
}
variable "image_repository_name" {
  type    = string
  default = "research/base"
}
variable "batch_job_name" {
  type    = string
  default = "research-job"
}
variable "batch_job_queue" {
  type    = string
  default = "research-queue"
}
variable "control_ami_id" {
  type = string
  validation {
    condition     = can(regex("^ami-[0-9a-f]{8,17}$", var.control_ami_id))
    error_message = "Supply an exact qualified control host AMI."
  }
}
variable "feed_ami_id" {
  type = string
  validation {
    condition     = can(regex("^ami-[0-9a-f]{8,17}$", var.feed_ami_id))
    error_message = "Supply an exact qualified feed host AMI."
  }
}
variable "storage_gateway_prefix_list_ids" {
  type    = list(string)
  default = []
}
variable "data_access_profile" {
  type        = string
  default     = ""
  description = "Reviewed non-secret cloud/local database plugin profile; no vendor or market-file fallback."
  validation {
    condition     = var.data_access_profile == "" || can(jsondecode(var.data_access_profile))
    error_message = "Supply a JSON database-access profile."
  }
}
variable "data_access_secret_arns_by_role" {
  type        = map(set(string))
  default     = {}
  description = "Explicit per-role approved database secret grants; no grants by default. Cross-account sources also need owner resource policy/network approval."
  validation {
    condition = alltrue([for role, arns in var.data_access_secret_arns_by_role :
      contains(["job", "feed", "notebook", "research"], role) &&
      length(arns) > 0 &&
      alltrue([for arn in arns : can(regex("^arn:aws:secretsmanager:[a-z0-9-]+:[0-9]{12}:secret:[A-Za-z0-9/_+=.@!-]+$", arn))])
    ])
    error_message = "Use exact approved database secret ARNs assigned only to intended reader roles."
  }
}
variable "data_access_secret_names_by_role" {
  type        = map(set(string))
  default     = {}
  description = "Environment-owned database credential containers; operators populate values outside Terraform."
  validation {
    condition = alltrue([for role, names in var.data_access_secret_names_by_role :
      contains(["job", "feed", "notebook", "research"], role) && length(names) > 0 &&
      alltrue([for name in names : startswith(name, "${coalesce(var.name_prefix, "research-${var.env}")}/data-access/") && can(regex("^[A-Za-z0-9/_+=.@-]+$", name))])
    ])
    error_message = "Use nonempty exact database secret names under this environment's data-access namespace and intended reader roles."
  }
}

variable "env" {
  type = string
  validation {
    condition     = contains(["dev", "stage", "prod"], var.env)
    error_message = "Select dev, stage or prod explicitly."
  }
}

variable "application_image" {
  type        = string
  description = "Reviewed AWS ECR image pinned by digest; no mutable bootstrap image. Publish/qualify it before running jobs."
  validation {
    condition     = can(regex("^[0-9]{12}\\.dkr\\.ecr\\.[a-z0-9-]+\\.amazonaws\\.com(\\.cn)?/[A-Za-z0-9._/-]+(:[A-Za-z0-9_.-]+)?@sha256:[0-9a-f]{64}$", var.application_image))
    error_message = "Supply an AWS ECR image reference pinned by SHA-256 digest."
  }
}

variable "application_cpu_architecture" {
  type        = string
  default     = "X86_64"
  description = "Architecture of the accepted worker image. Host AMIs must be qualified separately for that image."
  validation {
    condition     = contains(["X86_64", "ARM64"], var.application_cpu_architecture)
    error_message = "Select X86_64 or ARM64 to match the accepted image."
  }
}

variable "resource_admission" {
  description = "Dedicated shared PostgreSQL ledger. Contains only connection metadata and an AWS secret ARN; the approved image must contain the CA file."
  type = object({
    host                    = string
    port                    = optional(number, 5432)
    database                = string
    user                    = string
    secret_arn              = string
    sslrootcert             = string
    secret_kms_key_arn      = optional(string)
    connect_timeout_seconds = optional(number, 5)
    connect_attempts        = optional(number, 2)
  })
  nullable = false
  validation {
    condition = (
      can(regex("^[A-Za-z0-9][A-Za-z0-9.-]*$", var.resource_admission.host)) &&
      can(regex("^[A-Za-z_][A-Za-z0-9_]{0,62}$", var.resource_admission.database)) &&
      can(regex("^[A-Za-z_][A-Za-z0-9_]{0,62}$", var.resource_admission.user)) &&
      var.resource_admission.port >= 1 && var.resource_admission.port <= 65535 && floor(var.resource_admission.port) == var.resource_admission.port &&
      var.resource_admission.connect_timeout_seconds >= 1 && var.resource_admission.connect_timeout_seconds <= 60 && floor(var.resource_admission.connect_timeout_seconds) == var.resource_admission.connect_timeout_seconds &&
      var.resource_admission.connect_attempts >= 1 && var.resource_admission.connect_attempts <= 3 && floor(var.resource_admission.connect_attempts) == var.resource_admission.connect_attempts &&
      can(regex("^arn:(aws|aws-us-gov|aws-cn):secretsmanager:[a-z0-9-]+:[0-9]{12}:secret:[A-Za-z0-9/_+=.@-]+$", var.resource_admission.secret_arn)) &&
      can(regex("^/[A-Za-z0-9_./-]+$", var.resource_admission.sslrootcert)) && !strcontains(var.resource_admission.sslrootcert, "..") &&
      (var.resource_admission.secret_kms_key_arn == null || can(regex("^arn:(aws|aws-us-gov|aws-cn):kms:[a-z0-9-]+:[0-9]{12}:key/[a-z0-9-]+$", var.resource_admission.secret_kms_key_arn)))
    )
    error_message = "Use bounded PostgreSQL connection metadata, an exact AWS secret ARN and an absolute immutable-image CA path; inline credentials and wildcard ARNs are unsupported."
  }
}

variable "bucket_name" {
  type        = string
  description = "Globally unique data bucket name."

  validation {
    condition     = can(regex("^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$", var.bucket_name))
    error_message = "bucket_name must be a valid 3-63 character S3 bucket name."
  }
}

variable "airflow_log_bucket_name" {
  type        = string
  description = "Globally unique bucket dedicated to Airflow task logs."

  validation {
    condition     = can(regex("^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$", var.airflow_log_bucket_name))
    error_message = "airflow_log_bucket_name must be a valid 3-63 character S3 bucket name."
  }
}

variable "scratch_bucket_name" {
  type        = string
  description = "Globally unique bucket for temporary job and notebook scratch data."

  validation {
    condition     = can(regex("^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$", var.scratch_bucket_name))
    error_message = "scratch_bucket_name must be a valid 3-63 character S3 bucket name."
  }
}

variable "backup_bucket_name" {
  type        = string
  description = "Globally unique bucket reserved for backup and restore artifacts."

  validation {
    condition     = can(regex("^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$", var.backup_bucket_name))
    error_message = "backup_bucket_name must be a valid 3-63 character S3 bucket name."
  }
}

variable "vpc_id" {
  type        = string
  description = "Existing VPC. This module does not create networking."
}

variable "private_subnet_ids" {
  type        = list(string)
  description = "Private subnets for Batch tasks and RDS."
}
variable "private_subnet_availability_zones" {
  type        = list(string)
  default     = []
  description = "Known AZ keys for freshly created subnets, in the same order; avoids apply-time for_each keys."
  validation {
    condition = length(var.private_subnet_availability_zones) == 0 || (
      length(var.private_subnet_availability_zones) == length(var.private_subnet_ids) &&
      length(toset(var.private_subnet_availability_zones)) == length(var.private_subnet_availability_zones)
    )
    error_message = "Provide one distinct AZ for each new private subnet, or leave the legacy lookup enabled."
  }
}

variable "workload_egress_cidr_blocks" {
  type        = list(string)
  description = "Approved private endpoints or egress-proxy CIDRs reachable by workloads. Public default routes are forbidden."

  validation {
    condition = (
      length(var.workload_egress_cidr_blocks) > 0 &&
      alltrue([for cidr in var.workload_egress_cidr_blocks :
        can(cidrnetmask(cidr)) && !contains(["0.0.0.0/0", "::/0"], cidr)
      ])
    )
    error_message = "workload_egress_cidr_blocks must contain valid, restricted CIDRs and cannot include an unrestricted public route."
  }
}

variable "db_instance_class" {
  type    = string
  default = "db.t4g.micro"
}
variable "postgres_engine_version" {
  type = string
  validation {
    condition     = can(regex("^16\\.[0-9]+$", var.postgres_engine_version))
    error_message = "Pin a qualified PostgreSQL 16 minor version."
  }
}
variable "rds_ca_cert_identifier" {
  type = string
  validation {
    condition     = contains(["rds-ca-rsa2048-g1", "rds-ca-rsa4096-g1", "rds-ca-ecc384-g1"], var.rds_ca_cert_identifier)
    error_message = "Select a reviewed RDS certificate authority."
  }
}

variable "control_instance_type" {
  type        = string
  default     = "t3.small"
  description = "The control node only dispatches. If it needs more, compute is in the wrong place."
}

variable "feed_instance_type" {
  type    = string
  default = "t3.small"
}

variable "notebook_instance_type" {
  type        = string
  default     = "m7i.large"
  description = "Sized for interactive comfort. Stopped when not in use."
}

variable "enable_notebook_efs" {
  type        = bool
  default     = false
  description = "Mount shared Amazon EFS storage for notebooks. Disabled preserves the local-volume default."
}

variable "notebook_efs_file_system_id" {
  type        = string
  default     = null
  nullable    = true
  description = "Existing EFS file system ID to share across environments. Leave null to create one in this stack."
}

variable "notebook_efs_access_point_id" {
  type        = string
  default     = null
  nullable    = true
  description = "Existing EFS access point ID. Required with notebook_efs_file_system_id."
}

variable "notebook_efs_mount_target_security_group_id" {
  type        = string
  default     = null
  nullable    = true
  description = "Security group on an existing EFS file system's mount targets. Required for shared EFS."
}

variable "notebook_efs_owner_account_id" {
  type        = string
  default     = null
  nullable    = true
  description = "AWS account that owns an existing shared EFS file system. Defaults to the current account."
}

variable "notebook_efs_shared_environment_approval" {
  type        = string
  default     = null
  nullable    = true
  description = "Reviewed ticket/decision authorizing use of an EFS file system owned outside this environment."

  validation {
    condition = (
      var.notebook_efs_shared_environment_approval == null ||
      can(regex("^[A-Za-z0-9][A-Za-z0-9._:/@+-]{2,127}$", var.notebook_efs_shared_environment_approval))
    )
    error_message = "notebook_efs_shared_environment_approval must be a 3-128 character approval reference."
  }
}

variable "notebook_efs_shared_backup_reference" {
  type        = string
  default     = null
  nullable    = true
  description = "AWS Backup plan or equivalent reviewed recovery reference for an existing shared EFS."

  validation {
    condition = (
      var.notebook_efs_shared_backup_reference == null ||
      can(regex("^[A-Za-z0-9][A-Za-z0-9._:/@+-]{2,255}$", var.notebook_efs_shared_backup_reference))
    )
    error_message = "notebook_efs_shared_backup_reference must be a 3-256 character recovery reference."
  }
}

variable "notebook_efs_trusted_account_ids" {
  type        = list(string)
  default     = []
  description = "Additional AWS accounts whose explicitly authorized roles may use a stack-owned notebook EFS access point."
}

variable "notebook_efs_client_security_group_ids" {
  type        = list(string)
  default     = []
  description = "Additional notebook security groups allowed to reach a stack-owned EFS mount target on TCP 2049."
}

variable "notebook_efs_transition_to_ia" {
  type        = string
  default     = "AFTER_30_DAYS"
  description = "EFS lifecycle transition for inactive notebook files."

  validation {
    condition = contains([
      "AFTER_7_DAYS",
      "AFTER_14_DAYS",
      "AFTER_30_DAYS",
      "AFTER_60_DAYS",
      "AFTER_90_DAYS",
      "AFTER_180_DAYS",
      "AFTER_270_DAYS",
      "AFTER_365_DAYS",
    ], var.notebook_efs_transition_to_ia)
    error_message = "notebook_efs_transition_to_ia must be a supported EFS lifecycle value."
  }
}

variable "raw_glacier_after_days" {
  type        = number
  default     = 90
  description = "Days before current raw-data objects transition to Glacier Instant Retrieval."

  validation {
    condition     = var.raw_glacier_after_days >= 1 && floor(var.raw_glacier_after_days) == var.raw_glacier_after_days
    error_message = "raw_glacier_after_days must be a positive whole number."
  }
}

variable "log_delete_after_days" {
  type        = number
  default     = 90
  description = "Days before Airflow task-log objects are permanently deleted."

  validation {
    condition     = var.log_delete_after_days >= 1 && floor(var.log_delete_after_days) == var.log_delete_after_days
    error_message = "log_delete_after_days must be a positive whole number."
  }
}

variable "scratch_delete_after_days" {
  type        = number
  default     = 14
  description = "Days before temporary scratch objects are permanently deleted."

  validation {
    condition     = var.scratch_delete_after_days >= 1 && floor(var.scratch_delete_after_days) == var.scratch_delete_after_days
    error_message = "scratch_delete_after_days must be a positive whole number."
  }
}

variable "noncurrent_version_delete_after_days" {
  type        = number
  default     = 30
  description = "Minimum age before a noncurrent data version beyond the newest three may be deleted."

  validation {
    condition     = var.noncurrent_version_delete_after_days >= 1 && floor(var.noncurrent_version_delete_after_days) == var.noncurrent_version_delete_after_days
    error_message = "noncurrent_version_delete_after_days must be a positive whole number."
  }
}

variable "notebook_egress" {
  description = "Approved IPv4 database/service endpoints only; empty denies notebook egress. Never allow vendor/public proxy endpoints."
  type        = list(object({ cidr = string, protocol = string, port = number }))
  default     = []
  validation {
    condition = length(var.notebook_egress) <= 64 && alltrue([
      for rule in var.notebook_egress :
      can(cidrhost(rule.cidr, 0)) && !strcontains(rule.cidr, ":") &&
      try(tonumber(split("/", rule.cidr)[1]) >= 24, false) &&
      contains(["tcp", "udp"], rule.protocol) &&
      rule.port >= 1 && rule.port <= 65535 && floor(rule.port) == rule.port
    ])
    error_message = "Use at most 64 explicit IPv4 /24-or-narrower endpoints with TCP/UDP ports; world routes are forbidden."
  }
}

variable "notebook_ami_id" {
  description = "Account-owned immutable notebook AMI matching the application architecture, with Docker/SSM and EFS tools when enabled."
  type        = string
  validation {
    condition     = can(regex("^ami-[0-9a-f]{8,17}$", var.notebook_ami_id))
    error_message = "Supply a pinned notebook host AMI."
  }
}
variable "notebook_efs_alarm_actions" {
  type        = list(string)
  description = "Approved SNS alarm destinations for shared research storage."
  default     = []
}
variable "notebook_efs_capacity_warning_bytes" {
  type    = number
  default = 1073741824000
  validation {
    condition     = var.notebook_efs_capacity_warning_bytes > 0
    error_message = "Set a positive storage cost/capacity review threshold."
  }
}

variable "research_artifact_name" {
  type        = string
  default     = null
  description = "Dedicated durable research report bucket/container; null keeps remote research disabled."
}
variable "research_application_image" {
  type        = string
  default     = null
  description = "Reviewed immutable project image; independent of the platform production image."
  validation {
    condition     = var.research_application_image == null || can(regex("@sha256:[0-9a-f]{64}$", var.research_application_image))
    error_message = "Research project images must be pinned by digest."
  }
}
variable "research_runtime_environment" {
  type        = map(string)
  default     = {}
  description = "Reviewed non-secret analysis, quarantine and resource profiles for the research worker."
  validation {
    condition = alltrue([for key in keys(var.research_runtime_environment) : contains([
      "RP_ANALYSIS_CONFIG", "RP_RESOURCE_CONFIG", "RP_DATA_QUARANTINE_CONFIG"
    ], key)])
    error_message = "Only non-secret reader/audit/admission profile configuration is permitted."
  }
}

variable "notebook_team" {
  type        = string
  default     = "research"
  description = "Logical team for a new environment-scoped EFS access-point root. Existing roots need an explicit migration."
  validation {
    condition     = can(regex("^[a-z][a-z0-9_-]{1,40}$", var.notebook_team))
    error_message = "Notebook team must be a safe logical identifier."
  }
}
