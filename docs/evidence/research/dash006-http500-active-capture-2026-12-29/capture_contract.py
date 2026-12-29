"""Strict source/PID/canary binding and bounded sanitized capture collection."""

import argparse
import json
import math
import re
from pathlib import Path

ROUTES = {"canary", "managed", "oauth", "viewer", "hub", "other"}
METHODS = {"GET", "POST", "HEAD", "PUT", "DELETE", "PATCH", "OPTIONS", "other"}


def validate_capture(value, pid=None, source_sha=None, require_canary=True):
    if set(value) != {"ready", "events"}:
        raise ValueError("InvalidCaptureEnvelope")
    ready = value["ready"]
    expected = {
        "installed",
        "hook",
        "pid",
        "observer_source_sha256",
        "hub_dispatch_inherited",
        "status",
        "maximum_records",
        "canary_route_registered",
        "messages_paths_urls_headers_locals_excluded",
    }
    if (
        set(ready) != expected
        or ready["installed"] is not True
        or ready["hook"] != "tornado.send_error"
        or ready["hub_dispatch_inherited"] is not True
        or ready["status"] != 500
        or ready["maximum_records"] != 8
        or ready["canary_route_registered"] is not True
        or ready["messages_paths_urls_headers_locals_excluded"] is not True
        or type(ready["pid"]) is not int
        or ready["pid"] <= 0
        or not re.fullmatch("[a-f0-9]{64}", ready["observer_source_sha256"])
    ):
        raise ValueError("CaptureNotReady")
    if (pid is not None and ready["pid"] != pid) or (
        source_sha is not None and ready["observer_source_sha256"] != source_sha
    ):
        raise ValueError("CaptureSubjectMismatch")
    events = value["events"]
    if not isinstance(events, list) or len(events) > 8:
        raise ValueError("CaptureRecordLimit")
    fields = {
        "type",
        "frames",
        "http_status",
        "method",
        "handler",
        "route",
        "canary",
        "seconds_since_install",
    }
    for record in events:
        if (
            set(record) != fields
            or record["http_status"] != 500
            or record["method"] not in METHODS
            or record["route"] not in ROUTES
            or type(record["canary"]) is not bool
            or type(record["seconds_since_install"]) not in {int, float}
            or not math.isfinite(record["seconds_since_install"])
            or record["seconds_since_install"] < 0
        ):
            raise ValueError("InvalidCaptureRecord")
        for key in ["type", "handler"]:
            if not re.fullmatch("[A-Za-z_][A-Za-z0-9_]{0,99}", record[key]):
                raise ValueError("UnsafeCaptureName")
        if not isinstance(record["frames"], list) or len(record["frames"]) > 16:
            raise ValueError("CaptureFrameLimit")
        for frame in record["frames"]:
            if (
                set(frame) != {"file", "line", "function", "role"}
                or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*\.py", frame["file"])
                or not re.fullmatch("[A-Za-z_][A-Za-z0-9_]*", frame["function"])
                or type(frame["line"]) is not int
                or frame["line"] <= 0
                or frame["role"]
                not in {
                    "library",
                    "candidate_dashboard",
                    "candidate_workspace",
                    "jupyterhub",
                }
            ):
                raise ValueError("UnsafeCaptureFrame")
    canaries = [row for row in events if row["canary"]]
    if require_canary and (
        len(canaries) != 1
        or canaries[0]["type"] != "CaptureCanaryError"
        or canaries[0]["route"] != "canary"
        or canaries[0]["method"] != "GET"
        or not canaries[0]["frames"]
    ):
        raise ValueError("LiveCaptureCanaryRequired")
    return value


def collect(directory):
    if directory.is_symlink():
        raise ValueError("UnsafeCaptureDirectory")

    def read(name, default=None):
        path = directory / name
        if default is not None and not path.exists():
            return default
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 65536:
            raise ValueError("UnsafeCaptureArtifact")
        return json.loads(path.read_text())

    return validate_capture(
        {
            "ready": read("exception-observer-ready.json"),
            "events": read("controlled-exceptions.json", []),
        }
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    print(json.dumps(collect(args.directory)))


if __name__ == "__main__":
    main()
