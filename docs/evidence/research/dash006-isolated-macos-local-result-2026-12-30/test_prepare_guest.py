import json
from pathlib import Path

import pytest

from prepare_guest import validate_metadata


def test_supported_exact_restore_fits_approved_resources():
    plan = json.loads((Path(__file__).parent / "plan.json").read_text())
    validate_metadata(plan, metadata())


def metadata():
    return {
        "OS": "15.1.0",
        "build": "24B83",
        "hardwareModelSupported": True,
        "restoreImageSupported": True,
        "minimumCPUCount": 2,
        "minimumMemoryBytes": 4 * 1024**3,
    }


@pytest.mark.parametrize(
    "change",
    [
        {"OS": "15.2.0"},
        {"build": "different"},
        {"hardwareModelSupported": False},
        {"restoreImageSupported": False},
        {"minimumCPUCount": 4},
        {"minimumMemoryBytes": 8 * 1024**3},
        {"minimumCPUCount": True},
    ],
)
def test_restore_cannot_expand_guest_lease_or_change_subject(change):
    plan = json.loads((Path(__file__).parent / "plan.json").read_text())
    value = metadata() | change
    with pytest.raises(RuntimeError):
        validate_metadata(plan, value)
