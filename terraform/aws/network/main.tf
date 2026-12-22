terraform {
  required_version = ">= 1.13, < 2.0"
  required_providers { aws = { source = "hashicorp/aws", version = "~> 5.0" } }
}
variable "env" { type = string }
variable "region" { type = string }
variable "account_id" { type = string }
variable "vpc_cidr" {
  type = string
  validation {
    condition     = can(cidrnetmask(var.vpc_cidr)) && try(tonumber(split("/", var.vpc_cidr)[1]) >= 16 && tonumber(split("/", var.vpc_cidr)[1]) <= 23, false) && (startswith(var.vpc_cidr, "10.") || startswith(var.vpc_cidr, "172.16.") || startswith(var.vpc_cidr, "192.168."))
    error_message = "Use a reviewed private IPv4 network with /16 through /23 prefix."
  }
}
variable "availability_zones" {
  type = list(string)
  validation {
    condition     = length(var.availability_zones) == 2 && length(toset(var.availability_zones)) == 2 && alltrue([for zone in var.availability_zones : startswith(zone, var.region)])
    error_message = "Select two distinct availability zones in this region."
  }
}
variable "storage_bucket_arns" { type = list(string) }

resource "aws_vpc" "private" {
  cidr_block           = var.vpc_cidr
  enable_dns_support   = true
  enable_dns_hostnames = true
  tags                 = { Name = "jarvis-${var.env}" }
}
resource "aws_default_security_group" "closed" {
  vpc_id  = aws_vpc.private.id
  ingress = []
  egress  = []
}
resource "aws_subnet" "private" {
  count                   = 2
  vpc_id                  = aws_vpc.private.id
  availability_zone       = var.availability_zones[count.index]
  cidr_block              = cidrsubnet(var.vpc_cidr, 24 - tonumber(split("/", var.vpc_cidr)[1]), count.index)
  map_public_ip_on_launch = false
}
resource "aws_route_table" "private" {
  vpc_id = aws_vpc.private.id
  # No internet/NAT default route. S3 gateway supplies its service prefix route.
}
resource "aws_route_table_association" "private" {
  count          = 2
  subnet_id      = aws_subnet.private[count.index].id
  route_table_id = aws_route_table.private.id
}
resource "aws_security_group" "endpoints" {
  name   = "jarvis-${var.env}-endpoints"
  vpc_id = aws_vpc.private.id
  ingress {
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = [var.vpc_cidr]
  }
  egress = []
}
data "aws_iam_policy_document" "endpoint" {
  statement {
    actions   = ["*"]
    resources = ["*"]
    principals {
      type        = "*"
      identifiers = ["*"]
    }
    condition {
      test     = "StringEquals"
      variable = "aws:PrincipalAccount"
      values   = [var.account_id]
    }
  }
}
resource "aws_vpc_endpoint" "api" {
  for_each            = toset(["batch", "ecr.api", "ecr.dkr", "logs", "monitoring", "secretsmanager", "ssm", "ssmmessages", "ec2messages", "sts"])
  vpc_id              = aws_vpc.private.id
  service_name        = "com.amazonaws.${var.region}.${each.value}"
  vpc_endpoint_type   = "Interface"
  private_dns_enabled = true
  subnet_ids          = aws_subnet.private[*].id
  security_group_ids  = [aws_security_group.endpoints.id]
  policy              = data.aws_iam_policy_document.endpoint.json
}
data "aws_iam_policy_document" "s3" {
  statement {
    actions   = ["s3:GetObject", "s3:GetObjectVersion", "s3:PutObject", "s3:DeleteObject", "s3:ListBucket", "s3:GetBucketLocation"]
    resources = concat(var.storage_bucket_arns, [for arn in var.storage_bucket_arns : "${arn}/*"])
    principals {
      type        = "*"
      identifiers = ["*"]
    }
    condition {
      test     = "StringEquals"
      variable = "aws:PrincipalAccount"
      values   = [var.account_id]
    }
  }
  statement {
    actions   = ["s3:GetObject"]
    resources = ["arn:aws:s3:::prod-${var.region}-starport-layer-bucket/*"]
    principals {
      type        = "*"
      identifiers = ["*"]
    }
  }
}
resource "aws_vpc_endpoint" "s3" {
  vpc_id            = aws_vpc.private.id
  service_name      = "com.amazonaws.${var.region}.s3"
  vpc_endpoint_type = "Gateway"
  route_table_ids   = [aws_route_table.private.id]
  policy            = data.aws_iam_policy_document.s3.json
}
output "vpc_id" { value = aws_vpc.private.id }
output "subnet_ids" { value = aws_subnet.private[*].id }
output "subnet_cidrs" { value = aws_subnet.private[*].cidr_block }
output "s3_prefix_list_id" { value = aws_vpc_endpoint.s3.prefix_list_id }
output "endpoint_services" { value = keys(aws_vpc_endpoint.api) }
