terraform {
  required_version = ">= 1.13, < 2.0"
  required_providers { aws = { source = "hashicorp/aws", version = "~> 5.0" } }
}
variable "env" { type = string }
variable "vpc_id" { type = string }
variable "private_subnet_ids" { type = list(string) }
variable "worker_security_group_ids" { type = list(string) }
variable "instance_class" { type = string }
variable "engine_version" { type = string }
variable "ca_cert_identifier" { type = string }
variable "sslrootcert" { type = string }
variable "region" { type = string }

resource "aws_security_group" "ledger" {
  name   = "jarvis-${var.env}-admission"
  vpc_id = var.vpc_id
  ingress {
    from_port       = 5432
    to_port         = 5432
    protocol        = "tcp"
    security_groups = var.worker_security_group_ids
  }
  egress = []
}
resource "aws_db_subnet_group" "ledger" {
  name       = "jarvis-${var.env}-admission"
  subnet_ids = var.private_subnet_ids
}
resource "aws_db_parameter_group" "ledger" {
  name   = "jarvis-${var.env}-admission-tls"
  family = "postgres16"
  # Match AWS read-back for a newly attached group; implicit "immediate"
  # otherwise leaves perpetual plan drift even when TLS is on and in sync.
  parameter {
    name         = "rds.force_ssl"
    value        = "1"
    apply_method = "pending-reboot"
  }
}
resource "aws_db_instance" "ledger" {
  identifier                  = "jarvis-${var.env}-admission"
  engine                      = "postgres"
  engine_version              = var.engine_version
  instance_class              = var.instance_class
  db_name                     = "admission"
  username                    = "admission_owner"
  manage_master_user_password = true
  allocated_storage           = 20
  max_allocated_storage       = 40
  storage_type                = "gp3"
  storage_encrypted           = true
  multi_az                    = var.env == "prod"
  publicly_accessible         = false
  deletion_protection         = true
  backup_retention_period     = var.env == "prod" ? 14 : 7
  backup_window               = "07:00-08:00"
  maintenance_window          = "sun:08:00-sun:09:00"
  auto_minor_version_upgrade  = false
  ca_cert_identifier          = var.ca_cert_identifier
  db_subnet_group_name        = aws_db_subnet_group.ledger.name
  vpc_security_group_ids      = [aws_security_group.ledger.id]
  parameter_group_name        = aws_db_parameter_group.ledger.name
  skip_final_snapshot         = false
  final_snapshot_identifier   = "jarvis-${var.env}-admission-final"
}
resource "aws_secretsmanager_secret" "writer" {
  name                    = "jarvis-${var.env}/admission-writer"
  recovery_window_in_days = 30
  # No version or credential bytes in Terraform state. Owner initialization
  # creates the DML-only writer and publishes password-only JSON separately.
}
output "profile" {
  value = {
    host        = aws_db_instance.ledger.address
    database    = "admission"
    user        = "admission_writer"
    secret_arn  = aws_secretsmanager_secret.writer.arn
    sslrootcert = var.sslrootcert
  }
}
output "initialization_contract" {
  value = {
    master_secret_arn = aws_db_instance.ledger.master_user_secret[0].secret_arn
    writer_secret_arn = aws_secretsmanager_secret.writer.arn
    host              = aws_db_instance.ledger.address
    database          = "admission"
    owner             = "admission_owner"
    writer            = "admission_writer"
    region            = var.region
    sslrootcert       = var.sslrootcert
    sslmode           = "verify-full"
  }
}
