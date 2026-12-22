terraform {
  required_version = ">= 1.13, < 2.0"
  required_providers {
    aws    = { source = "hashicorp/aws", version = "~> 5.0" }
    random = { source = "hashicorp/random", version = "~> 3.6" }
  }
}

data "aws_caller_identity" "current" {}

locals {
  name_prefix          = coalesce(var.name_prefix, "research-${var.env}")
  image_repository_url = "${data.aws_caller_identity.current.account_id}.dkr.ecr.${var.region}.${data.aws_partition.current.dns_suffix}/${var.image_repository_name}"
  common_tags = {
    Environment = var.env
    Component   = "research-platform"
    ManagedBy   = "terraform"
  }
}

resource "aws_ecr_repository" "images" {
  count                = var.manage_image_repository ? 1 : 0
  name                 = var.image_repository_name
  image_tag_mutability = "IMMUTABLE"
  image_scanning_configuration {
    scan_on_push = true
  }
}

resource "aws_ecr_lifecycle_policy" "images" {
  count      = var.manage_image_repository ? 1 : 0
  repository = aws_ecr_repository.images[0].name
  policy = jsonencode({
    rules = [{
      rulePriority = 1
      description  = "Keep the last 30 images"
      selection    = { tagStatus = "any", countType = "imageCountMoreThan", countNumber = 30 }
      action       = { type = "expire" }
    }]
  })
}

moved {
  from = aws_ecr_repository.images
  to   = aws_ecr_repository.images[0]
}
moved {
  from = aws_ecr_lifecycle_policy.images
  to   = aws_ecr_lifecycle_policy.images[0]
}
