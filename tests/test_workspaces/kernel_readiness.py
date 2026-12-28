"""Observe both independent channels of one authenticated kernel connection."""

from collections import Counter


class KernelReadiness:
    def __init__(self):
        self.probes = set()
        self.shell = False
        self.iopub = False
        self.messages = Counter()
        self.matched_parents = 0

    def observe(self, message):
        channel = message.get("channel")
        kind = message.get("header", {}).get("msg_type")
        category = channel if channel in {"shell", "iopub", "control", "stdin"} else "other"
        known = kind if kind in {"kernel_info_reply", "status", "stream", "error"} else "other"
        self.messages[category + "/" + known] += 1
        self.matched_parents += message.get("parent_header", {}).get("msg_id") in self.probes
        # Jupyter's maintained client proves IOPub connectivity separately from
        # the shell kernel-info reply; startup status has no probe parent ID.
        self.iopub |= message.get("channel") == "iopub"
        self.shell |= (
            message.get("parent_header", {}).get("msg_id") in self.probes
            and message.get("channel") == "shell"
            and message.get("header", {}).get("msg_type") == "kernel_info_reply"
        )
        return self.shell and self.iopub

    def diagnostic(self):
        return (
            f"probes={len(self.probes)}, shell={self.shell}, iopub={self.iopub}, "
            f"matched_parents={self.matched_parents}, "
            f"messages={dict(sorted(self.messages.items()))}"
        )
