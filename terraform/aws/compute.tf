data "aws_ami" "qualified" {
  for_each = { control = var.control_ami_id, feed = var.feed_ami_id, notebook = var.notebook_ami_id }
  owners   = [data.aws_caller_identity.current.account_id]
  filter {
    name   = "image-id"
    values = [each.value]
  }
  lifecycle {
    postcondition {
      condition     = self.architecture == (var.application_cpu_architecture == "ARM64" ? "arm64" : "x86_64")
      error_message = "The account-owned host AMI must match the accepted application architecture."
    }
  }
}

locals {
  # Docker only. `ctl deploy` does the rest -- a user-data script that also
  # deploys the app creates two competing deploy paths.
  user_data = <<-EOT
    #!/bin/bash
    set -euo pipefail
    command -v docker
    docker compose version
    command -v amazon-ssm-agent
    command -v aws
    mkdir -p /opt/research
  EOT
}

resource "aws_security_group" "control" {
  name        = "${local.name_prefix}-control"
  description = "Egress only; access via SSM"
  vpc_id      = var.vpc_id
  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = var.workload_egress_cidr_blocks
  }
  dynamic "egress" {
    for_each = toset(var.storage_gateway_prefix_list_ids)
    content {
      from_port       = 443
      to_port         = 443
      protocol        = "tcp"
      prefix_list_ids = [egress.value]
    }
  }
}

resource "aws_security_group" "notebook" {
  name        = "${local.name_prefix}-notebook"
  description = "Notebook host egress; administrative access is through SSM"
  vpc_id      = var.vpc_id

  # Explicit [] revokes legacy allow-all rules when the approved list is empty.
  egress = concat([for rule in var.notebook_egress : {
    description      = "Approved analysis endpoint"
    from_port        = rule.port
    to_port          = rule.port
    protocol         = rule.protocol
    cidr_blocks      = [rule.cidr]
    ipv6_cidr_blocks = []
    prefix_list_ids  = []
    security_groups  = []
    self             = false
    }], [for prefix in var.storage_gateway_prefix_list_ids : {
    description      = "Private S3 gateway; IAM still denies market files"
    from_port        = 443
    to_port          = 443
    protocol         = "tcp"
    cidr_blocks      = []
    ipv6_cidr_blocks = []
    prefix_list_ids  = [prefix]
    security_groups  = []
    self             = false
    }], var.enable_notebook_efs ? [{
    description      = "NFS to the approved notebook EFS mount targets"
    from_port        = 2049
    to_port          = 2049
    protocol         = "tcp"
    cidr_blocks      = []
    ipv6_cidr_blocks = []
    prefix_list_ids  = []
    security_groups  = [local.create_notebook_efs ? aws_security_group.notebook_efs[0].id : var.notebook_efs_mount_target_security_group_id]
    self             = false
  }] : [])

}

resource "aws_instance" "control" {
  ami                         = data.aws_ami.qualified["control"].id
  instance_type               = var.control_instance_type
  subnet_id                   = var.private_subnet_ids[0]
  vpc_security_group_ids      = [aws_security_group.control.id]
  iam_instance_profile        = aws_iam_instance_profile.roles["control"].name
  user_data                   = local.user_data
  associate_public_ip_address = false
  disable_api_termination     = true

  metadata_options {
    http_endpoint               = "enabled"
    http_tokens                 = "required"
    http_put_response_hop_limit = 2
  }

  root_block_device {
    volume_size = 30
    encrypted   = true
  }

  tags = { Name = "${local.name_prefix}-control", Role = "control" }
}

resource "aws_instance" "feed" {
  ami                         = data.aws_ami.qualified["feed"].id
  instance_type               = var.feed_instance_type
  subnet_id                   = var.private_subnet_ids[0]
  vpc_security_group_ids      = [aws_security_group.control.id]
  iam_instance_profile        = aws_iam_instance_profile.roles["feed"].name
  user_data                   = local.user_data
  associate_public_ip_address = false
  disable_api_termination     = true

  metadata_options {
    http_endpoint               = "enabled"
    http_tokens                 = "required"
    http_put_response_hop_limit = 2
  }

  root_block_device {
    volume_size = 30
    encrypted   = true
  }

  tags = { Name = "${local.name_prefix}-feed", Role = "feed" }
}

resource "aws_instance" "notebook" {
  ami                         = data.aws_ami.qualified["notebook"].id
  instance_type               = var.notebook_instance_type
  subnet_id                   = var.private_subnet_ids[0]
  vpc_security_group_ids      = [aws_security_group.notebook.id]
  iam_instance_profile        = aws_iam_instance_profile.roles["notebook"].name
  associate_public_ip_address = false
  disable_api_termination     = true

  metadata_options {
    http_endpoint               = "enabled"
    http_tokens                 = "required"
    http_put_response_hop_limit = 2
  }

  root_block_device {
    volume_size = 200
    encrypted   = true
  }

  tags = { Name = "${local.name_prefix}-notebook", Role = "notebook" }

}
