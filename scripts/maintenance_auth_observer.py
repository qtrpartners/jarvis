#!/usr/bin/python3
"""New-helper-only authentication observations; no data copies or auth-policy edits."""

import base64
import hashlib
import json
import os
import re
import subprocess
import time
from pathlib import Path
from urllib.request import Request, urlopen

MDS = "http://metadata.google.internal/computeMetadata/v1/"
PUBLISH_INTERVAL = 20


def get(name):
    with urlopen(
        Request(MDS + "instance/attributes/" + name, headers={"Metadata-Flavor": "Google"}),
        timeout=5,
    ) as response:
        return response.read(8192).decode().strip()


def publish(value):
    raw = json.dumps(value, sort_keys=True).encode()
    if len(raw) > 14000:
        raise ValueError("Diagnostic envelope exceeds bounded metadata size")
    request = Request(
        MDS + "instance/guest-attributes/jarvis-authdiag/latest",
        data=raw,
        headers={"Metadata-Flavor": "Google", "Content-Type": "application/json"},
        method="PUT",
    )
    with urlopen(request, timeout=5) as response:
        response.read(256)


def run(args, timeout=5):
    return subprocess.run(args, capture_output=True, text=True, timeout=timeout, check=False)


def config(raw):
    values = {
        line.split(maxsplit=1)[0]: line.split(maxsplit=1)[1]
        for line in raw.splitlines()
        if len(line.split(maxsplit=1)) == 2
    }
    keys = [
        "authorizedkeyscommand",
        "authorizedkeyscommanduser",
        "authenticationmethods",
        "usepam",
        "pubkeyauthentication",
        "passwordauthentication",
        "kbdinteractiveauthentication",
        "loglevel",
    ]
    return {k: values.get(k, "missing") for k in keys}


def authorized_argv(settings, user, key_type, blob):
    parts = settings.get("authorizedkeyscommand", "").split()
    if not parts or parts[0] not in {
        "/usr/bin/google_authorized_keys",
        "/usr/bin/google_authorized_keys_sk",
    }:
        raise ValueError("Expected stock Google authorized-keys helper not ready")
    fingerprint = "SHA256:" + base64.b64encode(
        hashlib.sha256(base64.b64decode(blob, validate=True)).digest()
    ).decode().rstrip("=")
    replacements = {"%u": user, "%t": key_type, "%k": blob, "%f": fingerprint}
    if len(parts) == 1:
        return parts + [user]
    result = [parts[0]]
    for part in parts[1:]:
        if part not in replacements:
            raise ValueError("Unsupported authorized-keys arguments; no arbitrary command allowed")
        result.append(replacements[part])
    return result


def safe_auth_lines(raw, user):
    lines = []
    for line in raw.splitlines()[-40:]:
        if any(x in line for x in ["PRIVATE KEY", "Bearer ", "access_token", "password="]):
            continue
        line = line.replace(user, "<task-user>")
        line = re.sub(
            r"(ssh-ed25519|ssh-rsa|ecdsa-sha2-nistp256)\s+[A-Za-z0-9+/=]{30,}",
            r"\1 <public-key-blob>",
            line,
        )
        lines.append(line[:350])
    return lines[-16:]


def observe(settings, user, key_type, blob, runner=run):
    result = {
        "server_clock_epoch": time.time(),
        "sshd_settings": settings,
        "authorized_keys_helper_ready": False,
        "expected_task_key_visible": False,
    }
    try:
        args = authorized_argv(settings, user, key_type, blob)
        value = runner(args)
        result["authorized_keys_helper_ready"] = value.returncode == 0
        result["authorized_keys_exit_code"] = value.returncode
        # Do not export any returned public-key list or its comments.
        pairs = re.findall(
            r"(ssh-ed25519|ssh-rsa|ecdsa-sha2-nistp256)\s+([A-Za-z0-9+/=]+)",
            value.stdout,
        )
        result["expected_task_key_visible"] = (key_type, blob) in pairs
        result["authorized_keys_stderr_sha256"] = hashlib.sha256(value.stderr.encode()).hexdigest()
        result["authorized_keys_stderr"] = safe_auth_lines(value.stderr, user)
    except (ValueError, subprocess.SubprocessError, OSError) as error:
        result["authorized_keys_error_type"] = type(error).__name__
    log = runner(["journalctl", "-u", "ssh.service", "--no-pager", "-o", "short-iso", "-n", "40"])
    result["auth_journal"] = safe_auth_lines(log.stdout, user)
    result["auth_journal_sha256"] = hashlib.sha256(log.stdout.encode()).hexdigest()
    # On images routing authpriv only to rsyslog, retain a fixed bounded tail.
    try:
        with open("/var/log/auth.log", "rb") as stream:
            stream.seek(0, 2)
            stream.seek(max(0, stream.tell() - 8192))
            raw = stream.read(8192)
            result["auth_file_tail_sha256"] = hashlib.sha256(raw).hexdigest()
            result["auth_file_tail"] = safe_auth_lines(raw.decode(errors="replace"), user)
    except OSError as error:
        result["auth_file_tail_error"] = type(error).__name__
    return result


def main():
    if os.geteuid() != 0:
        raise ValueError("Helper startup diagnostic requires root")
    started = time.monotonic()
    user = get("jarvis-authdiag-username")
    public = get("jarvis-authdiag-publickey").split()
    if (
        not re.fullmatch(r"[a-z_][a-z0-9_.-]{0,100}", user)
        or len(public) < 2
        or public[0] != "ssh-ed25519"
    ):
        raise ValueError("Exact task username/public key required")
    base64.b64decode(public[1], validate=True)
    while time.monotonic() - started < 60:
        if run(["systemctl", "is-active", "--quiet", "ssh.service"]).returncode == 0:
            break
        time.sleep(1)
    else:
        raise RuntimeError("Stock SSH service was not ready for diagnostic logging")
    # Only logging changes on this disposable helper. Authentication policy,
    # authorized-key provider, PAM and password settings are not changed.
    path = "/etc/ssh/sshd_config.d/99-jarvis-authdiag.conf"
    if Path(path).exists():
        if Path(path).is_symlink() or Path(path).read_text() != "LogLevel DEBUG3\n":
            raise ValueError("Existing task logging configuration differs")
    else:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "w") as output:
            output.write("LogLevel DEBUG3\n")
    checked = run(["/usr/sbin/sshd", "-t"])
    assert checked.returncode == 0
    reloaded = run(["systemctl", "reload", "ssh.service"])
    assert reloaded.returncode == 0
    while time.monotonic() - started < 240:
        settings = config(run(["/usr/sbin/sshd", "-T"]).stdout)
        result = observe(settings, user, public[0], public[1])
        result.update(
            schema_version=1,
            helper_only=True,
            production_copies_attached=False,
            auth_policy_changed=False,
            observer_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        )
        try:
            publish(result)
        except (OSError, ValueError):
            print(
                json.dumps(
                    {
                        "metadata_publish_failed": True,
                        "elapsed": time.monotonic() - started,
                    }
                ),
                flush=True,
            )
        # Three writes per minute leaves room for bounded external readback.
        time.sleep(PUBLISH_INTERVAL)


if __name__ == "__main__":
    main()
