resource "aws_db_subnet_group" "airflow" {
  name       = "${local.name_prefix}-airflow"
  subnet_ids = var.private_subnet_ids
}

resource "aws_security_group" "db" {
  name        = "${local.name_prefix}-db"
  description = "Postgres from the control node only"
  vpc_id      = var.vpc_id

  ingress {
    from_port       = 5432
    to_port         = 5432
    protocol        = "tcp"
    security_groups = [aws_security_group.control.id]
  }
}

resource "aws_db_instance" "airflow" {
  identifier     = "${local.name_prefix}-airflow"
  engine         = "postgres"
  engine_version = var.postgres_engine_version
  instance_class = var.db_instance_class

  allocated_storage     = 20
  max_allocated_storage = 100
  storage_encrypted     = true

  db_name                     = "airflow"
  username                    = "airflow_owner"
  manage_master_user_password = true
  storage_type                = "gp3"
  multi_az                    = var.env == "prod"
  ca_cert_identifier          = var.rds_ca_cert_identifier
  auto_minor_version_upgrade  = false

  db_subnet_group_name   = aws_db_subnet_group.airflow.name
  vpc_security_group_ids = [aws_security_group.db.id]
  publicly_accessible    = false

  backup_retention_period   = 7
  backup_window             = "07:00-08:00"
  skip_final_snapshot       = false
  final_snapshot_identifier = "${local.name_prefix}-airflow-final"

  # Airflow metadata is recoverable by rebuilding; the data bucket is not. This
  # stops an accidental destroy losing task history.
  deletion_protection = true
}

resource "aws_secretsmanager_secret" "airflow_config" {
  for_each                = toset(["sql_alchemy_conn", "fernet_key", "jwt_secret", "ui_passwords"])
  name                    = "${local.name_prefix}/airflow-config/${each.value}"
  recovery_window_in_days = 30
}

output "runtime_secret_contract" {
  value = {
    airflow_config_prefix    = "${local.name_prefix}/airflow-config"
    airflow_sql_alchemy_conn = { secret_id = aws_secretsmanager_secret.airflow_config["sql_alchemy_conn"].arn }
    airflow_fernet_key       = { secret_id = aws_secretsmanager_secret.airflow_config["fernet_key"].arn }
    airflow_jwt_secret       = { secret_id = aws_secretsmanager_secret.airflow_config["jwt_secret"].arn }
    airflow_ui_passwords     = { secret_id = aws_secretsmanager_secret.airflow_config["ui_passwords"].arn }
  }
}
output "metadata_initialization_contract" {
  value = {
    master_secret_arn = aws_db_instance.airflow.master_user_secret[0].secret_arn
    runtime_secrets   = { for key, secret in aws_secretsmanager_secret.airflow_config : key => secret.arn }
    host              = aws_db_instance.airflow.address
    database          = "airflow"
    owner             = "airflow_owner"
    writer            = "airflow"
    region            = var.region
    sslmode           = "verify-full"
    sslrootcert       = var.resource_admission.sslrootcert
  }
}
