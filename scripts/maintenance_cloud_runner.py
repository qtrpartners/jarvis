"""One approved isolated real-provider attempt; production is still fail-closed."""

from __future__ import annotations

import argparse
import json
import os
import signal
from pathlib import Path

from scripts.maintenance_cloud_adapter import CloudAdapter
from scripts.maintenance_cloud_io import GCSState, GoogleJSON
from scripts.maintenance_forward_repair import run
from scripts.maintenance_native_hosts import NativeHosts
from scripts.maintenance_supervisor import WorkerPulse


class QualificationAdapter(CloudAdapter):
    def submit_probe_once(self, token, image):
        super().submit_probe_once(token, image)
        if self.scope.get("qualification_fault") == "worker-loss-after-submit":
            self.state.create(
                "worker-loss-trigger.json",
                {
                    "scope_sha256": self.scope_sha,
                    "submission_operation": self.state.get("submit-probe-operation.json"),
                    "fault": "SIGKILL-only-this-worker",
                    "production_accepted": False,
                },
            )
            os.kill(os.getpid(), signal.SIGKILL)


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
    adapter = QualificationAdapter(
        scope, json.loads(args.approval.read_text()), api, state, NativeHosts(scope, api)
    )
    with WorkerPulse(adapter):
        result = run(adapter, adapter.subject, args.journal)
    print(json.dumps(result))


if __name__ == "__main__":
    main()
