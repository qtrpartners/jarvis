"""Observe both independent channels of one authenticated kernel connection."""


class KernelReadiness:
    def __init__(self):
        self.probes = set()
        self.shell = False
        self.iopub = False

    def observe(self, message):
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
        return f"probes={len(self.probes)}, shell={self.shell}, iopub={self.iopub}"
