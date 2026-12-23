packer {
  required_version = ">= 1.16.0, < 2.0.0"
  required_plugins {
    amazon = { source = "github.com/hashicorp/amazon", version = "= 1.4.0" }
  }
}
variable "region" { type = string }
variable "source_ami" {
  type = string
  validation {
    condition     = can(regex("^ami-[0-9a-f]{17}$", var.source_ami))
    error_message = "Pin the reviewed Amazon Linux 2023 x86_64 source AMI."
  }
}
variable "source_owner_account_id" { type = string }
variable "subnet_id" { type = string }
variable "security_group_ids" { type = list(string) }
variable "instance_profile" { type = string }
variable "package_bundle" { type = string }
variable "package_bundle_sha256" {
  type = string
  validation {
    condition     = can(regex("^[0-9a-f]{64}$", var.package_bundle_sha256))
    error_message = "Pin the complete reviewed offline package bundle."
  }
}
variable "source_commit" {
  type = string
  validation {
    condition     = can(regex("^[0-9a-f]{40}$", var.source_commit))
    error_message = "Record the exact reviewed Jarvis source commit."
  }
}
source "amazon-ebs" "host" {
  region = var.region
  source_ami_filter {
    filters = { image-id = var.source_ami, architecture = "x86_64", virtualization-type = "hvm" }
    owners  = [var.source_owner_account_id]
  }
  instance_type               = "t3.medium"
  subnet_id                   = var.subnet_id
  security_group_ids          = var.security_group_ids
  associate_public_ip_address = false
  communicator                = "ssh"
  ssh_interface               = "session_manager"
  ssh_username                = "ec2-user"
  ssh_clear_authorized_keys   = true
  iam_instance_profile        = var.instance_profile
  ami_name                    = "jarvis-host-${substr(var.source_commit, 0, 12)}-{{timestamp}}"
  encrypt_boot                = true
  imds_support                = "v2.0"
  metadata_options { http_tokens = "required" }
  launch_block_device_mappings {
    device_name           = "/dev/xvda"
    volume_size           = 20
    volume_type           = "gp3"
    encrypted             = true
    delete_on_termination = true
  }
  tags = { Application = "jarvis", Environment = "stage", SourceCommit = var.source_commit }
}
build {
  sources = ["source.amazon-ebs.host"]
  provisioner "file" {
    source      = var.package_bundle
    destination = "/tmp/jarvis-host-packages.tar"
  }
  provisioner "shell" {
    environment_vars = ["JARVIS_BUNDLE_SHA=${var.package_bundle_sha256}", "JARVIS_SOURCE_COMMIT=${var.source_commit}", "JARVIS_SOURCE_AMI=${var.source_ami}"]
    script           = "${path.root}/install-host.sh"
  }
  post-processor "manifest" { output = "aws-host-build-manifest.json" }
}
