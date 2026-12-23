# =============================================================================
# Four roles, each scoped to one job. No role holds every permission -- that is
# the whole reason for having four instead of one.
#
# Note the shape difference from GCP: here permissions are policy documents
# attached to a role, and instances assume the role through an instance profile.
# There is no direct analogue of a GCP per-resource IAM binding.
# =============================================================================

locals {
  roles = {
    control  = "Airflow scheduler and API server"
    job      = "Batch job execution"
    research = "Governed research batch; no market-data writes"
    feed     = "Websocket feed consumer"
    notebook = "Interactive research"
  }
}

data "aws_iam_policy_document" "ec2_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["ec2.amazonaws.com"]
    }
  }
}

data "aws_iam_policy_document" "ecs_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["ecs-tasks.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "roles" {
  for_each           = local.roles
  name               = "${local.name_prefix}-${each.key}"
  description        = each.value
  assume_role_policy = contains(["job", "research"], each.key) ? data.aws_iam_policy_document.ecs_assume.json : data.aws_iam_policy_document.ec2_assume.json
}

resource "aws_iam_instance_profile" "roles" {
  for_each = { for k, v in local.roles : k => v if !contains(["job", "research"], k) }
  name     = "${local.name_prefix}-${each.key}"
  role     = aws_iam_role.roles[each.key].name
}

# --- data access, scoped per role -------------------------------------------

data "aws_iam_policy_document" "data_readwrite" {
  statement {
    actions   = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
    resources = ["${aws_s3_bucket.data.arn}/*"]
  }
  statement {
    actions   = ["s3:ListBucket"]
    resources = [aws_s3_bucket.data.arn]
  }
  statement {
    actions   = ["kms:Decrypt", "kms:Encrypt", "kms:GenerateDataKey"]
    resources = [aws_kms_key.storage["data"].arn]
  }
}

data "aws_iam_policy_document" "data_writeonly" {
  statement {
    actions   = ["s3:PutObject"]
    resources = ["${aws_s3_bucket.data.arn}/raw/*"]
  }
  statement {
    actions   = ["kms:Encrypt", "kms:GenerateDataKey"]
    resources = [aws_kms_key.storage["data"].arn]
  }
}

data "aws_iam_policy_document" "data_readonly" {
  statement {
    actions   = ["s3:GetObject"]
    resources = ["${aws_s3_bucket.data.arn}/*"]
  }
  statement {
    actions   = ["s3:ListBucket"]
    resources = [aws_s3_bucket.data.arn]
  }
  statement {
    actions   = ["kms:Decrypt"]
    resources = [aws_kms_key.storage["data"].arn]
  }
}

resource "aws_iam_role_policy" "job_data" {
  role   = aws_iam_role.roles["job"].id
  policy = data.aws_iam_policy_document.data_readwrite.json
}

data "aws_iam_policy_document" "control_logs" {
  statement {
    actions   = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
    resources = ["${aws_s3_bucket.storage["airflow_logs"].arn}/*"]
  }
  statement {
    actions   = ["s3:ListBucket"]
    resources = [aws_s3_bucket.storage["airflow_logs"].arn]
  }
  statement {
    actions   = ["kms:Decrypt", "kms:Encrypt", "kms:GenerateDataKey"]
    resources = [aws_kms_key.storage["airflow_logs"].arn]
  }
}

resource "aws_iam_role_policy" "control_logs" {
  role   = aws_iam_role.roles["control"].id
  policy = data.aws_iam_policy_document.control_logs.json
}

data "aws_iam_policy_document" "control_verification" {
  statement {
    actions   = ["s3:GetObject"]
    resources = ["${aws_s3_bucket.data.arn}/integration/*"]
  }
  statement {
    actions   = ["s3:ListBucket"]
    resources = [aws_s3_bucket.data.arn]
    condition {
      test     = "StringLike"
      variable = "s3:prefix"
      values   = ["integration", "integration/*"]
    }
  }
  statement {
    actions   = ["s3:GetBucketLocation"]
    resources = [aws_s3_bucket.data.arn]
  }
  statement {
    actions   = ["kms:Decrypt"]
    resources = [aws_kms_key.storage["data"].arn]
    condition {
      test     = "StringEquals"
      variable = "kms:ViaService"
      values   = ["s3.${var.region}.${data.aws_partition.current.dns_suffix}"]
    }
  }
}
resource "aws_iam_role_policy" "control_verification" {
  role   = aws_iam_role.roles["control"].id
  policy = data.aws_iam_policy_document.control_verification.json
}
locals {
  managed_database_secret_names = toset(flatten([for names in values(var.data_access_secret_names_by_role) : tolist(names)]))
  database_secret_grants = {
    for role in setunion(toset(keys(var.data_access_secret_arns_by_role)), toset(keys(var.data_access_secret_names_by_role))) : role => setunion(
      lookup(var.data_access_secret_arns_by_role, role, toset([])),
      toset([for name in lookup(var.data_access_secret_names_by_role, role, toset([])) : aws_secretsmanager_secret.database_sources[name].arn])
    )
  }
}
resource "aws_secretsmanager_secret" "database_sources" {
  for_each                = local.managed_database_secret_names
  name                    = each.value
  recovery_window_in_days = 30
  # Credential bytes and versions are published by the approved database owner.
}
data "aws_iam_policy_document" "database_sources" {
  for_each = local.database_secret_grants
  statement {
    actions   = ["secretsmanager:GetSecretValue"]
    resources = each.value
  }
}
resource "aws_iam_role_policy" "database_sources" {
  for_each = local.database_secret_grants
  role     = aws_iam_role.roles[each.key].id
  policy   = data.aws_iam_policy_document.database_sources[each.key].json
}

resource "aws_iam_role_policy" "feed_data" {
  role   = aws_iam_role.roles["feed"].id
  policy = data.aws_iam_policy_document.data_writeonly.json
}

resource "aws_iam_role_policy" "notebook_data" {
  role   = aws_iam_role.roles["notebook"].id
  policy = data.aws_iam_policy_document.notebook_data_deny.json
}

data "aws_iam_policy_document" "scratch_readwrite" {
  statement {
    actions   = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
    resources = ["${aws_s3_bucket.storage["scratch"].arn}/*"]
  }
  statement {
    actions   = ["s3:ListBucket"]
    resources = [aws_s3_bucket.storage["scratch"].arn]
  }
  statement {
    actions   = ["kms:Decrypt", "kms:Encrypt", "kms:GenerateDataKey"]
    resources = [aws_kms_key.storage["scratch"].arn]
  }
}

resource "aws_iam_role_policy" "job_scratch" {
  role   = aws_iam_role.roles["job"].id
  policy = data.aws_iam_policy_document.scratch_readwrite.json
}

resource "aws_iam_role_policy" "notebook_scratch" {
  role   = aws_iam_role.roles["notebook"].id
  policy = data.aws_iam_policy_document.scratch_readwrite.json
}

# No runtime role receives backup-bucket access. P2.3/P2.5 will introduce a
# dedicated backup/restore role when the recovery workflows are defined.

# --- control: submit batch jobs and read its own secret ----------------------

data "aws_iam_policy_document" "control_batch" {
  statement {
    actions = ["batch:SubmitJob"]
    # Batch authorizes an unqualified name against the family ARN before it
    # resolves the active revision. Keep both forms in the same named family.
    resources = [aws_batch_job_queue.research.arn, "arn:${data.aws_partition.current.partition}:batch:${var.region}:${data.aws_caller_identity.current.account_id}:job-definition/${var.batch_job_name}", "arn:${data.aws_partition.current.partition}:batch:${var.region}:${data.aws_caller_identity.current.account_id}:job-definition/${var.batch_job_name}:*", "arn:${data.aws_partition.current.partition}:batch:${var.region}:${data.aws_caller_identity.current.account_id}:job/*"]
    condition {
      test     = "StringEquals"
      variable = "aws:RequestTag/environment"
      values   = [var.env]
    }
  }
  statement {
    actions   = ["batch:TagResource"]
    resources = ["arn:${data.aws_partition.current.partition}:batch:${var.region}:${data.aws_caller_identity.current.account_id}:job/*"]
    condition {
      test     = "StringEquals"
      variable = "aws:RequestTag/environment"
      values   = [var.env]
    }
    condition {
      test     = "StringEquals"
      variable = "aws:ResourceTag/environment"
      values   = [var.env]
    }
  }
  statement {
    actions   = ["batch:DescribeJobs", "batch:DescribeJobDefinitions"]
    resources = ["*"] # Read-only metadata APIs do not support resource-level IAM.
  }
  statement {
    actions   = ["batch:CancelJob", "batch:TerminateJob"]
    resources = ["arn:${data.aws_partition.current.partition}:batch:${var.region}:${data.aws_caller_identity.current.account_id}:job/*"]
    condition {
      test     = "StringEquals"
      variable = "aws:ResourceTag/environment"
      values   = [var.env]
    }
  }
  statement {
    actions   = ["secretsmanager:GetSecretValue"]
    resources = [for secret in aws_secretsmanager_secret.airflow_config : secret.arn]
  }
  statement {
    actions   = ["logs:GetLogEvents", "logs:DescribeLogStreams"]
    resources = [aws_cloudwatch_log_group.batch.arn, "${aws_cloudwatch_log_group.batch.arn}:log-stream:*"]
  }
  # SubmitJob also authorizes tagging on its dispatch resources. An unqualified
  # definition family has no resource tags, so keep that exact ARN separate.
  # Neither statement grants job tagging. Protected infrastructure tag keys
  # are excluded; existing job relabel restrictions stay above.
  statement {
    sid       = "DispatchDefinitionFamilyTags"
    actions   = ["batch:TagResource"]
    resources = ["arn:${data.aws_partition.current.partition}:batch:${var.region}:${data.aws_caller_identity.current.account_id}:job-definition/${var.batch_job_name}"]
    condition {
      test     = "StringEquals"
      variable = "aws:RequestTag/environment"
      values   = [var.env]
    }
    condition {
      test     = "ForAllValues:StringEquals"
      variable = "aws:TagKeys"
      values   = ["environment", "resource_class", "resource_policy", "cost_project", "cost_owner"]
    }
  }
  statement {
    sid       = "DispatchKnownResourceTags"
    actions   = ["batch:TagResource"]
    resources = [aws_batch_job_queue.research.arn, "arn:${data.aws_partition.current.partition}:batch:${var.region}:${data.aws_caller_identity.current.account_id}:job-definition/${var.batch_job_name}:*"]
    condition {
      test     = "StringEquals"
      variable = "aws:RequestTag/environment"
      values   = [var.env]
    }
    condition {
      test     = "StringEquals"
      variable = "aws:ResourceTag/Environment"
      values   = [var.env]
    }
    condition {
      test     = "ForAllValues:StringEquals"
      variable = "aws:TagKeys"
      values   = ["environment", "resource_class", "resource_policy", "cost_project", "cost_owner"]
    }
  }
}

data "aws_iam_policy_document" "host_image_pull" {
  statement {
    actions   = ["ecr:GetAuthorizationToken"]
    resources = ["*"]
  }
  statement {
    actions   = ["ecr:BatchGetImage", "ecr:GetDownloadUrlForLayer", "ecr:BatchCheckLayerAvailability"]
    resources = ["arn:${data.aws_partition.current.partition}:ecr:${var.region}:${data.aws_caller_identity.current.account_id}:repository/${var.image_repository_name}"]
  }
}
resource "aws_iam_role_policy" "host_image_pull" {
  for_each = toset(["control", "feed", "notebook"])
  role     = aws_iam_role.roles[each.value].id
  policy   = data.aws_iam_policy_document.host_image_pull.json
}

resource "aws_iam_role_policy" "control_batch" {
  role   = aws_iam_role.roles["control"].id
  policy = data.aws_iam_policy_document.control_batch.json
}

# SSM Session Manager instead of open SSH -- the AWS analogue of IAP.
resource "aws_iam_role_policy_attachment" "ssm" {
  for_each   = { for k, v in local.roles : k => v if !contains(["job", "research"], k) }
  role       = aws_iam_role.roles[each.key].name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

# Fargate task execution: pull the image, write logs.
resource "aws_iam_role" "task_execution" {
  name               = "${local.name_prefix}-task-execution"
  assume_role_policy = data.aws_iam_policy_document.ecs_assume.json
}

locals {
  research_repository_name = var.research_application_image == null ? null : try(regex(
    "^${data.aws_caller_identity.current.account_id}\\.dkr\\.ecr\\.${var.region}\\.${replace(data.aws_partition.current.dns_suffix, ".", "\\.")}/([a-z0-9][a-z0-9._/-]+)(:[A-Za-z0-9_.-]+)?@sha256:[0-9a-f]{64}$", var.research_application_image
  )[0], null)
}
data "aws_iam_policy_document" "task_execution" {
  statement {
    actions   = ["ecr:GetAuthorizationToken"]
    resources = ["*"]
  }
  statement {
    actions = ["ecr:BatchGetImage", "ecr:GetDownloadUrlForLayer", "ecr:BatchCheckLayerAvailability"]
    resources = concat(
      ["arn:${data.aws_partition.current.partition}:ecr:${var.region}:${data.aws_caller_identity.current.account_id}:repository/${var.image_repository_name}"],
      local.research_repository_name == null ? [] : ["arn:${data.aws_partition.current.partition}:ecr:${var.region}:${data.aws_caller_identity.current.account_id}:repository/${local.research_repository_name}"]
    )
  }
  statement {
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.batch.arn}:log-stream:*", "${aws_cloudwatch_log_group.research.arn}:log-stream:*"]
  }
}
resource "aws_iam_role_policy" "task_execution" {
  role   = aws_iam_role.task_execution.id
  policy = data.aws_iam_policy_document.task_execution.json
}

# Explicitly block legacy market-file reads, even if another policy grants them.
data "aws_iam_policy_document" "notebook_data_deny" {
  statement {
    effect    = "Deny"
    actions   = ["s3:GetObject", "s3:GetObjectVersion", "s3:ListBucket"]
    resources = [aws_s3_bucket.data.arn, "${aws_s3_bucket.data.arn}/*"]
  }
}
