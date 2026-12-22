mock_provider "aws" {
  override_during = plan
  mock_data "aws_iam_policy_document" { defaults = { json = "{}" } }
}
variables {
  configuration = {
    env                = "stage"
    account_id         = "123456789012"
    region             = "us-east-1"
    availability_zones = ["us-east-1a", "us-east-1b"]
    vpc_cidr           = "10.72.0.0/20"
    state_bucket       = "qtr-jarvis-stage-tfstate-123456789012-use1"
    buckets            = { data = "jarvis-stage-data", airflow_logs = "jarvis-stage-logs", scratch = "jarvis-stage-scratch", backup = "jarvis-stage-backup" }
  }
}
run "network_is_available_before_image_or_host_inputs" {
  command = plan
  assert {
    condition = (
      output.network_contract.environment == "stage" &&
      output.network_contract.account_id == "123456789012" &&
      output.network_contract.region == "us-east-1" &&
      contains(output.network_contract.endpoint_services, "ssmmessages")
    )
    error_message = "The independent network root must supply the identity-bound private host-build handoff."
  }
}
