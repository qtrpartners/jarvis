mock_provider "aws" {
  mock_data "aws_caller_identity" {
    defaults = {
      account_id = "123456789012"
      arn        = "arn:aws:iam::123456789012:user/test"
      id         = "123456789012"
    }
  }

  mock_data "aws_partition" {
    defaults = {
      partition  = "aws"
      dns_suffix = "amazonaws.com"
    }
  }

  mock_data "aws_subnet" {
    defaults = {
      availability_zone = "us-east-1a"
    }
  }

  mock_data "aws_ami" {
    defaults = {
      id           = "ami-1234567890abcdef0"
      architecture = "x86_64"
    }
  }

  mock_data "aws_iam_policy_document" {
    defaults = {
      json = "{}"
    }
  }

  mock_resource "aws_batch_compute_environment" {
    defaults = {
      arn = "arn:aws:batch:us-east-1:123456789012:compute-environment/research-prod"
    }
  }
  mock_resource "aws_db_instance" {
    defaults = {
      master_user_secret = [{
        secret_arn    = "arn:aws:secretsmanager:us-east-1:123456789012:secret:managed-owner-ABC123"
        kms_key_id    = "arn:aws:kms:us-east-1:123456789012:key/11111111-1111-1111-1111-111111111111"
        secret_status = "active"
      }]
    }
  }
}

mock_provider "random" {}

variables {
  env               = "prod"
  application_image = "123456789012.dkr.ecr.us-east-1.amazonaws.com/research/base@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
  resource_admission = {
    host        = "admission.example.invalid"
    database    = "admission"
    user        = "jarvis_writer"
    secret_arn  = "arn:aws:secretsmanager:us-east-1:123456789012:secret:stage-admission-ABC123"
    sslrootcert = "/etc/jarvis/admission/server-ca.pem"
  }
  notebook_ami_id             = "ami-1234567890abcdef0"
  control_ami_id              = "ami-1234567890abcdef0"
  feed_ami_id                 = "ami-1234567890abcdef0"
  postgres_engine_version     = "16.10"
  rds_ca_cert_identifier      = "rds-ca-rsa2048-g1"
  bucket_name                 = "jarvis-research-prod-data"
  airflow_log_bucket_name     = "jarvis-research-prod-airflow-logs"
  scratch_bucket_name         = "jarvis-research-prod-scratch"
  backup_bucket_name          = "jarvis-research-prod-backup"
  vpc_id                      = "vpc-12345678"
  private_subnet_ids          = ["subnet-12345678"]
  workload_egress_cidr_blocks = ["10.0.0.0/8"]
}

run "control_dispatch_allows_only_the_named_definition_family_with_environment_tags" {
  command = apply
  assert {
    condition = (
      data.aws_iam_policy_document.control_batch.statement[0].actions == toset(["batch:SubmitJob"]) &&
      data.aws_iam_policy_document.control_batch.statement[0].resources == toset([
        aws_batch_job_queue.research.arn,
        "arn:aws:batch:us-east-1:123456789012:job-definition/${var.batch_job_name}",
        "arn:aws:batch:us-east-1:123456789012:job-definition/${var.batch_job_name}:*",
        "arn:aws:batch:us-east-1:123456789012:job/*",
      ]) &&
      one(data.aws_iam_policy_document.control_batch.statement[0].condition).test == "StringEquals" &&
      one(data.aws_iam_policy_document.control_batch.statement[0].condition).variable == "aws:RequestTag/environment" &&
      one(one(data.aws_iam_policy_document.control_batch.statement[0].condition).values) == var.env &&
      { for item in data.aws_iam_policy_document.control_batch.statement[1].condition : item.variable => one(item.values) } == {
        "aws:RequestTag/environment"  = var.env
        "aws:ResourceTag/environment" = var.env
      } &&
      one(data.aws_iam_policy_document.control_batch.statement[3].condition).variable == "aws:ResourceTag/environment" &&
      one(one(data.aws_iam_policy_document.control_batch.statement[3].condition).values) == var.env
    )
    error_message = "Control dispatch needs both forms of its one Batch definition family while relabel/cancel/terminate stay environment scoped."
  }
}

run "batch_preserves_shared_admission_and_execution_contract" {
  command = apply

  assert {
    condition = (
      jsondecode(aws_batch_job_definition.research.container_properties).image == var.application_image &&
      jsondecode(aws_batch_job_definition.research.container_properties).runtimePlatform.cpuArchitecture == "X86_64" &&
      jsondecode(aws_batch_job_definition.research.container_properties).networkConfiguration.assignPublicIp == "DISABLED" &&
      jsondecode(aws_batch_job_definition.research.container_properties).resourceRequirements == [
        { type = "VCPU", value = "2" }, { type = "MEMORY", value = "8192" }
      ] &&
      aws_batch_job_definition.research.timeout[0].attempt_duration_seconds == 3630 &&
      aws_batch_job_definition.research.retry_strategy[0].attempts == 1 &&
      aws_batch_compute_environment.fargate.compute_resources[0].max_vcpus == 8
    )
    error_message = "AWS worker must use the accepted image, private networking and catalog execution envelope."
  }
  assert {
    condition = (
      jsondecode(output.resource_admission_profile).initialize == false &&
      jsondecode(output.resource_admission_profile).state.plugin == "postgresql" &&
      jsondecode(output.resource_admission_profile).state.sslmode == "verify-full" &&
      jsondecode(output.resource_admission_profile).state.sslrootcert == var.resource_admission.sslrootcert &&
      jsondecode(output.resource_admission_profile).state.secret_id == var.resource_admission.secret_arn &&
      jsondecode(output.resource_admission_profile).state.secret_region == var.region &&
      one([for entry in jsondecode(aws_batch_job_definition.research.container_properties).environment : entry.value if entry.name == "RP_RESOURCE_CONFIG"]) == output.resource_admission_profile &&
      aws_iam_role_policy.job_admission.role == aws_iam_role.roles["job"].id &&
      data.aws_iam_policy_document.job_admission.statement[0].actions == toset(["secretsmanager:GetSecretValue"]) &&
      data.aws_iam_policy_document.job_admission.statement[0].resources == toset([var.resource_admission.secret_arn])
    )
    error_message = "The controller and worker must share a verified PostgreSQL profile with only the exact job secret permission."
  }
}

run "dependent_dispatch_tagging_keeps_job_relabel_and_metadata_boundaries" {
  command = apply
  assert {
    condition = (
      data.aws_iam_policy_document.control_batch.statement[6].sid == "DispatchDefinitionFamilyTags" &&
      data.aws_iam_policy_document.control_batch.statement[6].actions == toset(["batch:TagResource"]) &&
      data.aws_iam_policy_document.control_batch.statement[6].resources == toset(["arn:aws:batch:us-east-1:123456789012:job-definition/${var.batch_job_name}"]) &&
      data.aws_iam_policy_document.control_batch.statement[7].sid == "DispatchKnownResourceTags" &&
      data.aws_iam_policy_document.control_batch.statement[7].resources == toset([
        aws_batch_job_queue.research.arn,
        "arn:aws:batch:us-east-1:123456789012:job-definition/${var.batch_job_name}:*",
      ]) &&
      alltrue([for index in [6, 7] :
        one([for item in data.aws_iam_policy_document.control_batch.statement[index].condition : one(item.values) if item.variable == "aws:RequestTag/environment"]) == var.env &&
        one([for item in data.aws_iam_policy_document.control_batch.statement[index].condition : item.test if item.variable == "aws:TagKeys"]) == "ForAllValues:StringEquals" &&
        toset(one([for item in data.aws_iam_policy_document.control_batch.statement[index].condition : item.values if item.variable == "aws:TagKeys"])) == toset(["environment", "resource_class", "resource_policy", "cost_project", "cost_owner"])
      ]) &&
      one([for item in data.aws_iam_policy_document.control_batch.statement[7].condition : one(item.values) if item.variable == "aws:ResourceTag/Environment"]) == var.env &&
      data.aws_iam_policy_document.control_batch.statement[1].resources == toset(["arn:aws:batch:us-east-1:123456789012:job/*"]) &&
      { for item in data.aws_iam_policy_document.control_batch.statement[1].condition : item.variable => one(item.values) } == {
        "aws:RequestTag/environment"  = var.env
        "aws:ResourceTag/environment" = var.env
      }
    )
    error_message = "Dependent tagging must stay in the named dispatch metadata with cost keys only; job relabel boundaries must remain unchanged."
  }
}

run "customer_key_access_is_bound_to_the_ledger_secret" {
  command = apply
  variables {
    resource_admission = {
      host               = "admission.example.invalid"
      database           = "admission"
      user               = "jarvis_writer"
      secret_arn         = "arn:aws:secretsmanager:us-east-1:123456789012:secret:stage-admission-ABC123"
      sslrootcert        = "/etc/jarvis/admission/server-ca.pem"
      secret_kms_key_arn = "arn:aws:kms:us-east-1:123456789012:key/11111111-1111-1111-1111-111111111111"
    }
  }
  assert {
    condition = (
      data.aws_iam_policy_document.job_admission.statement[1].actions == toset(["kms:Decrypt"]) &&
      data.aws_iam_policy_document.job_admission.statement[1].resources == toset([var.resource_admission.secret_kms_key_arn]) &&
      { for item in data.aws_iam_policy_document.job_admission.statement[1].condition : item.variable => one(item.values) } == {
        "kms:ViaService"                  = "secretsmanager.us-east-1.amazonaws.com"
        "kms:EncryptionContext:SecretARN" = var.resource_admission.secret_arn
      }
    )
    error_message = "Optional KMS decrypt must be scoped to Secrets Manager and the one ledger secret."
  }
}

run "mutable_worker_image_is_rejected" {
  command = plan
  variables {
    application_image = "123456789012.dkr.ecr.us-east-1.amazonaws.com/research/base:latest"
  }
  expect_failures = [var.application_image]
}

run "worker_image_from_another_region_is_rejected" {
  command = plan
  variables {
    application_image = "123456789012.dkr.ecr.us-west-2.amazonaws.com/research/base@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
  }
  expect_failures = [aws_batch_job_definition.research]
}

run "ledger_secret_from_another_account_is_rejected" {
  command = plan
  variables {
    resource_admission = {
      host        = "admission.example.invalid"
      database    = "admission"
      user        = "jarvis_writer"
      secret_arn  = "arn:aws:secretsmanager:us-east-1:999999999999:secret:admission-ABC123"
      sslrootcert = "/etc/jarvis/admission/server-ca.pem"
    }
  }
  expect_failures = [aws_batch_job_definition.research]
}

run "relative_ca_path_is_rejected" {
  command = plan
  variables {
    resource_admission = {
      host        = "admission.example.invalid"
      database    = "admission"
      user        = "jarvis_writer"
      secret_arn  = "arn:aws:secretsmanager:us-east-1:123456789012:secret:admission-ABC123"
      sslrootcert = "../server-ca.pem"
    }
  }
  expect_failures = [var.resource_admission]
}

run "database_secret_grants_are_explicit_and_role_scoped" {
  command = apply
  variables {
    data_access_secret_arns_by_role = {
      feed = ["arn:aws:secretsmanager:us-east-1:123456789012:secret:approved-reader-ABC123"]
    }
  }
  assert {
    condition = (
      length(aws_iam_role_policy.database_sources) == 1 &&
      aws_iam_role_policy.database_sources["feed"].role == aws_iam_role.roles["feed"].id &&
      data.aws_iam_policy_document.database_sources["feed"].statement[0].resources == toset(["arn:aws:secretsmanager:us-east-1:123456789012:secret:approved-reader-ABC123"]) &&
      data.aws_iam_policy_document.control_verification.statement[0].resources == toset(["${aws_s3_bucket.data.arn}/integration/*"])
    )
    error_message = "Database secrets must remain opt-in per role, and control verification must stay in synthetic outputs."
  }
}

run "storage_boundaries_are_private_and_distinct" {
  command = apply

  assert {
    condition = (
      aws_s3_bucket.data.bucket == "jarvis-research-prod-data" &&
      aws_s3_bucket.storage["airflow_logs"].bucket == "jarvis-research-prod-airflow-logs" &&
      aws_s3_bucket.storage["scratch"].bucket == "jarvis-research-prod-scratch" &&
      aws_s3_bucket.storage["backup"].bucket == "jarvis-research-prod-backup"
    )
    error_message = "AWS must provision separate data, log, scratch, and backup buckets."
  }

  assert {
    condition = (
      aws_ecr_repository.images[0].image_tag_mutability == "IMMUTABLE" &&
      alltrue([for key in values(aws_kms_key.storage) : key.enable_key_rotation]) &&
      one(aws_s3_bucket_server_side_encryption_configuration.data.rule).apply_server_side_encryption_by_default[0].sse_algorithm == "aws:kms" &&
      alltrue([for boundary in values(aws_s3_bucket_server_side_encryption_configuration.storage) :
        one(boundary.rule).apply_server_side_encryption_by_default[0].sse_algorithm == "aws:kms"
      ]) &&
      aws_instance.control.metadata_options[0].http_tokens == "required" &&
      aws_instance.feed.metadata_options[0].http_tokens == "required" &&
      aws_instance.notebook.metadata_options[0].http_tokens == "required"
    )
    error_message = "AWS storage, images, and instance metadata must use the hardened production defaults."
  }

  assert {
    condition = (
      aws_s3_bucket_public_access_block.data.block_public_acls &&
      aws_s3_bucket_public_access_block.data.block_public_policy &&
      aws_s3_bucket_public_access_block.data.ignore_public_acls &&
      aws_s3_bucket_public_access_block.data.restrict_public_buckets &&
      alltrue(flatten([
        for boundary in values(aws_s3_bucket_public_access_block.storage) : [
          boundary.block_public_acls,
          boundary.block_public_policy,
          boundary.ignore_public_acls,
          boundary.restrict_public_buckets,
        ]
      ]))
    )
    error_message = "Every S3 boundary must block all forms of public access."
  }

  assert {
    condition = (
      aws_s3_bucket_versioning.data.versioning_configuration[0].status == "Enabled" &&
      aws_s3_bucket_versioning.storage["airflow_logs"].versioning_configuration[0].status == "Suspended" &&
      aws_s3_bucket_versioning.storage["scratch"].versioning_configuration[0].status == "Suspended" &&
      aws_s3_bucket_versioning.storage["backup"].versioning_configuration[0].status == "Enabled"
    )
    error_message = "Durable data and backup storage must be versioned while operational storage is not."
  }

  assert {
    condition = (
      output.storage_lifecycle_policy.policy_version == "1" &&
      output.storage_lifecycle_policy.raw.transition_after_days == 90 &&
      !output.storage_lifecycle_policy.raw.delete_current &&
      output.storage_lifecycle_policy.noncurrent_data_versions.retained_count == 3 &&
      output.storage_lifecycle_policy.noncurrent_data_versions.minimum_age_days == 30 &&
      output.storage_lifecycle_policy.airflow_logs.delete_after_days == 90 &&
      output.storage_lifecycle_policy.scratch.delete_after_days == 14 &&
      output.storage_lifecycle_policy.backup.delete_after_days == null &&
      one(aws_s3_bucket_lifecycle_configuration.scratch.rule).expiration[0].days == 14 &&
      one(flatten([
        for rule in aws_s3_bucket_lifecycle_configuration.data.rule : [
          for expiration in rule.noncurrent_version_expiration : expiration.newer_noncurrent_versions
        ]
      ])) == 3
    )
    error_message = "AWS must enforce the approved raw, version, log, scratch, and backup lifecycle policy."
  }

  assert {
    condition = (
      aws_iam_role_policy.control_logs.role == aws_iam_role.roles["control"].id &&
      aws_iam_role_policy.job_data.role == aws_iam_role.roles["job"].id &&
      aws_iam_role_policy.feed_data.role == aws_iam_role.roles["feed"].id &&
      aws_iam_role_policy.notebook_data.role == aws_iam_role.roles["notebook"].id &&
      aws_iam_role_policy.job_scratch.role == aws_iam_role.roles["job"].id &&
      aws_iam_role_policy.notebook_scratch.role == aws_iam_role.roles["notebook"].id
    )
    error_message = "Storage policies must attach only to their intended workload roles."
  }

  assert {
    condition = (
      toset(keys(output.storage_locations)) == toset(["data", "airflow_logs", "scratch", "backup"]) &&
      length(output.storage_contract.backup.workload_access) == 0 &&
      toset(keys(output.storage_contract.data.workload_access)) == toset(["control", "job", "feed", "notebook"]) &&
      toset(keys(output.storage_contract.airflow_logs.workload_access)) == toset(["control"]) &&
      toset(keys(output.storage_contract.scratch.workload_access)) == toset(["job", "notebook"])
    )
    error_message = "The AWS storage contract must expose the intended workload boundary and no backup runtime access."
  }
}

run "duplicate_storage_boundaries_are_rejected" {
  command = plan

  variables {
    backup_bucket_name = "jarvis-research-prod-data"
  }

  expect_failures = [aws_s3_bucket.data]
}

run "stack_owned_notebook_efs_is_encrypted_scoped_and_backed_up" {
  command = apply

  variables {
    enable_notebook_efs = true
  }

  assert {
    condition = (
      aws_efs_file_system.notebooks[0].encrypted &&
      aws_efs_backup_policy.notebooks[0].backup_policy[0].status == "ENABLED" &&
      one([for rule in aws_security_group.notebook.egress : rule.to_port if rule.to_port == 2049]) == 2049 &&
      aws_vpc_security_group_ingress_rule.notebook_efs_primary[0].referenced_security_group_id == aws_security_group.notebook.id &&
      aws_efs_access_point.notebooks[0].posix_user[0].uid == 50000 &&
      aws_efs_access_point.notebooks[0].root_directory[0].path == "/teams/${var.env}/research" &&
      output.notebook_efs.transport_encryption_required &&
      output.notebook_efs.iam_authorization_required &&
      output.notebook_efs.backup_managed_by_this_stack &&
      !output.notebook_efs.shared_environment
    )
    error_message = "Stack-owned EFS must be encrypted, access-point scoped, IAM authorized, and backed up."
  }
}

run "shared_notebook_efs_without_approval_is_rejected" {
  command = plan

  variables {
    enable_notebook_efs                         = true
    notebook_efs_file_system_id                 = "fs-0123456789abcdef0"
    notebook_efs_access_point_id                = "fsap-0123456789abcdef0"
    notebook_efs_mount_target_security_group_id = "sg-0123456789abcdef0"
  }

  expect_failures = [check.shared_notebook_efs_requires_approval]
}

run "shared_notebook_efs_records_approval" {
  command = apply

  variables {
    enable_notebook_efs                         = true
    notebook_efs_file_system_id                 = "fs-0123456789abcdef0"
    notebook_efs_access_point_id                = "fsap-0123456789abcdef0"
    notebook_efs_mount_target_security_group_id = "sg-0123456789abcdef0"
    notebook_efs_shared_environment_approval    = "DATA-123"
    notebook_efs_shared_backup_reference        = "aws-backup-plan/notebooks"
  }

  assert {
    condition = (
      output.notebook_efs.shared_environment &&
      output.notebook_efs.sharing_approval == "DATA-123" &&
      output.notebook_efs.backup_reference == "aws-backup-plan/notebooks" &&
      strcontains(output.notebook_efs.fstab_entry, "tls,iam") &&
      strcontains(output.notebook_efs.fstab_entry, "accesspoint=fsap-0123456789abcdef0")
    )
    error_message = "Shared EFS must retain approval and its TLS/IAM mount contract."
  }
}

run "governed_analysis_defaults" {
  command = apply
  assert {
    condition = (
      length(aws_security_group.notebook.egress) == 0 &&
      alltrue([for rule in data.aws_iam_policy_document.notebook_data_deny.statement : rule.effect == "Deny"])
    )
    error_message = "Notebook defaults must revoke outbound routes and explicitly deny market-file access."
  }
}

run "governed_analysis_approved_endpoint" {
  command = apply
  variables {
    notebook_egress = [{ cidr = "10.1.2.3/32", protocol = "tcp", port = 5432 }]
  }
  assert {
    condition = (
      length(aws_security_group.notebook.egress) == 1 &&
      one(aws_security_group.notebook.egress).from_port == 5432 &&
      toset(one(aws_security_group.notebook.egress).cidr_blocks) == toset(["10.1.2.3/32"])
    )
    error_message = "Notebook egress must match the approved database endpoint."
  }
}

run "governed_analysis_world_route_rejected" {
  command = plan
  variables {
    notebook_egress = [{ cidr = "0.0.0.0/0", protocol = "tcp", port = 443 }]
  }
  expect_failures = [var.notebook_egress]
}

run "research_target_is_separate_and_bounded" {
  command = apply
  variables {
    research_artifact_name       = "jarvis-dev-research-reports"
    research_application_image   = "example.dkr.ecr.us-east-1.amazonaws.com/research@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
    research_runtime_environment = { RP_ANALYSIS_CONFIG = "reviewed-analysis", RP_RESOURCE_CONFIG = "reviewed-budget" }
    enable_notebook_efs          = true
  }
  assert {
    condition = (aws_s3_bucket_versioning.research[0].versioning_configuration[0].status == "Enabled" &&
      aws_batch_job_definition.research_analysis[0].retry_strategy[0].attempts == 1 &&
      jsondecode(aws_batch_job_definition.research_analysis[0].container_properties).jobRoleArn == aws_iam_role.roles["research"].arn &&
      aws_instance.notebook.ami == var.notebook_ami_id &&
      length(aws_cloudwatch_metric_alarm.notebook_efs_throughput) == 1 &&
      length(aws_iam_role_policy.research_execute) == 1
    )
    error_message = "Research needs separate storage/identity, immutable host image, metrics and bounded retries."
  }
}
run "research_artifact_boundary_collision_rejected" {
  command = plan
  variables { research_artifact_name = "jarvis-research-prod-data" }
  expect_failures = [aws_s3_bucket.research]
}

run "shared_admission_covers_governed_actors_without_owner_credentials" {
  command = plan
  assert {
    condition = (
      toset(keys(aws_iam_role_policy.shared_admission)) == toset(["control", "research", "notebook"]) &&
      alltrue([for actor, policy in aws_iam_role_policy.shared_admission : policy.role == aws_iam_role.roles[actor].id]) &&
      data.aws_iam_policy_document.job_admission.statement[0].actions == toset(["secretsmanager:GetSecretValue"]) &&
      data.aws_iam_policy_document.job_admission.statement[0].resources == toset([var.resource_admission.secret_arn]) &&
      toset(output.worker_security_group_ids) == toset([aws_security_group.control.id, aws_security_group.batch.id, aws_security_group.notebook.id])
    )
    error_message = "Governed actors need only the shared writer secret and private ledger network; owner secrets remain excluded."
  }
}

run "managed_source_and_isolated_ledger_credentials_keep_distinct_role_grants" {
  command = apply
  variables {
    data_access_secret_arns_by_role = {
      job = ["arn:aws:secretsmanager:us-east-1:123456789012:secret:approved-external-ABC123"]
    }
    data_access_secret_names_by_role = {
      job      = ["research-prod/data-access/source-reader", "research-prod/data-access/quota-writer"]
      feed     = ["research-prod/data-access/source-reader"]
      notebook = ["research-prod/data-access/source-reader"]
      research = ["research-prod/data-access/source-reader"]
    }
  }
  assert {
    condition = (
      length(aws_secretsmanager_secret.database_sources) == 2 &&
      toset(keys(aws_iam_role_policy.database_sources)) == toset(["job", "feed", "notebook", "research"]) &&
      data.aws_iam_policy_document.database_sources["job"].statement[0].resources == toset([
        aws_secretsmanager_secret.database_sources["research-prod/data-access/source-reader"].arn,
        aws_secretsmanager_secret.database_sources["research-prod/data-access/quota-writer"].arn,
        "arn:aws:secretsmanager:us-east-1:123456789012:secret:approved-external-ABC123",
      ]) &&
      alltrue([for actor in ["feed", "notebook", "research"] :
        data.aws_iam_policy_document.database_sources[actor].statement[0].resources == toset([aws_secretsmanager_secret.database_sources["research-prod/data-access/source-reader"].arn])
      ]) &&
      alltrue([for document in values(data.aws_iam_policy_document.database_sources) :
        document.statement[0].actions == toset(["secretsmanager:GetSecretValue"])
      ])
    )
    error_message = "Source readers must never inherit another role's isolated quota credential or extra secret actions."
  }
}

run "managed_source_foreign_namespace_rejected" {
  command = plan
  variables { data_access_secret_names_by_role = { job = ["research-stage/data-access/source-reader"] } }
  expect_failures = [var.data_access_secret_names_by_role]
}

run "managed_source_unintended_control_role_rejected" {
  command = plan
  variables { data_access_secret_names_by_role = { control = ["research-prod/data-access/source-reader"] } }
  expect_failures = [var.data_access_secret_names_by_role]
}

run "managed_source_empty_grant_rejected" {
  command = plan
  variables { data_access_secret_names_by_role = { job = [] } }
  expect_failures = [var.data_access_secret_names_by_role]
}
