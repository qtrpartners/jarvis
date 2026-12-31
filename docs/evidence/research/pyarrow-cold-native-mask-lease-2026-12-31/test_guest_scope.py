import base64
import hashlib
import io
import json
import zipfile
from datetime import UTC, datetime

import pytest

import guest_bootstrap as bootstrap
import inspection_controls as c
from test_inspection_controls import (
    scope as scope,  # noqa: PLC0414 - re-export pytest fixture
)


def valid_payload():
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        for name in bootstrap.FILES:
            archive.writestr(name, "")
    data = stream.getvalue()
    return {
        "payload_base64": base64.b64encode(data).decode(),
        "payload_sha256": hashlib.sha256(data).hexdigest(),
        "action": "inventory",
        "role": "control",
        "reviewed_inventory_sha256": None,
    }


def test_payload_is_exact_scripts_only_hash_bound():
    value = valid_payload()
    assert bootstrap.validated_payload(value)
    value["payload_sha256"] = "0" * 64
    with pytest.raises(ValueError):
        bootstrap.validated_payload(value)


@pytest.mark.parametrize("bad", ["../other.py", "scripts/__init__.py", "private.env"])
def test_extra_duplicate_or_escaping_payload_member_cannot_be_imported(bad):
    value = valid_payload()
    stream = io.BytesIO(base64.b64decode(value["payload_base64"]))
    with zipfile.ZipFile(stream, "a") as archive:
        archive.writestr(bad, "DO-NOT-EXECUTE")
    data = stream.getvalue()
    value.update(
        payload_base64=base64.b64encode(data).decode(),
        payload_sha256=hashlib.sha256(data).hexdigest(),
    )
    with pytest.raises(ValueError):
        bootstrap.validated_payload(value)


def prepared(scope):
    root, plan, approval, current, clones = scope
    c.authorize_begin(root, plan, approval, current)
    helper = {
        "name": c.new_name(plan, "helper"),
        "status": "RUNNING",
        "id": "99",
        "machineType": "zones/us-central1-a/machineTypes/n1-standard-1",
        "networkInterfaces": [
            {"network": plan["network"], "subnetwork": plan["subnetwork"]}
        ],
        "scheduling": {
            "instanceTerminationAction": "DELETE",
            "maxRunDuration": {"seconds": "1500"},
            "automaticRestart": False,
        },
        "disks": [
            {
                "boot": True,
                "diskSizeGb": "20",
                "source": "https://www.googleapis.com/compute/v1/projects/qtr-jarvis-prod/zones/us-central1-a/disks/"
                + c.new_name(plan, "helper"),
                "autoDelete": True,
            }
        ]
        + [
            {
                "boot": False,
                "deviceName": "cold-" + r,
                "source": "https://www.googleapis.com/compute/v1/projects/qtr-jarvis-prod/zones/us-central1-a/disks/"
                + v["name"],
                "mode": "READ_WRITE",
                "autoDelete": False,
            }
            for r, v in clones.items()
        ],
    }
    ledger = {"instances/" + helper["name"]: "99"} | {
        "disks/" + v["name"]: v["id"] for v in clones.values()
    }
    (root / "resource-ledger.json").write_text(json.dumps(ledger))
    (root / "helper-clean-boot-verified.json").write_text(
        json.dumps(
            {
                "name": helper["name"],
                "id": "99",
                "image_id": plan["helper_image"]["id"],
                "boot_disk_id": "98",
                "root_filesystem_from_helper_boot": True,
                "clone_disks_attached_at_boot": 0,
            }
        )
    )
    (root / "create-helper-command-result.json").write_text(
        json.dumps({"started": datetime.now(UTC).isoformat(), "returncode": 0})
    )
    (root / "authenticated-master-proof.json").write_text(
        json.dumps(
            {
                "helper_id": "99",
                "entry_method": "explicit-key-native-IAP",
                "root_access_verified": True,
                "entry_client_sha256": plan["code_sha256"]["native_entry.py"],
                "root_probe_sha256": plan["code_sha256"]["root_probe.py"],
                "destination": "compute.99",
                "authenticated_once": True,
                "native_clients_only_after_open": True,
                "fallback_authentication_disabled": True,
                "client_sha256": plan["code_sha256"]["bounded_master.py"],
            }
        )
    )
    return root, plan, current, helper, clones


def test_guest_action_requires_new_resource_identity_and_cannot_replay(scope):
    root, plan, current, helper, clones = prepared(scope)
    assert (
        c.authorize_guest_action(
            root, plan, "inventory", "control", current, helper, clones
        )
        is None
    )
    with pytest.raises(FileExistsError):
        c.authorize_guest_action(
            root, plan, "inventory", "control", current, helper, clones
        )
    helper["id"] = "1"
    with pytest.raises(ValueError):
        c.authorize_guest_action(
            root, plan, "inventory", "feed", current, helper, clones
        )


def test_no_copy_write_action_before_all_inventory_reviews(scope):
    root, plan, current, helper, clones = prepared(scope)
    for role in c.ROLES:
        record = {"inventory": {"role": role}, "preimages": {"units": {}}}
        wire = hashlib.sha256(json.dumps(record, sort_keys=True).encode()).hexdigest()
        record["review_binding_sha256"] = wire
        (root / ("inventory-" + role + "-private.json")).write_text(json.dumps(record))
        review = {
            "review_binding_sha256": wire,
            "canonical_inventory_sha256": c.canonical_sha(
                {"inventory": record["inventory"], "preimages": record["preimages"]}
            ),
            "all_previously_omitted_units_accounted": True,
            "persistent_mount_mappings_reviewed": True,
            "known_mask_set_sufficient_for_copy_rehearsal": True,
            "original_writes_or_boots_authorized": False,
        }
        if role == "notebook":
            review["persistent_mount_mappings_reviewed"] = False
        (root / ("reviewed-" + role + "-inventory.json")).write_text(json.dumps(review))
    with pytest.raises(ValueError, match="All three exact"):
        c.authorize_guest_action(
            root, plan, "rehearse", "control", current, helper, clones
        )
    assert not (root / "guest-rehearse-control-intent.json").exists()
    review["persistent_mount_mappings_reviewed"] = True
    (root / "reviewed-notebook-inventory.json").write_text(json.dumps(review))
    assert c.authorize_guest_action(
        root, plan, "rehearse", "control", current, helper, clones
    )


@pytest.mark.parametrize(
    "field,value",
    [
        ("helper_id", "wrong"),
        ("destination", "compute.wrong"),
        ("authenticated_once", False),
        ("native_clients_only_after_open", False),
        ("fallback_authentication_disabled", False),
        ("client_sha256", "wrong"),
    ],
)
def test_per_action_reauthentication_or_wrong_master_is_rejected(scope, field, value):
    root, plan, current, helper, clones = prepared(scope)
    path = root / "authenticated-master-proof.json"
    proof = json.loads(path.read_text())
    proof[field] = value
    path.write_text(json.dumps(proof))
    with pytest.raises(ValueError, match="native master proof"):
        c.authorize_guest_action(
            root, plan, "inventory", "control", current, helper, clones
        )
    assert not (root / "guest-inventory-control-intent.json").exists()


def write_complete_reviews(root):
    for role in c.ROLES:
        record = {"inventory": {"role": role}, "preimages": {"units": {}}}
        wire = hashlib.sha256(json.dumps(record, sort_keys=True).encode()).hexdigest()
        record["review_binding_sha256"] = wire
        (root / ("inventory-" + role + "-private.json")).write_text(json.dumps(record))
        review = {
            "review_binding_sha256": wire,
            "canonical_inventory_sha256": c.canonical_sha(
                {"inventory": record["inventory"], "preimages": record["preimages"]}
            ),
            "all_previously_omitted_units_accounted": True,
            "persistent_mount_mappings_reviewed": True,
            "known_mask_set_sufficient_for_copy_rehearsal": True,
            "original_writes_or_boots_authorized": False,
        }
        (root / ("reviewed-" + role + "-inventory.json")).write_text(json.dumps(review))


@pytest.mark.parametrize(
    "role,elapsed,timeout,allowed",
    [
        ("control", 659, 180, True),
        ("control", 660, 180, True),
        ("control", 660.001, 180, False),
        ("control", 661, 1, False),
        ("feed", 840, 180, True),
        ("feed", 840.001, 180, False),
        ("notebook", 1020, 180, True),
        ("notebook", 1020.001, 180, False),
    ],
)
def test_full_rehearsal_windows_survive_individual_timeout_choice(
    scope, monkeypatch, role, elapsed, timeout, allowed
):
    from datetime import timedelta

    root, plan, current, helper, clones = prepared(scope)
    write_complete_reviews(root)
    frozen = datetime.now(UTC)

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return frozen

    monkeypatch.setattr(c, "datetime", Clock)
    (root / "create-helper-command-result.json").write_text(
        json.dumps({"started": (frozen - timedelta(seconds=elapsed)).isoformat()})
    )
    intent = root / ("guest-rehearse-" + role + "-intent.json")
    if allowed:
        assert c.authorize_guest_action(
            root, plan, "rehearse", role, current, helper, clones, timeout=timeout
        )
        assert intent.exists()
    else:
        with pytest.raises(ValueError, match="Full remaining rehearsal"):
            c.authorize_guest_action(
                root, plan, "rehearse", role, current, helper, clones, timeout=timeout
            )
        assert not intent.exists()
