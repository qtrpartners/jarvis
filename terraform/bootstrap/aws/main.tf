terraform {
  required_version = ">= 1.13, < 2.0"
  required_providers {
    aws = { source = "hashicorp/aws", version = "~> 5.0" }
  }
}

provider "aws" {
  region              = var.region
  allowed_account_ids = [var.account_id]
  default_tags {
    tags = { Application = "jarvis", Environment = var.env, ManagedBy = "terraform" }
  }
}
data "aws_partition" "current" {}

locals {
  prefix                = "jarvis-${var.env}"
  github_environment    = { dev = "aws-dev", stage = "aws-staging", prod = "aws-production" }[var.env]
  github_subject_prefix = coalesce(var.github_oidc_subject_prefix, "repo:${var.github_repository}")
  state_bucket_arn      = "arn:${data.aws_partition.current.partition}:s3:::${var.state_bucket}"
  repository_arn        = "arn:${data.aws_partition.current.partition}:ecr:${var.region}:${var.account_id}:repository/${local.prefix}/base"
}

resource "aws_kms_key" "state" {
  description             = "${local.prefix} protected Terraform state"
  enable_key_rotation     = true
  deletion_window_in_days = 30
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid       = "EnableAccountIAMPermissions"
      Effect    = "Allow"
      Principal = { AWS = "arn:${data.aws_partition.current.partition}:iam::${var.account_id}:root" }
      Action    = "kms:*"
      Resource  = "*"
    }]
  })
  lifecycle { prevent_destroy = true }
}
resource "aws_kms_alias" "state" {
  name          = "alias/${local.prefix}-state"
  target_key_id = aws_kms_key.state.key_id
}
resource "aws_s3_bucket" "state" {
  bucket        = var.state_bucket
  force_destroy = false
  lifecycle { prevent_destroy = true }
}
resource "aws_s3_bucket_public_access_block" "state" {
  bucket                  = aws_s3_bucket.state.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}
resource "aws_s3_bucket_versioning" "state" {
  bucket = aws_s3_bucket.state.id
  versioning_configuration { status = "Enabled" }
}
resource "aws_s3_bucket_ownership_controls" "state" {
  bucket = aws_s3_bucket.state.id
  rule { object_ownership = "BucketOwnerEnforced" }
}
resource "aws_s3_bucket_server_side_encryption_configuration" "state" {
  bucket = aws_s3_bucket.state.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm     = "aws:kms"
      kms_master_key_id = aws_kms_key.state.arn
    }
    bucket_key_enabled = true
  }
}
data "aws_iam_policy_document" "state_transport" {
  statement {
    effect    = "Deny"
    actions   = ["s3:*"]
    resources = [local.state_bucket_arn, "${local.state_bucket_arn}/*"]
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
resource "aws_s3_bucket_policy" "state" {
  bucket = aws_s3_bucket.state.id
  policy = data.aws_iam_policy_document.state_transport.json
}
resource "aws_ecr_repository" "images" {
  name                 = "${local.prefix}/base"
  image_tag_mutability = "IMMUTABLE"
  force_delete         = false
  image_scanning_configuration { scan_on_push = true }
  encryption_configuration { encryption_type = "AES256" }
  lifecycle { prevent_destroy = true }
}

# Account-wide visibility includes any pre-existing resources. No notification
# recipients or budget actions are created by this root.
resource "aws_budgets_budget" "staging" {
  account_id   = var.account_id
  name         = "${local.prefix}-account-cost"
  budget_type  = "COST"
  limit_amount = tostring(var.monthly_budget_usd)
  limit_unit   = "USD"
  time_unit    = "MONTHLY"
  cost_types {
    include_credit = false
    include_refund = false
    include_tax    = true
    use_blended    = false
  }
}

resource "aws_iam_openid_connect_provider" "github" {
  count          = var.existing_github_oidc_provider_arn == null ? 1 : 0
  url            = "https://token.actions.githubusercontent.com"
  client_id_list = ["sts.amazonaws.com"]
}
locals {
  oidc_provider_arn = coalesce(var.existing_github_oidc_provider_arn, "arn:${data.aws_partition.current.partition}:iam::${var.account_id}:oidc-provider/token.actions.githubusercontent.com")
}
data "aws_iam_policy_document" "publication_trust" {
  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]
    principals {
      type        = "Federated"
      identifiers = [local.oidc_provider_arn]
    }
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:sub"
      values   = ["${local.github_subject_prefix}:environment:${local.github_environment}"]
    }
  }
}
resource "aws_iam_role" "publisher" {
  name                 = "${local.prefix}-publisher"
  path                 = "/jarvis/${var.env}/"
  max_session_duration = 3600
  assume_role_policy   = data.aws_iam_policy_document.publication_trust.json
  depends_on           = [aws_iam_openid_connect_provider.github]
}
data "aws_iam_policy_document" "publication" {
  statement {
    actions   = ["ecr:GetAuthorizationToken"]
    resources = ["*"]
  }
  statement {
    actions = ["ecr:BatchCheckLayerAvailability", "ecr:InitiateLayerUpload",
      "ecr:UploadLayerPart", "ecr:CompleteLayerUpload", "ecr:PutImage",
    "ecr:BatchGetImage", "ecr:GetDownloadUrlForLayer", "ecr:DescribeImages"]
    resources = [local.repository_arn]
  }
}
resource "aws_iam_role_policy" "publication" {
  role   = aws_iam_role.publisher.id
  policy = data.aws_iam_policy_document.publication.json
}
output "backend_configuration" {
  value = {
    bucket       = aws_s3_bucket.state.bucket
    key          = "jarvis/${var.env}/platform.tfstate"
    region       = var.region
    encrypt      = true
    kms_key_id   = aws_kms_key.state.arn
    use_lockfile = true
  }
}
output "image_repository" { value = aws_ecr_repository.images.repository_url }
output "publisher_role_arn" { value = aws_iam_role.publisher.arn }
output "github_oidc_provider_arn" { value = local.oidc_provider_arn }

data "aws_iam_policy_document" "builder_trust" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["ec2.amazonaws.com"]
    }
  }
}
resource "aws_iam_role" "builder" {
  name               = "${local.prefix}-host-builder"
  path               = "/jarvis/${var.env}/"
  assume_role_policy = data.aws_iam_policy_document.builder_trust.json
}
resource "aws_iam_role_policy_attachment" "builder_ssm" {
  role       = aws_iam_role.builder.name
  policy_arn = "arn:${data.aws_partition.current.partition}:iam::aws:policy/AmazonSSMManagedInstanceCore"
}
resource "aws_iam_instance_profile" "builder" {
  name = "${local.prefix}-host-builder"
  role = aws_iam_role.builder.name
}
output "host_builder_instance_profile" { value = aws_iam_instance_profile.builder.name }
