terraform {
  required_version = ">= 1.13, < 2.0"
  required_providers {
    aws    = { source = "hashicorp/aws", version = "~> 5.0" }
    random = { source = "hashicorp/random", version = "~> 3.6" }
  }
  backend "s3" {
    key          = "jarvis/stage/platform.tfstate"
    encrypt      = true
    use_lockfile = true
  }
}
variable "configuration" {
  type        = any
  nullable    = false
  description = "Reviewed non-secret inputs; terraform/aws/environment validates the typed contract."
}
provider "aws" {
  region              = var.configuration.region
  allowed_account_ids = [var.configuration.account_id]
  # The dedicated operations root owns only this notebook-volume backup tag.
  ignore_tags { keys = ["JarvisNotebookBackup"] }
  default_tags {
    tags = { Application = "jarvis", Environment = "stage", ManagedBy = "terraform" }
  }
}
module "environment" {
  source        = "../../../aws/environment"
  env           = "stage"
  configuration = var.configuration
}
