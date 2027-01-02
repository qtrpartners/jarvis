import pytest

from scripts.maintenance_copy_application import daemon_image_store_policy, require_config_id_store


def test_policy_is_explicit_and_returns_unshared_configuration():
    first = daemon_image_store_policy()
    assert first == {"features": {"containerd-snapshotter": False}, "storage-driver": "overlay2"}
    first["features"]["containerd-snapshotter"] = True
    assert daemon_image_store_policy()["features"]["containerd-snapshotter"] is False
    require_config_id_store(
        {"Driver": "overlay2", "DriverStatus": [["Backing Filesystem", "extfs"]]}
    )


@pytest.mark.parametrize(
    "value",
    [
        None,
        [],
        {},
        {"Driver": "overlay2"},
        {"Driver": "overlay2", "DriverStatus": []},
        {"Driver": "overlayfs", "DriverStatus": [["driver-type", "io.containerd.snapshotter.v1"]]},
        {"Driver": "overlay2", "DriverStatus": [["driver-type", "io.containerd.snapshotter.v1"]]},
        {"Driver": "overlay2", "DriverStatus": [["bad"]]},
    ],
)
def test_unknown_or_containerd_store_cannot_claim_config_id_semantics(value):
    with pytest.raises(ValueError, match="classic overlay2"):
        require_config_id_store(value)
