terraform {
  required_version = ">= 1.13, < 2.0"
  required_providers { aws = { source = "hashicorp/aws", version = "~> 5.0" } }
}

variable "environment" {
  type = string
  validation {
    condition     = contains(["dev", "stage", "prod"], var.environment)
    error_message = "Use an explicit operations environment."
  }
}
variable "region" { type = string }
variable "account_id" { type = string }
variable "image" { type = string }
variable "hosts" { type = map(string) }
variable "databases" { type = map(string) }
variable "scratch_bucket" { type = string }
variable "scratch_kms_key" { type = string }
variable "queue_arn" { type = string }
variable "execution_role_arn" { type = string }
variable "alarm_actions" {
  type    = list(string)
  default = []
}
variable "alarms_enabled" {
  type    = bool
  default = false
}
data "aws_caller_identity" "current" {}

locals {
  prefix = "jarvis-${var.environment}"
  checks = toset(["object_io", "secret_access", "batch", "remote_logs", "notebook_tunnel"])
  roles  = toset(["control", "feed", "notebook"])
}

check "operations_scope" {
  assert {
    condition = (
      data.aws_caller_identity.current.account_id == var.account_id &&
      startswith(var.image, "${var.account_id}.dkr.ecr.${var.region}.amazonaws.com/${local.prefix}/base@sha256:") &&
      can(regex("@sha256:[0-9a-f]{64}$", var.image)) &&
      toset(keys(var.hosts)) == local.roles &&
      toset(keys(var.databases)) == toset(["metadata", "admission"]) &&
      startswith(var.scratch_bucket, "${local.prefix}-") &&
      var.queue_arn == "arn:aws:batch:${var.region}:${var.account_id}:job-queue/${local.prefix}-queue" &&
      var.execution_role_arn == "arn:aws:iam::${var.account_id}:role/${local.prefix}-task-execution"
    )
    error_message = "Operations must bind the accepted account, image, hosts, SQL and queue."
  }
}

resource "aws_cloudwatch_log_group" "platform" {
  name              = "/jarvis/${var.environment}/platform"
  retention_in_days = 30
}
resource "aws_cloudwatch_log_group" "canary" {
  name              = "/jarvis/${var.environment}/canary"
  retention_in_days = 30
}
data "aws_iam_policy_document" "host_logs" {
  for_each = local.roles
  statement {
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.platform.arn}:log-stream:${each.key}/*"]
  }
}
resource "aws_iam_role_policy" "host_logs" {
  for_each = local.roles
  name     = "operations-logs"
  role     = "${local.prefix}-${each.key}"
  policy   = data.aws_iam_policy_document.host_logs[each.key].json
}

resource "aws_secretsmanager_secret" "canary" {
  name                    = "${local.prefix}/canary"
  recovery_window_in_days = 7
  tags                    = { environment = var.environment, purpose = "synthetic_canary" }
}
resource "aws_secretsmanager_secret_version" "canary" {
  secret_id = aws_secretsmanager_secret.canary.id
  # Public test sentinel; never an application credential.
  secret_string = "jarvis-synthetic-canary-v1"
}
data "aws_iam_policy_document" "canary_trust" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["ecs-tasks.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [var.account_id]
    }
    condition {
      test     = "ArnLike"
      variable = "aws:SourceArn"
      values   = ["arn:aws:ecs:${var.region}:${var.account_id}:*"]
    }
  }
}
resource "aws_iam_role" "canary" {
  name               = "${local.prefix}-canary"
  assume_role_policy = data.aws_iam_policy_document.canary_trust.json
}
data "aws_iam_policy_document" "canary_worker" {
  statement {
    actions   = ["s3:PutObject", "s3:GetObject", "s3:GetObjectVersion"]
    resources = ["arn:aws:s3:::${var.scratch_bucket}/canaries/*"]
  }
  statement {
    actions   = ["kms:Encrypt", "kms:Decrypt", "kms:GenerateDataKey"]
    resources = [var.scratch_kms_key]
    condition {
      test     = "StringEquals"
      variable = "kms:ViaService"
      values   = ["s3.${var.region}.amazonaws.com"]
    }
  }
  statement {
    actions   = ["secretsmanager:GetSecretValue"]
    resources = [aws_secretsmanager_secret.canary.arn]
  }
}
resource "aws_iam_role_policy" "canary_worker" {
  name   = "dedicated-synthetic-only"
  role   = aws_iam_role.canary.id
  policy = data.aws_iam_policy_document.canary_worker.json
}
data "aws_iam_policy_document" "execution_logs" {
  statement {
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.canary.arn}:log-stream:*"]
  }
}
resource "aws_iam_role_policy" "execution_logs" {
  name   = "operations-canary-logs"
  role   = "${local.prefix}-task-execution"
  policy = data.aws_iam_policy_document.execution_logs.json
}
resource "aws_batch_job_definition" "canary" {
  name                       = "${local.prefix}-canary"
  type                       = "container"
  platform_capabilities      = ["FARGATE"]
  deregister_on_new_revision = false
  retry_strategy { attempts = 1 }
  timeout { attempt_duration_seconds = 90 }
  tags = { environment = var.environment, purpose = "synthetic_canary" }
  lifecycle {
    precondition {
      condition     = data.aws_caller_identity.current.account_id == var.account_id && startswith(var.image, "${var.account_id}.dkr.ecr.${var.region}.amazonaws.com/${local.prefix}/base@sha256:")
      error_message = "Refusing operations creation across the reviewed account or image boundary."
    }
  }
  container_properties = jsonencode({
    image                = var.image
    jobRoleArn           = aws_iam_role.canary.arn
    executionRoleArn     = var.execution_role_arn
    resourceRequirements = [{ type = "VCPU", value = "1" }, { type = "MEMORY", value = "2048" }]
    runtimePlatform      = { operatingSystemFamily = "LINUX", cpuArchitecture = "X86_64" }
    networkConfiguration = { assignPublicIp = "DISABLED" }
    environment = [for key, value in {
      RP_ENV               = var.environment, RP_REGION = var.region, RP_CLOUD = "aws",
      RP_AWS_ACCOUNT_ID    = var.account_id, RP_CANARY_BUCKET = var.scratch_bucket,
      RP_CANARY_SECRET_ARN = aws_secretsmanager_secret.canary.arn
    } : { name = key, value = value }]
    logConfiguration = { logDriver = "awslogs", options = {
      awslogs-group  = aws_cloudwatch_log_group.canary.name,
      awslogs-region = var.region, awslogs-stream-prefix = "canary"
    } }
  })
}

resource "aws_ssm_document" "notebook_status" {
  name          = "${local.prefix}-notebook-status"
  document_type = "Command"
  content = jsonencode({ schemaVersion = "2.2", description = "Fixed private notebook health; no caller parameters or notebook rows",
    mainSteps = [{ action = "aws:runShellScript", name = "NotebookStatus", inputs = {
      timeoutSeconds = "45",
      runCommand     = [file("${path.module}/notebook-status.sh")]
    } }]
  })
}

data "aws_iam_policy_document" "canary_observer" {
  statement {
    actions   = ["batch:SubmitJob"]
    resources = [var.queue_arn, "arn:aws:batch:${var.region}:${var.account_id}:job-definition/${local.prefix}-canary", "arn:aws:batch:${var.region}:${var.account_id}:job-definition/${local.prefix}-canary:*", "arn:aws:batch:${var.region}:${var.account_id}:job/*"]
    condition {
      test     = "StringEquals"
      variable = "aws:RequestTag/environment"
      values   = [var.environment]
    }
    condition {
      test     = "StringEquals"
      variable = "aws:RequestTag/purpose"
      values   = ["synthetic_canary"]
    }
    condition {
      test     = "ForAllValues:StringEquals"
      variable = "aws:TagKeys"
      values   = ["environment", "purpose", "cost_project", "cost_owner", "resource_class"]
    }
  }
  statement {
    actions   = ["batch:TagResource"]
    resources = [var.queue_arn, "arn:aws:batch:${var.region}:${var.account_id}:job-definition/${local.prefix}-canary", "arn:aws:batch:${var.region}:${var.account_id}:job-definition/${local.prefix}-canary:*"]
    condition {
      test     = "StringEquals"
      variable = "aws:RequestTag/environment"
      values   = [var.environment]
    }
    condition {
      test     = "StringEquals"
      variable = "aws:RequestTag/purpose"
      values   = ["synthetic_canary"]
    }
    condition {
      test     = "ForAllValues:StringEquals"
      variable = "aws:TagKeys"
      values   = ["environment", "purpose", "cost_project", "cost_owner", "resource_class"]
    }
  }
  statement {
    actions   = ["batch:TagResource"]
    resources = ["arn:aws:batch:${var.region}:${var.account_id}:job/*"]
    condition {
      test     = "StringEquals"
      variable = "aws:RequestTag/environment"
      values   = [var.environment]
    }
    condition {
      test     = "StringEquals"
      variable = "aws:RequestTag/purpose"
      values   = ["synthetic_canary"]
    }
    condition {
      test     = "StringEquals"
      variable = "aws:ResourceTag/environment"
      values   = [var.environment]
    }
    condition {
      test     = "StringEquals"
      variable = "aws:ResourceTag/purpose"
      values   = ["synthetic_canary"]
    }
    condition {
      test     = "ForAllValues:StringEquals"
      variable = "aws:TagKeys"
      values   = ["environment", "purpose", "cost_project", "cost_owner", "resource_class"]
    }
  }
  statement {
    actions   = ["batch:DescribeJobs", "batch:DescribeJobDefinitions"]
    resources = ["*"]
  }
  statement {
    actions   = ["batch:CancelJob", "batch:TerminateJob"]
    resources = ["arn:aws:batch:${var.region}:${var.account_id}:job/*"]
    condition {
      test     = "StringEquals"
      variable = "aws:ResourceTag/environment"
      values   = [var.environment]
    }
    condition {
      test     = "StringEquals"
      variable = "aws:ResourceTag/purpose"
      values   = ["synthetic_canary"]
    }
  }
  statement {
    actions   = ["logs:FilterLogEvents"]
    resources = ["${aws_cloudwatch_log_group.canary.arn}:*"]
  }
  statement {
    actions   = ["ssm:SendCommand"]
    resources = [aws_ssm_document.notebook_status.arn, "arn:aws:ec2:${var.region}:${var.account_id}:instance/${var.hosts.notebook}"]
  }
  statement {
    actions   = ["ssm:GetCommandInvocation"]
    resources = ["*"]
  }
}
resource "aws_iam_role_policy" "canary_observer" {
  name   = "operations-canary-observer"
  role   = "${local.prefix}-control"
  policy = data.aws_iam_policy_document.canary_observer.json
}

output "runtime" {
  value = {
    RP_AWS_ACCOUNT_ID           = var.account_id
    RP_CANARY_BUCKET            = var.scratch_bucket
    RP_CANARY_SECRET_ARN        = aws_secretsmanager_secret.canary.arn
    RP_CANARY_DEFINITION        = aws_batch_job_definition.canary.arn
    RP_CANARY_NOTEBOOK_INSTANCE = var.hosts.notebook
    RP_CANARY_NOTEBOOK_DOCUMENT = aws_ssm_document.notebook_status.name
    RP_AWS_PLATFORM_LOG_GROUP   = aws_cloudwatch_log_group.platform.name
  }
}
