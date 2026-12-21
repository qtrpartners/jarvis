# Only the notebook identity is affected. Higher-level policies must also be reviewed.
resource "google_compute_firewall" "notebook_egress_allow" {
  for_each                = { for index, rule in var.notebook_egress : tostring(index) => rule }
  name                    = "${local.name_prefix}-analysis-egress-${each.key}"
  network                 = var.network_self_link
  direction               = "EGRESS"
  priority                = 100
  target_service_accounts = [google_service_account.roles["notebook"].email]
  destination_ranges      = [each.value.cidr]
  allow {
    protocol = each.value.protocol
    ports    = [tostring(each.value.port)]
  }
  log_config { metadata = "EXCLUDE_ALL_METADATA" }
}
resource "google_compute_firewall" "notebook_egress_deny" {
  for_each                = { v4 = "0.0.0.0/0", v6 = "::/0" }
  name                    = "${local.name_prefix}-analysis-egress-deny-${each.key}"
  network                 = var.network_self_link
  direction               = "EGRESS"
  priority                = 200
  target_service_accounts = [google_service_account.roles["notebook"].email]
  destination_ranges      = [each.value]
  deny { protocol = "all" }
  log_config { metadata = "EXCLUDE_ALL_METADATA" }
}
