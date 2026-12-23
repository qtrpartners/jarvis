mock_provider "aws" {
  override_during = plan
  mock_data "aws_caller_identity" { defaults = { account_id = "123456789012", arn = "arn:aws:iam::123456789012:user/operator", id = "123456789012" } }
  mock_data "aws_partition" { defaults = { partition = "aws", dns_suffix = "amazonaws.com" } }
  mock_data "aws_ami" { defaults = { id = "ami-1234567890abcdef0", architecture = "x86_64" } }
  mock_data "aws_subnet" { defaults = { availability_zone = "us-east-1a" } }
  mock_data "aws_iam_policy_document" { defaults = { json = "{}" } }
  mock_resource "aws_secretsmanager_secret" { defaults = { arn = "arn:aws:secretsmanager:us-east-1:123456789012:secret:jarvis-stage/fixture-ABC123" } }
  mock_resource "aws_batch_compute_environment" { defaults = { arn = "arn:aws:batch:us-east-1:123456789012:compute-environment/jarvis-stage" } }
  mock_resource "aws_db_instance" {
    defaults = {
      address            = "admission.example.invalid"
      master_user_secret = [{ secret_arn = "arn:aws:secretsmanager:us-east-1:123456789012:secret:managed-owner-ABC123", kms_key_id = "arn:aws:kms:us-east-1:123456789012:key/11111111-1111-1111-1111-111111111111", secret_status = "active" }]
    }
  }
}
mock_provider "random" {}
variables {
  configuration = {
    account_id         = "123456789012"
    region             = "us-east-1"
    availability_zones = ["us-east-1a", "us-east-1b"]
    vpc_cidr           = "10.72.0.0/20"
    network = {
      environment       = "stage"
      account_id        = "123456789012"
      region            = "us-east-1"
      vpc_id            = "vpc-12345678"
      subnet_ids        = ["subnet-12345678", "subnet-87654321"]
      subnet_cidrs      = ["10.72.0.0/24", "10.72.1.0/24"]
      s3_prefix_list_id = "pl-12345678"
      endpoint_services = ["batch", "ecr.api", "ecr.dkr", "logs", "monitoring", "secretsmanager", "ssm", "ssmmessages", "ec2messages", "sts"]
    }
    buckets                 = { data = "jarvis-stage-data", airflow_logs = "jarvis-stage-logs", scratch = "jarvis-stage-scratch", backup = "jarvis-stage-backup" }
    application_image       = "123456789012.dkr.ecr.us-east-1.amazonaws.com/jarvis-stage/base@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
    host_ami_ids            = { control = "ami-1234567890abcdef0", feed = "ami-1234567890abcdef0", notebook = "ami-1234567890abcdef0" }
    postgres_engine_version = "16.10"
    rds_ca_cert_identifier  = "rds-ca-rsa2048-g1"
    ca_bundle_path          = "/etc/jarvis/trust/aws-rds-us-east-1.crt"
    enable_notebook_efs     = false
  }
}
run "environment_wires_private_workers_to_one_ledger" {
  command = plan
  assert {
    condition = (
      output.environment == "stage" &&
      output.provider == "aws" &&
      output.batch_job_name == "jarvis-stage-job" &&
      output.batch_job_queue == "jarvis-stage-queue" &&
      output.image_repository == "123456789012.dkr.ecr.us-east-1.amazonaws.com/jarvis-stage/base" &&
      jsondecode(output.resource_admission_profile).state.sslmode == "verify-full" &&
      jsondecode(output.resource_admission_profile).state.host == output.admission_initialization_contract.host &&
      jsondecode(output.resource_admission_profile).state.secret_id == output.admission_initialization_contract.writer_secret_arn
    )
    error_message = "Environment roots must bind their workers, ledger and image to the same private environment."
  }
  assert {
    condition = (
      toset(flatten([for rule in output.notebook_analysis_access.egress : rule.cidr_blocks if rule.protocol == "tcp" && rule.from_port == 5432 && rule.to_port == 5432])) == toset(var.configuration.network.subnet_cidrs) &&
      alltrue([for rule in output.notebook_analysis_access.egress : !contains(rule.cidr_blocks, "0.0.0.0/0") && !contains(rule.ipv6_cidr_blocks, "::/0")])
    )
    error_message = "Notebook ledger access must cover the two accepted private subnets without public egress."
  }

}
