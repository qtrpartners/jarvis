resource "aws_s3_bucket" "research" {
  count         = var.research_artifact_name == null ? 0 : 1
  bucket        = var.research_artifact_name
  force_destroy = false
  lifecycle {
    precondition {
      condition     = !contains([var.bucket_name, var.airflow_log_bucket_name, var.scratch_bucket_name, var.backup_bucket_name], var.research_artifact_name)
      error_message = "Research artifacts require a distinct storage boundary."
    }
  }
}
resource "aws_s3_bucket_public_access_block" "research" {
  count                   = var.research_artifact_name == null ? 0 : 1
  bucket                  = aws_s3_bucket.research[0].id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}
resource "aws_s3_bucket_versioning" "research" {
  count  = var.research_artifact_name == null ? 0 : 1
  bucket = aws_s3_bucket.research[0].id
  versioning_configuration { status = "Enabled" }
}
resource "aws_s3_bucket_server_side_encryption_configuration" "research" {
  count  = var.research_artifact_name == null ? 0 : 1
  bucket = aws_s3_bucket.research[0].id
  rule {
    apply_server_side_encryption_by_default { sse_algorithm = "AES256" }
  }
}
data "aws_iam_policy_document" "research_artifacts" {
  count = var.research_artifact_name == null ? 0 : 1
  statement {
    actions   = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
    resources = ["${aws_s3_bucket.research[0].arn}/*"]
  }
  statement {
    actions   = ["s3:ListBucket"]
    resources = [aws_s3_bucket.research[0].arn]
  }
}
resource "aws_iam_role_policy" "research_artifacts" {
  count  = var.research_artifact_name == null ? 0 : 1
  role   = aws_iam_role.roles["research"].id
  policy = data.aws_iam_policy_document.research_artifacts[0].json
}
data "aws_iam_policy_document" "research_reports" {
  count = var.research_artifact_name == null ? 0 : 1
  statement {
    actions   = ["s3:GetObject"]
    resources = ["${aws_s3_bucket.research[0].arn}/*"]
  }
  statement {
    actions   = ["s3:ListBucket"]
    resources = [aws_s3_bucket.research[0].arn]
  }
}
resource "aws_iam_role_policy" "research_reports" {
  count  = var.research_artifact_name == null ? 0 : 1
  role   = aws_iam_role.roles["notebook"].id
  policy = data.aws_iam_policy_document.research_reports[0].json
}
resource "aws_cloudwatch_log_group" "research" {
  name              = "/aws/batch/${local.name_prefix}/research"
  retention_in_days = 30
}
resource "aws_batch_job_definition" "research_analysis" {
  count                 = var.research_artifact_name != null && var.research_application_image != null ? 1 : 0
  name                  = "research-analysis"
  type                  = "container"
  platform_capabilities = ["FARGATE"]
  retry_strategy { attempts = 1 }
  timeout { attempt_duration_seconds = 3630 }
  container_properties = jsonencode({ image = var.research_application_image,
    resourceRequirements = [{ type = "VCPU", value = "2" }, { type = "MEMORY", value = "8192" }],
    jobRoleArn           = aws_iam_role.roles["research"].arn,
    executionRoleArn     = aws_iam_role.task_execution.arn,
    networkConfiguration = { assignPublicIp = "DISABLED" },
    environment = concat([
      { name = "RP_ENV", value = var.env }, { name = "RP_CLOUD", value = "aws" },
      { name = "RP_STORAGE_URI", value = "s3://${var.research_artifact_name}" }
    ], [for key, value in var.research_runtime_environment : { name = key, value = value }]),
    logConfiguration = { logDriver = "awslogs", options = { awslogs-group = aws_cloudwatch_log_group.research.name,
    awslogs-region = var.region, awslogs-stream-prefix = "research" } }
  })
  lifecycle {
    precondition {
      condition = alltrue([for key in ["RP_ANALYSIS_CONFIG", "RP_RESOURCE_CONFIG"] :
      try(length(var.research_runtime_environment[key]) > 0, false)])
      error_message = "Research targets require reviewed analysis and resource profiles."
    }
  }
}
output "research_storage_uri" { value = var.research_artifact_name == null ? null : "s3://${var.research_artifact_name}" }
output "research_runtime_identity" { value = aws_iam_role.roles["research"].arn }
output "research_job_name" { value = "research-analysis" }

output "research_log_group" { value = aws_cloudwatch_log_group.research.name }
data "aws_iam_policy_document" "research_transport" {
  count = length(aws_s3_bucket.research)
  statement {
    effect    = "Deny"
    actions   = ["s3:*"]
    resources = [aws_s3_bucket.research[0].arn, "${aws_s3_bucket.research[0].arn}/*"]
    principals {
      type        = "*"
      identifiers = ["*"]
    }
    condition {
      test     = "Bool"
      variable = "aws:SecureTransport"
      values   = ["false"]
    }
  }
}
resource "aws_s3_bucket_policy" "research_transport" {
  count  = length(aws_s3_bucket.research)
  bucket = aws_s3_bucket.research[0].id
  policy = data.aws_iam_policy_document.research_transport[0].json
}
data "aws_iam_policy_document" "research_execute" {
  count = length(aws_batch_job_definition.research_analysis)
  statement {
    actions = ["batch:SubmitJob"]
    resources = [aws_batch_job_queue.research.arn, aws_batch_job_definition.research_analysis[0].arn,
    "arn:${data.aws_partition.current.partition}:batch:${var.region}:${data.aws_caller_identity.current.account_id}:job/*"]
    condition {
      test     = "StringEquals"
      variable = "aws:RequestTag/component"
      values   = ["research-analysis"]
    }
  }
  statement {
    actions   = ["batch:DescribeJobDefinitions"]
    resources = ["*"] # AWS does not support resource scoping for this metadata API.
  }
  statement {
    actions   = ["batch:DescribeJobs", "batch:CancelJob", "batch:TerminateJob"]
    resources = ["arn:${data.aws_partition.current.partition}:batch:${var.region}:${data.aws_caller_identity.current.account_id}:job/*"]
    condition {
      test     = "StringEquals"
      variable = "aws:ResourceTag/component"
      values   = ["research-analysis"]
    }
    condition {
      test     = "StringEquals"
      variable = "aws:ResourceTag/environment"
      values   = [var.env]
    }
  }
  statement {
    actions   = ["logs:GetLogEvents"]
    resources = ["${aws_cloudwatch_log_group.research.arn}:log-stream:*"]
  }
}
resource "aws_iam_role_policy" "research_execute" {
  count  = length(aws_batch_job_definition.research_analysis)
  role   = aws_iam_role.roles["notebook"].id
  policy = data.aws_iam_policy_document.research_execute[0].json
}
