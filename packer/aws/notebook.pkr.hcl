# Extend an approved immutable ARM64 host AMI with a reviewed EFS utility package.
packer {
  required_version = ">= 1.16.0, < 2.0.0"
  required_plugins {
    amazon = {
      source  = "github.com/hashicorp/amazon"
      version = "= 1.4.0"
    }
  }
}
variable "region" { type = string }
variable "source_ami" {
  type = string
  validation {
    condition     = can(regex("^ami-[0-9a-f]{8,17}$", var.source_ami))
    error_message = "Use an exact approved source AMI, never a latest-image lookup."
  }
}
variable "subnet_id" { type = string }
variable "ssh_username" { type = string }
variable "instance_profile" { type = string }
variable "efs_utils_deb" { type = string }
variable "efs_utils_sha256" {
  type = string
  validation {
    condition     = can(regex("^[0-9a-f]{64}$", var.efs_utils_sha256))
    error_message = "Pin the reviewed package bytes."
  }
}
variable "efs_utils_version" { type = string }
source "amazon-ebs" "notebook" {
  region                      = var.region
  source_ami                  = var.source_ami
  instance_type               = "t4g.small"
  subnet_id                   = var.subnet_id
  associate_public_ip_address = false
  communicator                = "ssh"
  ssh_interface               = "session_manager"
  ssh_username                = var.ssh_username
  iam_instance_profile        = var.instance_profile
  ami_name                    = "jarvis-notebook-efs-{{timestamp}}"
  encrypt_boot                = true
  imds_support                = "v2.0"
  metadata_options { http_tokens = "required" }
}
build {
  sources = ["source.amazon-ebs.notebook"]
  provisioner "file" {
    source      = var.efs_utils_deb
    destination = "/tmp/jarvis-efs-utils.deb"
  }
  provisioner "shell" {
    environment_vars = ["JARVIS_EFS_SHA=${var.efs_utils_sha256}", "JARVIS_EFS_VERSION=${var.efs_utils_version}"]
    script           = "${path.root}/install-efs.sh"
  }
  post-processor "manifest" { output = "notebook-build-manifest.json" }
}
