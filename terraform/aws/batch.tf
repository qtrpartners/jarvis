# =============================================================================
# The batch runner: Fargate, scales to zero. Every DAG task overrides command
# and resources at submit time, so one job definition serves every job.
#
# AWS definitions are immutable revisions. Keep the Terraform image pin aligned
# with a ctl promotion before applying configuration changes; see provider parity.
# =============================================================================

locals {
  batch_resource_catalog = jsondecode(file("${path.module}/../../jobs/common/resource-classes.v1.json"))
  resource_admission_profile = jsonencode({
    initialize = false
    state = {
      plugin                  = "postgresql"
      host                    = var.resource_admission.host
      port                    = var.resource_admission.port
      database                = var.resource_admission.database
      user                    = var.resource_admission.user
      sslmode                 = "verify-full"
      sslrootcert             = var.resource_admission.sslrootcert
      secret_provider         = "aws"
      secret_region           = var.region
      secret_id               = var.resource_admission.secret_arn
      connect_timeout_seconds = var.resource_admission.connect_timeout_seconds
      connect_attempts        = var.resource_admission.connect_attempts
    }
  })
}

resource "aws_security_group" "batch" {
  name        = "${local.name_prefix}-batch"
  description = "Egress only for batch tasks"
  vpc_id      = var.vpc_id

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = var.workload_egress_cidr_blocks
  }
  dynamic "egress" {
    for_each = toset(var.storage_gateway_prefix_list_ids)
    content {
      from_port       = 443
      to_port         = 443
      protocol        = "tcp"
      prefix_list_ids = [egress.value]
    }
  }
}

resource "aws_batch_compute_environment" "fargate" {
  compute_environment_name = "${local.name_prefix}-fargate"
  type                     = "MANAGED"
  state                    = "ENABLED"

  compute_resources {
    type               = "FARGATE"
    max_vcpus          = local.batch_resource_catalog.max_cpu
    subnets            = var.private_subnet_ids
    security_group_ids = [aws_security_group.batch.id]
  }
}

resource "aws_batch_job_queue" "research" {
  name     = var.batch_job_queue
  state    = "ENABLED"
  priority = 1

  compute_environment_order {
    order               = 1
    compute_environment = aws_batch_compute_environment.fargate.arn
  }
}

resource "aws_cloudwatch_log_group" "batch" {
  name              = "/aws/batch/${local.name_prefix}"
  retention_in_days = 30
}

resource "aws_batch_job_definition" "research" {
  # Retain accepted revisions for an explicit, timed rollback. Deployment never
  # selects the newest family member; Terraform's exact ARN is the runtime pin.
  deregister_on_new_revision = false
  name                       = var.batch_job_name
  type                       = "container"
  platform_capabilities      = ["FARGATE"]

  # Airflow owns retries; two retry layers is one too many.
  retry_strategy {
    attempts = 1
  }

  timeout {
    attempt_duration_seconds = local.batch_resource_catalog.classes.medium.timeout_seconds + 30
  }

  container_properties = jsonencode({
    image = var.application_image
    runtimePlatform = {
      operatingSystemFamily = "LINUX"
      cpuArchitecture       = var.application_cpu_architecture
    }
    resourceRequirements = [
      { type = "VCPU", value = tostring(local.batch_resource_catalog.classes.medium.cpu) },
      { type = "MEMORY", value = tostring(local.batch_resource_catalog.classes.medium.memory_gib * 1024) },
    ]
    jobRoleArn       = aws_iam_role.roles["job"].arn
    executionRoleArn = aws_iam_role.task_execution.arn
    networkConfiguration = {
      assignPublicIp = "DISABLED"
    }
    environment = [
      { name = "RP_ENV", value = var.env },
      { name = "RP_REGION", value = var.region },
      { name = "RP_STORAGE_URI", value = "s3://${aws_s3_bucket.data.bucket}" },
      { name = "RP_SCRATCH_URI", value = "s3://${aws_s3_bucket.storage["scratch"].bucket}" },
      { name = "RP_CLOUD", value = "aws" },
      { name = "RP_RESOURCE_CLASS", value = "medium" },
      { name = "RP_RESOURCE_CONFIG", value = local.resource_admission_profile },
      { name = "RP_DATA_ACCESS_CONFIG", value = var.data_access_profile },
    ]
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        "awslogs-group"         = aws_cloudwatch_log_group.batch.name
        "awslogs-region"        = var.region
        "awslogs-stream-prefix" = "job"
      }
    }
  })

  lifecycle {
    # Ignoring the whole JSON string would also hide ledger/identity drift.
    precondition {
      condition     = startswith(var.application_image, "${data.aws_caller_identity.current.account_id}.dkr.ecr.${var.region}.${data.aws_partition.current.dns_suffix}/")
      error_message = "The application image must come from the reviewed account and region."
    }
    precondition {
      condition = (
        startswith(var.resource_admission.secret_arn, "arn:${data.aws_partition.current.partition}:secretsmanager:${var.region}:${data.aws_caller_identity.current.account_id}:secret:") &&
        (var.resource_admission.secret_kms_key_arn == null || try(startswith(var.resource_admission.secret_kms_key_arn, "arn:${data.aws_partition.current.partition}:kms:${var.region}:${data.aws_caller_identity.current.account_id}:key/"), false))
      )
      error_message = "Admission secret and optional KMS key must belong to this environment's account and region."
    }
  }
}

data "aws_iam_policy_document" "job_admission" {
  statement {
    actions   = ["secretsmanager:GetSecretValue"]
    resources = [var.resource_admission.secret_arn]
  }
  dynamic "statement" {
    for_each = var.resource_admission.secret_kms_key_arn == null ? [] : [var.resource_admission.secret_kms_key_arn]
    content {
      actions   = ["kms:Decrypt"]
      resources = [statement.value]
      condition {
        test     = "StringEquals"
        variable = "kms:ViaService"
        values   = ["secretsmanager.${var.region}.${data.aws_partition.current.dns_suffix}"]
      }
      condition {
        test     = "StringEquals"
        variable = "kms:EncryptionContext:SecretARN"
        values   = [var.resource_admission.secret_arn]
      }
    }
  }
}

resource "aws_iam_role_policy" "job_admission" {
  role   = aws_iam_role.roles["job"].id
  policy = data.aws_iam_policy_document.job_admission.json
}
resource "aws_iam_role_policy" "shared_admission" {
  for_each = toset(["control", "research", "notebook"])
  role     = aws_iam_role.roles[each.key].id
  policy   = data.aws_iam_policy_document.job_admission.json
}

output "resource_admission_profile" {
  description = "Non-secret shared-ledger profile consumed by ctl config render and every resource-class dispatch."
  value       = local.resource_admission_profile
}
