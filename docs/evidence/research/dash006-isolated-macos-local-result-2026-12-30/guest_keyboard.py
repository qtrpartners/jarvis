"""Type only the reviewed task bootstrap into this exact VM; no clipboard access."""

import hashlib
import json
import subprocess
import sys

from lease_guard import own_vm, require_owner
from prepare_guest import PRL, ROOT


def text_events(text):
    mapping = {}
    for row, start in [
        ("1234567890-=", 10),
        ("qwertyuiop[]", 24),
        ("asdfghjkl;'", 38),
        ("zxcvbnm,./", 52),
    ]:
        mapping.update({letter: start + index for index, letter in enumerate(row)})
    mapping.update({" ": 65, "\\": 51, "`": 49})
    shifted = dict(zip('!@#$%^&*()_+{}:"<>?|~', "1234567890-=[];',./\\`", strict=True))
    events = []
    for char in text:
        use_shift = char.isupper() or char in shifted
        base = shifted.get(char, char.lower())
        if base not in mapping:
            raise ValueError("UnsupportedGuestCommandCharacter")
        if use_shift:
            events.append({"key": 50, "event": "press", "delay": 20})
        events.append({"key": mapping[base], "delay": 65})
        if use_shift:
            events.append({"key": 50, "event": "release", "delay": 20})
    return events


def main(mode):
    plan = require_owner(ROOT)
    value = subprocess.run(
        [PRL, "list", "-i", "-j", plan["vm_uuid"]],
        capture_output=True,
        text=True,
        check=True,
        timeout=25,
    )
    fields = own_vm(plan, json.loads(value.stdout))
    if fields.get("state") != "running":
        raise RuntimeError("RunningTaskGuestRequired")
    if mode == "terminal":
        events = (
            [
                {"key": 133, "event": "press", "delay": 50},
                {"key": 65, "delay": 50},
                {"key": 133, "event": "release", "delay": 600},
            ]
            + text_events("Terminal")
            + [
                {"key": 36, "event": "press", "delay": 50},
                {"key": 36, "event": "release", "delay": 1000},
            ]
        )
    elif mode == "bootstrap":
        script = (ROOT / "guest-bootstrap.sh").read_bytes()
        if (
            hashlib.sha256(script).hexdigest()
            != "335aab0dc0cf502111fd2e972ea971135728c028185727ecc935194d020332e1"
        ):
            raise RuntimeError("ReviewedGuestBootstrapChanged")
        command = (
            (ROOT / "RUN-IN-GUEST.txt")
            .read_text()
            .strip()
            .replace(
                "/Users/dash006/Desktop/dash006-bootstrap.sh", "/private/tmp/dash006-bootstrap.sh"
            )
        )
        (ROOT / "RUN-BY-VM-KEYBOARD.txt").write_text(command + "\n")
        events = text_events(command)
    elif mode == "return":
        events = [
            {"key": 36, "event": "press", "delay": 50},
            {"key": 36, "event": "release", "delay": 50},
        ]
    else:
        raise ValueError("UnknownGuestKeyboardAction")
    result = subprocess.run(
        [PRL, "send-key-event", plan["vm_uuid"], "--json"],
        input=json.dumps(events),
        text=True,
        capture_output=True,
        check=False,
        timeout=90,
    )
    if result.returncode:
        raise RuntimeError("GuestKeyboardDeliveryFailed")
    print(
        json.dumps(
            {
                "action": mode,
                "event_count": len(events),
                "clipboard_used": False,
                "only_task_VM_targeted": True,
                "return_sent": mode in {"terminal", "return"},
            }
        )
    )


if __name__ == "__main__":
    main(sys.argv[1])
