from __future__ import annotations

import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.gcp_recovery_drill import (
    CommandRunner,
    DrillConfig,
    DrillError,
    RecoveryDrill,
    database_validation_command,
    generation_from_uri,
    plan,
    recovery_object,
    safe_drill_id,
)

DRILL_ID = "20260917t120000z-abcdef12"


@pytest.mark.parametrize("failure", ["none", "login", "run", "metadata"])
def test_database_validator_uses_private_temporary_host_auth(tmp_path: Path, failure: str) -> None:
    """Exercise the remote shell with synthetic metadata and Docker processes."""
    binary = tmp_path / "bin"
    binary.mkdir()
    programs = {
        "mktemp": """import os,pathlib,sys,tempfile
assert sys.argv[1:] == ['-d', '/run/jarvis-recovery-docker.XXXXXXXX']
directory = tempfile.mkdtemp(dir=os.environ['AUTH_TEST_ROOT'])
pathlib.Path(os.environ['AUTH_TEST_ROOT'], 'config-path').write_text(directory)
print(directory)
""",
        "curl": """import json,os,sys
assert '--header' in sys.argv and 'Metadata-Flavor: Google' in sys.argv
assert sys.argv[-1] == 'http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token'
payload = {} if os.environ['AUTH_TEST_FAILURE'] == 'metadata' else {
    'access_token': 'synthetic-test-token'
}
print(json.dumps(payload))
""",
        "docker": """import json,os,pathlib,stat,sys
directory = pathlib.Path(os.environ['DOCKER_CONFIG'])
assert stat.S_IMODE(directory.stat().st_mode) == 0o700
with pathlib.Path(os.environ['AUTH_TEST_ROOT'], 'calls').open('a') as log:
    log.write(json.dumps(sys.argv[1:]) + '\\n')
if sys.argv[1] == 'login':
    assert sys.stdin.read() == 'synthetic-test-token'
    (directory / 'config.json').write_text('synthetic-test-token')
    if os.environ['AUTH_TEST_FAILURE'] == 'login': sys.exit(1)
else:
    assert sys.argv[1] == 'run'
    assert (directory / 'config.json').exists()
    if os.environ['AUTH_TEST_FAILURE'] == 'run': sys.exit(125)
    print('JARVIS_RECOVERY_RESULT={"sql_query":"passed"}')
""",
    }
    for name, body in programs.items():
        executable = binary / name
        executable.write_text(f"#!{sys.executable}\n{body}")
        executable.chmod(0o700)
    image = config(tmp_path).image
    command = database_validation_command(image, "10.20.240.9", "jarvis-research-stage")
    argv = shlex.split(command)
    assert argv[:3] == ["sudo", "bash", "-c"]
    result = subprocess.run(
        argv[1:],  # Only sudo is omitted; execute the actual remote Bash program.
        env={
            **os.environ,
            "PATH": f"{binary}{os.pathsep}{os.environ['PATH']}",
            "AUTH_TEST_ROOT": str(tmp_path),
            "AUTH_TEST_FAILURE": failure,
        },
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert (result.returncode == 0) == (failure == "none")
    assert "synthetic-test-token" not in command + result.stdout + result.stderr
    assert not Path((tmp_path / "config-path").read_text()).exists()
    calls_path = tmp_path / "calls"
    calls = (
        [json.loads(line) for line in calls_path.read_text().splitlines()]
        if calls_path.exists()
        else []
    )
    if failure == "metadata":
        assert calls == []
    else:
        assert calls[0] == [
            "login",
            "--username",
            "oauth2accesstoken",
            "--password-stdin",
            "us-central1-docker.pkg.dev",
        ]
        assert len(calls) == (1 if failure == "login" else 2)
        if failure != "login":
            assert calls[1] == [
                "run",
                "--rm",
                "--network",
                "host",
                "-e",
                "RP_PROJECT_ID=jarvis-research-stage",
                "-e",
                "RP_CLOUD=gcp",
                image,
                "python",
                "-m",
                "jobs.recovery_validate",
                "database",
                "--target-host",
                "10.20.240.9",
            ]
    if failure == "none":
        assert result.stdout.startswith("JARVIS_RECOVERY_RESULT=")


def config(tmp_path: Path, **overrides) -> DrillConfig:
    values = {
        "project": "jarvis-research-stage",
        "region": "us-central1",
        "zone": "us-central1-a",
        "data_bucket": "jarvis-research-stage-data",
        "backup_bucket": "jarvis-research-stage-backup",
        "state_bucket": "jarvis-terraform-state",
        "state_prefix": "environments/stage",
        "image": (
            "us-central1-docker.pkg.dev/jarvis-research-stage/research/base@sha256:"
            + "0123456789abcdef" * 4
        ),
        "operator": "github:operator",
        "ticket": "RECOVERY-123",
        "evidence_dir": tmp_path,
        "notebook_canary_sha256": "a" * 64,
    }
    values.update(overrides)
    return DrillConfig(**values)


@pytest.mark.parametrize(
    ("project", "message"),
    [
        ("jarvis-research-prod", "only in -dev or -stage"),
        ("jarvis-research", "only in -dev or -stage"),
    ],
)
def test_production_and_unsuffixed_projects_are_rejected(
    tmp_path: Path, project: str, message: str
) -> None:
    with pytest.raises(DrillError, match=message):
        config(tmp_path, project=project).validate()


def test_state_and_storage_boundaries_must_match_environment(tmp_path: Path) -> None:
    with pytest.raises(DrillError, match="state prefix"):
        config(tmp_path, state_prefix="environments/prod").validate()
    with pytest.raises(DrillError, match="data bucket"):
        config(tmp_path, data_bucket="jarvis-research-prod-data").validate()


def test_plan_names_only_isolated_restore_targets(tmp_path: Path) -> None:
    result = plan(config(tmp_path), DRILL_ID)

    assert result["environment"] == "stage"
    assert result["production_resources"] == "forbidden"
    assert all("prod" not in mutation for mutation in result["mutations"])
    assert any("recovery-drills" in mutation for mutation in result["mutations"])
    assert any("replacement host" in mutation for mutation in result["mutations"])


def test_generation_parser_requires_the_exact_object() -> None:
    uri = "gs://state/environments/stage/default.tfstate"
    assert generation_from_uri(f"{uri}#123456", uri) == "123456"
    with pytest.raises(DrillError, match="unexpected object URI"):
        generation_from_uri("gs://state/environments/prod/default.tfstate#123456", uri)


def test_drill_id_rejects_unsafe_or_production_names() -> None:
    assert safe_drill_id(DRILL_ID) == DRILL_ID
    for value in ("short", "UPPERCASE-NAME", "20260917-prod-drill"):
        with pytest.raises(DrillError):
            safe_drill_id(value)


def test_long_drill_ids_keep_resource_suffixes_distinct(tmp_path: Path) -> None:
    drill = RecoveryDrill(config(tmp_path), "a" * 49, FailedPreflightRunner())

    names = {
        drill._resource_name("notebook"),
        drill._resource_name("notebook-restore"),
        drill._resource_name("notebook-host"),
    }
    assert len(names) == 3
    assert all(len(name) <= 62 for name in names)


class FailedPreflightRunner:
    def __init__(self) -> None:
        self.commands: list[list[str]] = []

    def run(self, command: list[str]) -> str:
        self.commands.append(command)
        return json.dumps({"projectId": "different-stage"})


def test_failed_preflight_skips_every_cloud_mutation(tmp_path: Path) -> None:
    runner = FailedPreflightRunner()
    drill = RecoveryDrill(config(tmp_path), DRILL_ID, runner)

    evidence, evidence_path = drill.run()

    assert evidence["status"] == "failed"
    assert evidence["exercises"]["preflight"]["status"] == "failed"
    assert all(
        exercise["status"] == "skipped"
        for name, exercise in evidence["exercises"].items()
        if name != "preflight"
    )
    assert len(runner.commands) == 1
    assert evidence_path.exists()
    assert "evidence_uri" not in evidence


def test_replacement_validation_retries_ssh_readiness(tmp_path: Path, monkeypatch) -> None:
    class StartingRunner:
        calls = 0

        def run(self, command):
            self.calls += 1
            if self.calls == 1:
                raise DrillError("SSH is not listening yet")
            return "ready"

    monkeypatch.setattr("scripts.gcp_recovery_drill.time.sleep", lambda _: None)
    runner = StartingRunner()
    drill = RecoveryDrill(config(tmp_path), DRILL_ID, runner)
    assert drill._read_ready(["gcloud", "compute", "ssh", "replacement"]) == "ready"
    assert runner.calls == 2


def test_replacement_readiness_failure_is_bounded(tmp_path: Path, monkeypatch) -> None:
    class UnavailableRunner:
        def run(self, command):
            raise DrillError("SSH never became ready")

    monkeypatch.setattr("scripts.gcp_recovery_drill.time.sleep", lambda _: None)
    drill = RecoveryDrill(config(tmp_path), DRILL_ID, UnavailableRunner())
    with pytest.raises(DrillError, match="did not become ready"):
        drill._read_ready(["gcloud", "compute", "ssh", "replacement"], attempts=2)


class NotebookRestoreRunner:
    def __init__(self) -> None:
        self.commands: list[list[str]] = []

    def run(self, command: list[str]) -> str:
        self.commands.append(command)
        joined = " ".join(command)
        if "sha256sum /mnt/jarvis-notebooks/.jarvis-recovery-canary" in joined:
            return "a" * 64 + "  /mnt/jarvis-notebooks/.jarvis-recovery-canary"
        if "disks describe research-stage-notebooks" in joined:
            return json.dumps(
                {
                    "sizeGb": "200",
                    "resourcePolicies": [
                        "projects/jarvis-research-stage/regions/us-central1/"
                        "resourcePolicies/research-stage-notebook-daily"
                    ],
                }
            )
        if "disks describe recovery-drill-" in joined:
            return json.dumps(
                {
                    "status": "READY",
                    "sizeGb": "200",
                    "sourceSnapshot": (
                        f"projects/test/global/snapshots/recovery-drill-{DRILL_ID}-notebook"
                    ),
                }
            )
        if "instances describe research-stage-notebook" in joined:
            return json.dumps(
                {
                    "metadata": {
                        "items": [
                            {
                                "key": "jarvis-host-image",
                                "value": "projects/test/global/images/jarvis-host-image",
                            }
                        ]
                    },
                    "networkInterfaces": [
                        {
                            "network": "projects/test/global/networks/private",
                            "subnetwork": "projects/test/regions/us-central1/subnetworks/workloads",
                        }
                    ],
                }
            )
        if "compute ssh" in joined:
            return json.dumps(
                {
                    "schema_version": 1,
                    "mode": "gcp-pd",
                    "filesystem_uuid": "1234-abcd",
                    "mount_path": "/mnt/jarvis-notebooks",
                    "verified": True,
                }
            )
        return ""


def test_notebook_restore_is_mounted_on_isolated_replacement_host(tmp_path: Path) -> None:
    runner = NotebookRestoreRunner()
    drill = RecoveryDrill(config(tmp_path), DRILL_ID, runner)

    result = drill.notebook_volume()

    assert result["status"] == "passed"
    assert result["source_disk"] == "research-stage-notebooks"
    assert result["mount_verified"] is True
    assert result["filesystem_uuid"] == "1234-abcd"
    assert result["canary_sha256"] == "a" * 64
    create = next(
        command for command in runner.commands if "instances" in command and "create" in command
    )
    assert "--no-service-account" in create
    assert "--no-scopes" in create
    assert any("device-name=jarvis-notebooks" in item for item in create)
    cleanup = [" ".join(command) for command in runner.commands[-3:]]
    assert "instances delete" in cleanup[0]
    assert "disks delete" in cleanup[1]
    assert "snapshots delete" in cleanup[2]


def test_notebook_checksum_mismatch_fails_and_still_cleans_up(tmp_path: Path) -> None:
    runner = NotebookRestoreRunner()
    drill = RecoveryDrill(config(tmp_path, notebook_canary_sha256="b" * 64), DRILL_ID, runner)

    with pytest.raises(DrillError, match="canary checksum"):
        drill.notebook_volume()

    assert drill.cleanup["notebook_volume"]["status"] == "passed"


def test_recovery_rejects_mutable_image_tags(tmp_path: Path) -> None:
    for tag in ("latest", "a" * 40):
        with pytest.raises(DrillError, match="sha256 digest"):
            config(
                tmp_path, image=f"us-central1-docker.pkg.dev/jarvis-stage/research/base:{tag}"
            ).validate()


def test_exact_storage_upload_needs_no_list_or_read_permission(tmp_path: Path, monkeypatch) -> None:
    import base64
    import struct
    from urllib.parse import parse_qs, urlsplit

    import google_crc32c
    import requests
    from google.auth.credentials import AnonymousCredentials
    from google.cloud import storage

    content = b"recovery canary"
    source = tmp_path / "canary.txt"
    source.write_bytes(content)
    calls = []
    status = 200

    class CreateOnlySession:
        is_mtls = False

        def request(self, method, url, **kwargs):
            # Model the backup identity: it may create, but cannot GET or list.
            assert method == "POST"
            assert "/upload/storage/v1/b/backup/o?" in url
            assert parse_qs(urlsplit(url).query)["ifGenerationMatch"] == ["0"]
            assert content in kwargs["data"]
            calls.append((method, url))
            response = requests.Response()
            response.status_code = status
            response.url = url
            response.request = requests.Request(method, url).prepare()
            response.headers["content-type"] = "application/json"
            response._content = json.dumps(
                {
                    "generation": "123",
                    "size": str(len(content)),
                    "crc32c": base64.b64encode(
                        struct.pack(">I", google_crc32c.value(content))
                    ).decode(),
                }
                if status == 200
                else {"error": {"code": 412, "message": "precondition failed"}}
            ).encode()
            return response

    client = storage.Client(
        project="fixture-stage", credentials=AnonymousCredentials(), _http=CreateOnlySession()
    )
    monkeypatch.setattr("scripts.gcp_recovery_drill.storage_client", lambda _: client)
    runner = CommandRunner()
    assert (
        runner.upload_file(
            source,
            "gs://backup/recovery-drills/test/evidence.json",
            project="fixture-stage",
            if_generation_match=0,
        )
        == "123"
    )
    assert len(calls) == 1
    status = 412
    with pytest.raises(DrillError, match="PreconditionFailed"):
        runner.upload_file(
            source,
            "gs://backup/recovery-drills/test/evidence.json",
            project="fixture-stage",
            if_generation_match=0,
        )
    assert len(calls) == 2


def test_exact_copy_preserves_source_and_destination_generation_checks(monkeypatch) -> None:
    from urllib.parse import parse_qs, urlsplit

    import requests
    from google.auth.credentials import AnonymousCredentials
    from google.cloud import storage

    calls = []

    class CopyOnlySession:
        is_mtls = False

        def request(self, method, url, **kwargs):
            assert method == "POST" and "/copyTo/" in url
            query = parse_qs(urlsplit(url).query)
            assert query["sourceGeneration"] == ["100"]
            assert query["ifSourceGenerationMatch"] == ["100"]
            assert query["ifGenerationMatch"] == ["200"]
            calls.append(url)
            response = requests.Response()
            response.status_code = 200
            response.headers["content-type"] = "application/json"
            response._content = b'{"generation":"300"}'
            return response

    client = storage.Client(
        project="fixture-stage", credentials=AnonymousCredentials(), _http=CopyOnlySession()
    )
    monkeypatch.setattr("scripts.gcp_recovery_drill.storage_client", lambda _: client)
    uri = "gs://canaries/recovery-drills/test/object.txt"
    assert (
        CommandRunner().copy_object(
            uri, uri, project="fixture-stage", source_generation=100, if_generation_match=200
        )
        == "300"
    )
    assert len(calls) == 1


def test_exact_writes_reject_paths_outside_the_recovery_prefix() -> None:
    for uri in (
        "gs://data/market/ticks",
        "gs://data/recovery-drills/../market",
        "gs://data/recovery-drills/x#123",
    ):
        with pytest.raises(DrillError, match="recovery-drills"):
            recovery_object(uri)
