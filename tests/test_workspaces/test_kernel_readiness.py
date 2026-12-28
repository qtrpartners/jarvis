"""Channel-order regressions without executing or retrying any user code."""

import pytest

from tests.test_workspaces.kernel_readiness import KernelReadiness


def shell(parent="first"):
    return {
        "channel": "shell",
        "header": {"msg_type": "kernel_info_reply"},
        "parent_header": {"msg_id": parent},
    }


def iopub(parent=None):
    return {
        "channel": "iopub",
        "header": {"msg_type": "status"},
        "parent_header": {"msg_id": parent},
    }


@pytest.mark.parametrize(
    "messages",
    [
        [iopub(), shell()],
        [shell(), iopub()],
        [shell("first"), iopub("second")],
        [iopub("second"), shell("first")],
    ],
)
def test_independent_channels_and_late_probe_replies(messages):
    ready = KernelReadiness()
    ready.probes.update({"first", "second"})
    assert not ready.observe(messages[0])
    assert ready.observe(messages[1])


@pytest.mark.parametrize(
    "messages",
    [
        [shell(), shell("second")],
        [iopub(), iopub("first")],
        [iopub(), shell("unknown")],
        [
            iopub(),
            {
                "channel": "control",
                "header": {"msg_type": "kernel_info_reply"},
                "parent_header": {"msg_id": "first"},
            },
        ],
    ],
)
def test_one_channel_or_unrelated_reply_cannot_establish_readiness(messages):
    ready = KernelReadiness()
    ready.probes.update({"first", "second"})
    assert not any(ready.observe(message) for message in messages)


def test_failure_diagnostic_contains_only_counts_and_channel_flags():
    ready = KernelReadiness()
    ready.probes.add("private-message-id")
    assert ready.diagnostic() == "probes=1, shell=False, iopub=False"
