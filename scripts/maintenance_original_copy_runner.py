"""One disposable original-copy application rehearsal; production stays closed."""

from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path

from scripts.maintenance_cloud_adapter import COMPUTE
from scripts.maintenance_cloud_io import GCSState, GoogleJSON
from scripts.maintenance_cloud_runner import QualificationAdapter
from scripts.maintenance_copy_application import APP_IMAGE, COMMANDS
from scripts.maintenance_copy_network import validate_effective, validate_manifest
from scripts.maintenance_forward_repair import run
from scripts.maintenance_native_hosts import NativeHosts
from scripts.maintenance_supervisor import WorkerPulse


class OriginalCopyAdapter(QualificationAdapter):
    def __init__(self, scope, approval, api, state, hosts, **kwargs):
        super().__init__(scope, approval, api, state, hosts, **kwargs)
        copy = scope.get("original_copy_rehearsal", {})
        if (
            scope["image"] != APP_IMAGE
            or set(copy.get("roles", {})) != set(COMMANDS)
            or copy.get("original_changes_authorized") is not False
            or copy.get("production_database_access_from_applications") is not False
        ):
            raise ValueError("Exact fixed-image disposable original-copy scope required")
        protected = set(copy.get("original_vm_ids", [])) | set(copy.get("original_disk_ids", []))
        if len(copy.get("original_vm_ids", [])) != 3 or len(copy.get("original_disk_ids", [])) != 4:
            raise ValueError("All protected original identities must be bound")
        if (
            len(set(copy["original_vm_ids"])) != 3
            or len(set(copy["original_disk_ids"])) != 4
            or any(
                not isinstance(v, str) or not re.fullmatch(r"[1-9][0-9]{0,19}", v)
                for v in copy["original_vm_ids"] + copy["original_disk_ids"]
            )
        ):
            raise ValueError("Distinct exact protected provider identities required")
        owned = {v["id"] for v in scope["vms"].values()} | {
            v["id"] for v in scope["boot_disks"].values()
        }
        data = copy.get("notebook_data_copy", {})
        if not data.get("id") or data.get("source_disk_id") not in protected:
            raise ValueError("Exact notebook data clone required")
        owned.add(data["id"])
        if protected.intersection(owned):
            raise ValueError("Original resources cannot be selected for a disposable rehearsal")
        if data.get("name") != scope["prefix"] + "-notebook-data":
            raise ValueError("Exact new data-copy name required")
        for role, record in copy["roles"].items():
            if (
                record.get("source_disk_id") not in protected
                or record.get("copy_disk_id") != scope["boot_disks"][role]["id"]
            ):
                raise ValueError("Boot-copy provenance is not owner-bound")
            if scope["hosts"][role].get("retained_commands") != COMMANDS[role]:
                raise ValueError("Actual retained application commands required")
        sources = [r["source_disk_id"] for r in copy["roles"].values()] + [data["source_disk_id"]]
        if len(set(sources)) != 4 or set(sources) != set(copy["original_disk_ids"]):
            raise ValueError("Each original disk must map to one distinct disposable copy")
        self.copy = copy
        validate_manifest(scope["prefix"], copy["network"], copy["firewalls"], scope["vms"])
        if (
            set(copy.get("firewall_ids", {})) != set(copy["firewalls"])
            or any(
                not isinstance(v, str) or not re.fullmatch(r"[1-9][0-9]{0,19}", v)
                for v in copy["firewall_ids"].values()
            )
            or len(set(copy["firewall_ids"].values())) != 2
        ):
            raise ValueError("Both created task-firewall numeric identities required")

    def read_vm(self, role):
        value = super().read_vm(role)
        if not hasattr(self, "copy"):
            return value
        disk = self.scope["boot_disks"][role]
        actual = self.api.request("compute.googleapis.com", COMPUTE + "/disks/" + disk["name"])
        if str(actual.get("sourceDiskId")) != self.copy["roles"][role]["source_disk_id"]:
            raise ValueError("Boot clone source identity changed")
        if role == "notebook":
            expected = self.copy["notebook_data_copy"]
            data = self.api.request(
                "compute.googleapis.com", COMPUTE + "/disks/" + expected["name"]
            )
            if (
                str(data.get("id")) != expected["id"]
                or str(data.get("sourceDiskId")) != expected["source_disk_id"]
            ):
                raise ValueError("Notebook data-copy identity/provenance changed")
            matches = [d for d in value["disks"] if not d.get("boot")]
            if (
                len(matches) != 1
                or matches[0].get("deviceName") != "jarvis-notebooks"
                or not matches[0].get("source", "").endswith("/disks/" + expected["name"])
            ):
                raise ValueError("Notebook data copy is not attached at its reviewed device")
        return value

    def mutation_allowed(self):
        # Firewall checks precede liveness, so the inherited freshness and full
        # mutation reserve are measured after these extra provider reads.
        if hasattr(self, "copy"):
            for name, expected in self.copy["firewalls"].items():
                actual = self.api.request(
                    "compute.googleapis.com",
                    "compute/v1/projects/qtr-jarvis-prod/global/firewalls/" + name,
                )
                fields = {
                    k: actual.get(k, False) if k == "disabled" else actual.get(k) for k in expected
                }
                if (
                    fields != expected
                    or actual.get("disabled", False)
                    or str(actual.get("id")) != self.copy["firewall_ids"][name]
                ):
                    raise ValueError("Task-tagged network isolation drift")
            for vm in self.scope["vms"].values():
                effective = self.api.request(
                    "compute.googleapis.com",
                    COMPUTE + "/instances/" + vm["name"] + "/getEffectiveFirewalls",
                    query={"networkInterface": "nic0"},
                )
                validate_effective(self.copy["firewalls"], effective)
        super().mutation_allowed()


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scope", type=Path, required=True)
    parser.add_argument("--approval", type=Path, required=True)
    parser.add_argument("--journal", type=Path, required=True)
    args = parser.parse_args()
    scope = json.loads(args.scope.read_text())
    trace = Path(scope["operator_auth"]["evidence_directory"]) / "provider"
    trace.mkdir(mode=0o700)
    api = GoogleJSON(scope["operator_auth"]["gcloud"], evidence=trace)
    state = GCSState(api, scope["state_bucket"], scope["prefix"])
    hosts = NativeHosts(scope, api, capsule_name="maintenance_original_host_agent.py")
    adapter = OriginalCopyAdapter(scope, json.loads(args.approval.read_text()), api, state, hosts)
    with WorkerPulse(adapter):
        result = run(adapter, adapter.subject, args.journal)
    print(json.dumps(result))


if __name__ == "__main__":
    main()
