import base64
import struct

import pytest

from gce_guest_attributes import host_keys


def blob(algorithm):
    value = algorithm.encode()
    return base64.b64encode(struct.pack("!I", len(value)) + value + b"fixture").decode()


def response(*items):
    return {"queryValue": {"items": list(items)}}


def item(algorithm="ssh-ed25519", value=None):
    return {
        "namespace": "hostkeys",
        "key": algorithm,
        "value": blob(algorithm) if value is None else value,
    }


def test_actual_gce_shape_reproduces_old_failure_and_corrects_pinning():
    value = response(item("ssh-ed25519"), item("ssh-rsa"), item("ecdsa-sha2-nistp256"))
    # The old parser incorrectly looked for the algorithm in the base64 value.
    assert all(
        not i["value"].startswith(i["key"] + " ") for i in value["queryValue"]["items"]
    )
    result = host_keys(value)
    assert len(result) == 3
    assert "ssh-ed25519 " + blob("ssh-ed25519") in result


def test_empty_and_other_namespaces_are_not_host_keys():
    assert host_keys({}) == []
    assert (
        host_keys(
            response(
                {
                    "namespace": "jarvis-authdiag",
                    "key": "ssh-rsa",
                    "value": blob("ssh-rsa"),
                }
            )
        )
        == []
    )


@pytest.mark.parametrize(
    "value",
    [
        None,
        "",
        "not base64!",
        "ssh-ed25519 " + blob("ssh-ed25519"),
        "A" * 16385,
        blob("ssh-rsa"),
        base64.b64encode(b"tiny").decode(),
    ],
)
def test_malformed_or_mismatched_blobs_fail_closed(value):
    source = item()
    source["value"] = value
    with pytest.raises(ValueError):
        host_keys(response(source))


def test_duplicate_algorithm_fails_closed():
    with pytest.raises(ValueError, match="Duplicate"):
        host_keys(response(item(), item()))
