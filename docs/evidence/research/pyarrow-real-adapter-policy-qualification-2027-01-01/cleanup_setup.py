"""Remove only positively owned setup residue; each mutation is dispatched once."""

import json
from datetime import UTC, datetime

import lease_policy as policy
import manual_rpc as m
from readonly_preflight import Reader


def bindings(value):
    return sorted(
        [{**b, "members": sorted(b.get("members", []))} for b in value.get("bindings", [])],
        key=policy.sha,
    )


def remove_grant(resource, role, member):
    stem = "add-" + resource + "-" + policy.sha([role, member])[:16]
    if not (m.ROOT / (stem + "-after-private.json")).exists():
        return
    Reader().original_state()
    result = m.change_policy(resource, role, member, remove=True)
    label = "remove-" + resource + "-" + policy.sha([role, member])[:16]
    old = m.load(label + "-before-private.json")
    expected = policy.policy_change(
        m.P, old, resource, role, member, m.P["cleanup_before"], remove=True
    )
    assert bindings(result) == bindings(expected)
    print(json.dumps({"grant_removed": resource}), flush=True)


def delete(kind, value, request, label):
    ledger = m.load("resource-ledger.json")
    policy.validate_owned(m.P, kind, value, ledger, deleting=True)
    Reader().original_state()
    intent = {
        "at": datetime.now(UTC).isoformat(),
        "request_sha256": policy.sha(request),
        "parent_plan_sha256": policy.sha(m.P),
        "owned_kind": kind,
        "identity_bound_to_creation_ledger": True,
        "cleanup_only": True,
        "no_retry": True,
    }
    m.save(label + "-intent.json", intent, exclusive=True)
    result = m.call(request, label, intent=label + "-intent.json")
    m.save(label + "-result-private.json", result, exclusive=True)
    print(json.dumps({"delete_accepted": kind}), flush=True)


def main():
    ids = policy.identities(m.P)
    # This cleanup is deliberately closed to the observed pre-job/pre-VM failure.
    ledger = m.load("resource-ledger.json")
    assert not any(k.startswith(("vm/", "disk/", "job/")) for k in ledger)
    reader = Reader()
    compute = "compute/v1/projects/" + policy.PROJECT + "/zones/" + policy.ZONE + "/"
    for name in ids["vms"].values():
        for collection in ["instances", "disks"]:
            assert (
                reader.get(
                    "compute.googleapis.com", compute + collection + "/" + name, optional=True
                )
                is None
            )
    assert reader.get("run.googleapis.com", "v2/" + ids["job"], optional=True) is None
    remove_grant(
        "repository", "roles/artifactregistry.reader", "serviceAccount:" + ids["sas"]["host"]
    )
    remove_grant(
        "repository", "roles/artifactregistry.reader", "serviceAccount:" + m.P["managed_run_agent"]
    )
    watch = "serviceAccount:" + ids["sas"]["watch"]
    remove_grant("project", ids["roles"]["OpsRead"], watch)
    for role in ["roles/storage.objectCreator", "roles/storage.objectViewer"]:
        remove_grant("bucket", role, watch)
    bucket_path = "storage/v1/b/" + ids["bucket"]
    objects = m.read(
        "storage.googleapis.com", bucket_path + "/o", label="cleanup-empty-bucket-check"
    )
    assert not objects.get("items") and not objects.get("nextPageToken")
    value = m.read("storage.googleapis.com", bucket_path, label="cleanup-owned-bucket")
    delete(
        "bucket",
        value,
        {
            "host": "storage.googleapis.com",
            "path": bucket_path,
            "method": "DELETE",
            "query": {"ifMetagenerationMatch": value["metageneration"]},
        },
        "cleanup-delete-bucket",
    )
    for slot, email in ids["sas"].items():
        path = "v1/projects/" + policy.PROJECT + "/serviceAccounts/" + email
        value = m.read("iam.googleapis.com", path, label="cleanup-owned-sa-" + slot)
        delete(
            "sa",
            value,
            {"host": "iam.googleapis.com", "path": path, "method": "DELETE"},
            "cleanup-delete-sa-" + slot,
        )
    for slot, name in ids["roles"].items():
        path = "v1/" + name
        value = m.read("iam.googleapis.com", path, label="cleanup-owned-role-" + slot)
        delete(
            "role",
            value,
            {
                "host": "iam.googleapis.com",
                "path": path,
                "method": "DELETE",
                "query": {"etag": value["etag"]},
            },
            "cleanup-delete-role-" + slot,
        )
    m.save(
        "cloud-setup-cleanup-dispatched.json",
        {
            "at": datetime.now(UTC).isoformat(),
            "no_repeat_mutation": True,
            "job_and_VMs_never_created": True,
            "managed_reader_never_added": True,
            "independent_absence_proof_pending": True,
        },
        exclusive=True,
    )


if __name__ == "__main__":
    main()
