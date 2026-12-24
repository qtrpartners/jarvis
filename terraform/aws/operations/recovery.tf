variable "vpc_id" { type = string }
variable "control_security_group" { type = string }
variable "notebook_volume" { type = string }
variable "notebook_snapshot_time" {
  type    = string
  default = "06:00"
  validation {
    condition     = can(regex("^([01][0-9]|2[0-3]):[0-5][0-9]$", var.notebook_snapshot_time))
    error_message = "Choose the reviewed daily UTC snapshot time in HH:MM form."
  }
}

resource "aws_security_group" "recovery_sql" {
  name        = "${local.prefix}-recovery-sql"
  description = "Isolated SQL restore; operator connection through private control only"
  vpc_id      = var.vpc_id
  ingress {
    cidr_blocks      = []
    ipv6_cidr_blocks = []
    protocol         = "tcp"
    from_port        = 5432
    to_port          = 5432
    security_groups  = [var.control_security_group]
  }
  egress = []
}
resource "aws_ec2_tag" "notebook_backup" {
  resource_id = var.notebook_volume
  key         = "JarvisNotebookBackup"
  value       = var.environment
}
data "aws_iam_policy_document" "backup_trust" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["dlm.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [var.account_id]
    }
    condition {
      test     = "ArnLike"
      variable = "aws:SourceArn"
      values   = ["arn:aws:dlm:${var.region}:${var.account_id}:policy/*"]
    }
  }
}
resource "aws_iam_role" "notebook_backup" {
  name               = "${local.prefix}-notebook-backup"
  assume_role_policy = data.aws_iam_policy_document.backup_trust.json
}
resource "aws_iam_role_policy_attachment" "notebook_backup" {
  role       = aws_iam_role.notebook_backup.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSDataLifecycleManagerServiceRole"
}
resource "aws_dlm_lifecycle_policy" "notebook" {
  description        = "${local.prefix} daily encrypted notebook volume snapshots seven retained"
  execution_role_arn = aws_iam_role.notebook_backup.arn
  state              = "ENABLED"
  policy_details {
    resource_types = ["VOLUME"]
    target_tags    = { JarvisNotebookBackup = var.environment }
    schedule {
      name = "daily-notebook"
      create_rule {
        interval      = 24
        interval_unit = "HOURS"
        times         = [var.notebook_snapshot_time]
      }
      retain_rule { count = 7 }
      copy_tags   = true
      tags_to_add = { Environment = var.environment, purpose = "notebook_recovery" }
    }
  }
  depends_on = [aws_iam_role_policy_attachment.notebook_backup, aws_ec2_tag.notebook_backup]
}
output "recovery" {
  value = {
    sql_security_group                  = aws_security_group.recovery_sql.id
    notebook_volume                     = var.notebook_volume
    notebook_snapshot_policy            = aws_dlm_lifecycle_policy.notebook.id
    notebook_snapshot_retention_count   = 7
    source_databases                    = var.databases
    source_database_credentials_changed = false
    live_restore_qualified              = false
  }
}
