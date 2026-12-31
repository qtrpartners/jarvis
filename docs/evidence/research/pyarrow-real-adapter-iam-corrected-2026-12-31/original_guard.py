"""Read-only containment comparison copied from the retained reviewed native lease."""

ROLES = ("control", "feed", "notebook")
PROJECT = "qtr-jarvis-prod"
ZONE = "us-central1-a"


def validate_sources(plan, current):
    for role in ROLES:
        expected_vm = plan["source_vms"][role]
        vm = current["production_vms"][role]
        disk = current["boot_disks"][role]
        expected_disk = plan["source_boot_disks"][role]
        if not (
            vm["id"] == expected_vm["id"]
            and vm["name"] == f"research-prod-{role}"
            and vm["status"] == "TERMINATED"
            and vm["deletionProtection"] is True
            and not any(n.get("accessConfigs") for n in vm["networkInterfaces"])
            and disk["id"] == expected_disk["id"]
            and disk["name"] == expected_disk["name"]
            and str(disk["sizeGb"]) == str(expected_disk["sizeGb"])
            and disk["type"] == expected_disk["type"]
            and disk["status"] == "READY"
            and len(disk.get("users", [])) == 1
            and disk["users"][0].endswith("/" + vm["name"])
            and not disk.get("diskEncryptionKey")
        ):
            raise ValueError("Original production identity/state/disk scope drift")
        boots = [d for d in vm["disks"] if d.get("boot")]
        if len(boots) != 1 or not boots[0]["source"].endswith(
            f"/projects/{PROJECT}/zones/{ZONE}/disks/" + disk["name"]
        ):
            raise ValueError("Original boot attachment drift")
    if current.get("project_boot_script_keys"):
        raise ValueError("Project boot-script metadata needs separate review")
    for role in ROLES:
        for field in ["disks", "networkInterfaces", "tags"]:
            if current["production_vms"][role].get(field) != plan["source_vms"][role].get(field):
                raise ValueError("Original attachments/network/tags changed")
        if current["production_vms"][role].get("metadata", {}).get("fingerprint") != plan[
            "source_vms"
        ][role].get("metadata", {}).get("fingerprint"):
            raise ValueError("Original metadata changed")
    job = current["batch_job"]
    executions = current["batch_executions"]
    if not (
        job["uid"] == plan["expected_idle_batch_uid"]
        and [v["image"] for v in job["template"]["template"]["containers"]]
        == [plan["expected_idle_batch_image"]]
        and not executions.get("nextPageToken")
        and all(
            e.get("completionTime") and e.get("runningCount", 0) == 0
            for e in executions.get("executions", [])
        )
    ):
        raise ValueError("Same idle batch with zero active executions required")
    image = current["proposed_clean_helper_image"]
    if (
        image.get("status") != "READY"
        or image.get("architecture") != "X86_64"
        or image.get("deprecated", {}).get("state") in {"DEPRECATED", "OBSOLETE", "DELETED"}
    ):
        raise ValueError("Clean helper image is not ready/current x86")
    if (
        image["id"] != plan["helper_image"]["id"]
        or image["selfLink"] != plan["helper_image"]["selfLink"]
    ):
        raise ValueError("Clean helper image identity drift")
