mock_provider "aws" {
  mock_resource "aws_iam_role" { defaults = { arn = "arn:aws:iam::123456789012:role/jarvis-stage-fixture" } }
  mock_resource "aws_secretsmanager_secret" { defaults = { arn = "arn:aws:secretsmanager:us-east-1:123456789012:secret:jarvis-stage/canary-ABC123" } }
  mock_resource "aws_batch_job_definition" { defaults = { arn = "arn:aws:batch:us-east-1:123456789012:job-definition/jarvis-stage-canary:1" } }
  mock_resource "aws_cloudwatch_log_group" { defaults = { arn = "arn:aws:logs:us-east-1:123456789012:log-group:/jarvis/stage/fixture" } }

  mock_data "aws_caller_identity" { defaults = { account_id = "123456789012", arn = "arn:aws:iam::123456789012:user/test", id = "123456789012" } }
  mock_data "aws_iam_policy_document" { defaults = { json = "{}" } }
}
variables {
  environment            = "stage"
  region                 = "us-east-1"
  account_id             = "123456789012"
  image                  = "123456789012.dkr.ecr.us-east-1.amazonaws.com/jarvis-stage/base@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
  hosts                  = { control = "i-11111111111111111", feed = "i-22222222222222222", notebook = "i-33333333333333333" }
  databases              = { metadata = "jarvis-stage-airflow", admission = "jarvis-stage-admission" }
  scratch_bucket         = "jarvis-stage-scratch"
  scratch_kms_key        = "arn:aws:kms:us-east-1:123456789012:key/11111111-1111-1111-1111-111111111111"
  queue_arn              = "arn:aws:batch:us-east-1:123456789012:job-queue/jarvis-stage-queue"
  execution_role_arn     = "arn:aws:iam::123456789012:role/jarvis-stage-task-execution"
  vpc_id                 = "vpc-12345678"
  control_security_group = "sg-12345678"
  notebook_volume        = "vol-12345678"
}
run "dedicated_canary_is_private_small_and_has_no_market_profile" {
  command = apply
  assert {
    condition = (
      jsondecode(aws_batch_job_definition.canary.container_properties).networkConfiguration.assignPublicIp == "DISABLED" &&
      jsondecode(aws_batch_job_definition.canary.container_properties).resourceRequirements[0].value == "1" &&
      !contains([for v in jsondecode(aws_batch_job_definition.canary.container_properties).environment : v.name], "RP_DATA_ACCESS_CONFIG") &&
      aws_batch_job_definition.canary.timeout[0].attempt_duration_seconds == 90 &&
      aws_batch_job_definition.canary.retry_strategy[0].attempts == 1 &&
      aws_batch_job_definition.canary.deregister_on_new_revision == false
    )
    error_message = "Synthetic workers need fixed bounded private execution and no business database profile."
  }
}
run "worker_scope_and_parameter_free_notebook_probe" {
  command = apply
  assert {
    condition = (
      data.aws_iam_policy_document.canary_worker.statement[0].resources == toset(["arn:aws:s3:::jarvis-stage-scratch/canaries/*"]) &&
      !contains(keys(jsondecode(aws_ssm_document.notebook_status.content)), "parameters") &&
      !strcontains(aws_ssm_document.notebook_status.content, "SECRET_STRING") &&
      one([for statement in data.aws_iam_policy_document.canary_observer.statement : statement if contains(statement.actions, "logs:FilterLogEvents")]).resources == toset(["${aws_cloudwatch_log_group.canary.arn}:*"]) &&
      data.aws_iam_policy_document.canary_observer.statement[2].actions == toset(["batch:TagResource"]) &&
      length(data.aws_iam_policy_document.canary_observer.statement[2].condition) == 5
    )
    error_message = "Canary permissions must preserve environment/tag boundaries and avoid an arbitrary notebook shell."
  }
}
run "missing_is_not_healthy_and_notifications_default_off" {
  command = apply
  assert {
    condition = (
      alltrue([for alarm in aws_cloudwatch_metric_alarm.platform : alarm.treat_missing_data == "breaching" && !alarm.actions_enabled]) &&
      alltrue([for alarm in aws_cloudwatch_metric_alarm.canary_missing : alarm.evaluation_periods == 7 && alarm.period == 300 && alarm.statistic == "SampleCount" && alarm.treat_missing_data == "breaching"]) &&
      alltrue([for alarm in aws_cloudwatch_metric_alarm.canary_failed : alarm.statistic == "Minimum" && alarm.treat_missing_data == "missing"]) &&
      output.monitoring.notification_delivery_qualified == false
    )
    error_message = "Missing observations cannot imply health and configuration cannot qualify paging delivery."
  }
}
run "notebook_backups_and_sql_restores_stay_isolated" {
  command = apply
  assert {
    condition = (
      aws_dlm_lifecycle_policy.notebook.policy_details[0].target_tags == tomap({ JarvisNotebookBackup = "stage" }) &&
      aws_dlm_lifecycle_policy.notebook.policy_details[0].schedule[0].retain_rule[0].count == 7 &&
      one(aws_security_group.recovery_sql.ingress).security_groups == toset(["sg-12345678"]) &&
      length(one(aws_security_group.recovery_sql.ingress).cidr_blocks) == 0 &&
      output.recovery.source_database_credentials_changed == false
    )
    error_message = "Backups target the notebook volume; cloned SQL permits only the private operator connection."
  }
}
