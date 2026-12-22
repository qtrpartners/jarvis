mock_provider "aws" {
  override_during = plan
  mock_data "aws_iam_policy_document" { defaults = { json = "{}" } }
}
variables {
  env                 = "stage"
  account_id          = "123456789012"
  region              = "us-east-1"
  vpc_cidr            = "10.72.0.0/20"
  availability_zones  = ["us-east-1a", "us-east-1b"]
  storage_bucket_arns = ["arn:aws:s3:::jarvis-stage-data"]
}
run "private_routes_and_endpoints_are_enforced" {
  command = apply
  assert {
    condition = (
      length(aws_route_table.private.route) == 0 &&
      alltrue([for subnet in aws_subnet.private : !subnet.map_public_ip_on_launch]) &&
      alltrue([for endpoint in aws_vpc_endpoint.api : endpoint.private_dns_enabled && endpoint.vpc_endpoint_type == "Interface"]) &&
      contains(output.endpoint_services, "batch") &&
      contains(output.endpoint_services, "ssmmessages") &&
      contains(output.endpoint_services, "secretsmanager") &&
      aws_vpc_endpoint.s3.vpc_endpoint_type == "Gateway" &&
      one(data.aws_iam_policy_document.s3.statement[1].actions) == "s3:GetObject" &&
      one(data.aws_iam_policy_document.s3.statement[1].resources) == "arn:aws:s3:::prod-us-east-1-starport-layer-bucket/*" &&
      one(aws_security_group.endpoints.ingress).cidr_blocks == tolist([var.vpc_cidr])
    )
    error_message = "Workers need private APIs and the explicit ECR layer bucket without a public default route."
  }
}
run "world_network_is_rejected" {
  command = plan
  variables { vpc_cidr = "0.0.0.0/0" }
  expect_failures = [var.vpc_cidr]
}
run "foreign_zone_is_rejected" {
  command = plan
  variables { availability_zones = ["us-east-1a", "us-west-2a"] }
  expect_failures = [var.availability_zones]
}
