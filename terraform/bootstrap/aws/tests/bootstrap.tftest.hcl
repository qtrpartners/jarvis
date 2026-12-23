mock_provider "aws" {
  override_during = plan
  mock_data "aws_partition" {
    defaults = { partition = "aws", dns_suffix = "amazonaws.com" }
  }
  mock_data "aws_iam_policy_document" { defaults = { json = "{}" } }
}
variables {
  account_id         = "123456789012"
  region             = "us-east-1"
  env                = "stage"
  state_bucket       = "qtr-jarvis-stage-tfstate-123456789012-use1"
  monthly_budget_usd = 300
  github_repository  = "qtrpartners/jarvis"
}
run "state_registry_and_publication_are_scoped" {
  command = plan
  assert {
    condition = (
      !aws_s3_bucket.state.force_destroy &&
      aws_s3_bucket_versioning.state.versioning_configuration[0].status == "Enabled" &&
      aws_s3_bucket_public_access_block.state.block_public_policy &&
      aws_kms_key.state.enable_key_rotation &&
      aws_kms_key.state.deletion_window_in_days == 30 &&
      aws_ecr_repository.images.image_tag_mutability == "IMMUTABLE" &&
      aws_ecr_repository.images.name == "jarvis-stage/base" &&
      !aws_ecr_repository.images.force_delete &&
      output.backend_configuration.use_lockfile &&
      output.backend_configuration.encrypt &&
      output.backend_configuration.key == "jarvis/stage/platform.tfstate"
    )
    error_message = "Bootstrap state and registry must use protected environment boundaries."
  }
  assert {
    condition = (
      one([for condition in data.aws_iam_policy_document.publication_trust.statement[0].condition : one(condition.values) if condition.variable == "token.actions.githubusercontent.com:sub"]) == "repo:qtrpartners/jarvis:environment:aws-staging" &&
      one([for condition in data.aws_iam_policy_document.publication_trust.statement[0].condition : one(condition.values) if condition.variable == "token.actions.githubusercontent.com:aud"]) == "sts.amazonaws.com" &&
      aws_iam_role.publisher.max_session_duration == 3600 &&
      aws_budgets_budget.staging.limit_amount == "300" &&
      length(aws_budgets_budget.staging.notification) == 0
    )
    error_message = "Publication must trust one protected environment; budgets must not send unapproved messages."
  }
}
run "foreign_environment_state_is_rejected" {
  command = plan
  variables { state_bucket = "qtr-jarvis-prod-tfstate-123456789012-use1" }
  expect_failures = [var.state_bucket]
}
run "unbounded_budget_is_rejected" {
  command = plan
  variables { monthly_budget_usd = 0 }
  expect_failures = [var.monthly_budget_usd]
}
run "immutable_subject_preserves_exact_repository_and_environment" {
  command = plan
  variables { github_oidc_subject_prefix = "repo:qtrpartners@123/jarvis@456" }
  assert {
    condition = (
      one([for condition in data.aws_iam_policy_document.publication_trust.statement[0].condition : one(condition.values) if condition.variable == "token.actions.githubusercontent.com:sub"]) == "repo:qtrpartners@123/jarvis@456:environment:aws-staging" &&
      one([for condition in data.aws_iam_policy_document.publication_trust.statement[0].condition : one(condition.values) if condition.variable == "token.actions.githubusercontent.com:aud"]) == "sts.amazonaws.com" &&
      aws_iam_role.publisher.max_session_duration == 3600
    )
    error_message = "Immutable identity must keep one exact repository, environment, audience and session boundary."
  }
}
run "foreign_immutable_repository_is_rejected" {
  command = plan
  variables { github_oidc_subject_prefix = "repo:qtrpartners@123/other@456" }
  expect_failures = [var.github_oidc_subject_prefix]
}
run "foreign_immutable_owner_is_rejected" {
  command = plan
  variables { github_oidc_subject_prefix = "repo:other@123/jarvis@456" }
  expect_failures = [var.github_oidc_subject_prefix]
}
run "wildcard_immutable_identity_is_rejected" {
  command = plan
  variables { github_oidc_subject_prefix = "repo:qtrpartners@123/jarvis@*" }
  expect_failures = [var.github_oidc_subject_prefix]
}
run "caller_environment_suffix_is_rejected" {
  command = plan
  variables { github_oidc_subject_prefix = "repo:qtrpartners@123/jarvis@456:environment:aws-production" }
  expect_failures = [var.github_oidc_subject_prefix]
}
run "partial_immutable_identity_is_rejected" {
  command = plan
  variables { github_oidc_subject_prefix = "repo:qtrpartners@123/jarvis" }
  expect_failures = [var.github_oidc_subject_prefix]
}
run "zero_immutable_id_is_rejected" {
  command = plan
  variables { github_oidc_subject_prefix = "repo:qtrpartners@0/jarvis@456" }
  expect_failures = [var.github_oidc_subject_prefix]
}
