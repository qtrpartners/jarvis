"""Create, check, build, submit and operate reproducible research projects."""

from __future__ import annotations

import io
import json
import os
import subprocess
import tarfile
import tempfile
from datetime import date, datetime
from pathlib import Path
from typing import Annotated, Literal

import typer

from ctl.commands._util import load_env
from ctl.research import backends, service
from ctl.research.compute import session
from ctl.research.publication_cli import reports as report_commands
from ctl.research.publication_cli import retention as retention_commands
from ctl.research.scaffold import initialize
from jobs.common.research.api import prepare
from jobs.common.research.models import ResearchError
from jobs.common.research.project import check_notebooks, configuration, source_contract

app = typer.Typer(no_args_is_help=True, help=__doc__)
app.command("session")(session)
app.add_typer(report_commands, name="report")
app.add_typer(retention_commands, name="retention")


@app.command("record-run")
def record_run(manifest: str, policy: str = typer.Option(...)) -> None:
    """Retain a verified completed manifest for native project history."""
    from jobs.common.research.run_history import record

    typer.echo(json.dumps(record(manifest, policy, dict(os.environ) | config()), sort_keys=True))


@app.command("observe")
def observe(
    start: str = typer.Option(...),
    end: str = typer.Option(...),
    receipt: Annotated[list[Path] | None, typer.Option("--receipt")] = None,
) -> None:
    """Scoped freshness, quality, compute/cost, queue and dependency coverage."""
    from jobs.common.analysis import AnalysisPolicy
    from jobs.common.research.observability import report

    if receipt is None:
        receipt = []
    values = dict(os.environ) | config()
    value = report(
        AnalysisPolicy.from_env(values),
        values,
        date.fromisoformat(start),
        date.fromisoformat(end),
        receipts=receipt,
    )
    typer.echo(json.dumps(value, sort_keys=True))


@app.command("export")
def export_data(
    dataset: str,
    destination: str,
    destination_environment: str = typer.Option(...),
    columns: Annotated[list[str] | None, typer.Option("--column")] = None,
    max_rows: int = 1000,
    timeout_seconds: float = 30,
    approval: str | None = None,
    partition: str | None = None,
    snapshot: str | None = None,
) -> None:
    """Publish a bounded Parquet artifact through individual grants and approvals."""
    from jobs.common.data_access import Query
    from jobs.common.research.exports import export

    if columns is None:
        columns = []
    values = dict(os.environ) | config()
    query = Query(
        dataset=dataset,
        columns=tuple(columns or ()),
        max_rows=max_rows,
        timeout_seconds=timeout_seconds,
        approval_id=approval,
        partition=date.fromisoformat(partition) if partition else None,
        snapshot=snapshot,
    )
    typer.echo(
        json.dumps(export(query, destination, destination_environment, values), sort_keys=True)
    )


@app.command("init")
def init(destination: Path, name: str = typer.Option(...), owner: str = typer.Option(...)) -> None:
    initialize(destination, name, owner)
    typer.echo(str(destination.resolve()))


@app.command("check")
def check(project: Path = Path(".")) -> None:
    configuration(project)
    check_notebooks(project)
    typer.echo("research project and paired notebook inputs are valid")


@app.command("build")
def build(project: Path, base_image: str = typer.Option(...), tag: str = typer.Option(...)) -> None:
    """Bake the committed project into a pinned platform image; never deploy it."""
    if "@sha256:" not in base_image and not base_image.startswith("sha256:"):
        raise ResearchError("base image must be immutable")
    inspected = subprocess.run(
        ["docker", "image", "inspect", base_image], capture_output=True, text=True, check=False
    )
    if inspected.returncode:
        if "@sha256:" not in base_image:
            raise ResearchError("local immutable base image is unavailable")
        backends.command(["docker", "pull", base_image])
        raw_image = backends.command(["docker", "image", "inspect", base_image])
    else:
        raw_image = inspected.stdout
    identity = json.loads(raw_image)[0]["Id"]
    from jobs.common.profiles import ProfileIdentity

    declared = (
        json.loads(raw_image)[0]
        .get("Config", {})
        .get("Labels", {})
        .get("org.qtrpartners.runtime-profile")
    )
    runtime_profile = None
    if declared:
        profile_raw = backends.command(
            [
                "docker",
                "run",
                "--rm",
                "--network",
                "none",
                "--entrypoint",
                "cat",
                identity,
                "/app/runtime-profile.json",
            ]
        )
        runtime_profile = ProfileIdentity.model_validate_json(profile_raw)
        if runtime_profile.profile != declared:
            raise ResearchError("image label differs from the baked runtime profile")
    # BuildKit can try a registry lookup for daemon-local digest references.
    # Give these exact local bytes a content-named tag and verify it after building.
    local_base = "jarvis-research-base:" + identity.removeprefix("sha256:")
    backends.command(["docker", "tag", identity, local_base])
    contract = source_contract(project)
    if runtime_profile is not None and runtime_profile.lock_hash != contract.dependency_lock_hash:
        raise ResearchError("project lock differs from the selected runtime profile")
    check_notebooks(project)
    raw = (
        __import__("subprocess")
        .run(
            ["git", "-C", str(project), "archive", "--format=tar", "HEAD"],
            capture_output=True,
            check=True,
        )
        .stdout
    )
    with tempfile.TemporaryDirectory(prefix="jarvis-research-build-") as temporary:
        context = Path(temporary)
        source = context / "project"
        source.mkdir()
        with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
            archive.extractall(source, filter="data")
        (context / "research-build.json").write_text(contract.model_dump_json(indent=2))
        (context / "Dockerfile").write_text(
            "ARG BASE_IMAGE=scratch\nFROM ${BASE_IMAGE}\n"
            "COPY project/ /app/research-project/\n"
            "COPY research-build.json /app/research-build.json\n"
        )
        backends.command(
            [
                "docker",
                "build",
                "--build-arg",
                "BASE_IMAGE=" + local_base,
                "--pull=false",
                "--tag",
                tag,
                str(context),
            ]
        )
    if (
        json.loads(backends.command(["docker", "image", "inspect", local_base]))[0]["Id"]
        != identity
    ):
        raise ResearchError("local base image reference changed during the build")
    image = json.loads(backends.command(["docker", "image", "inspect", tag]))[0]["Id"]
    metadata = project / ".research/build.json"
    metadata.parent.mkdir(mode=0o700, exist_ok=True)
    metadata.write_text(
        json.dumps(
            {
                "image": image,
                "build": contract.model_dump(mode="json"),
                "runtime_profile": runtime_profile.model_dump(mode="json")
                if runtime_profile
                else None,
            },
            indent=2,
        )
    )
    typer.echo(image)


def config() -> dict[str, str]:
    values = load_env() | {key: value for key, value in os.environ.items() if key.startswith("RP_")}
    values.setdefault("RP_AZURE_CONTROLLER_AUTH", "default")
    # The CLI's approved database preflight and the submitted worker use one profile.
    os.environ.update({key: value for key, value in values.items() if key.startswith("RP_")})
    return values


@app.command("run")
def run(
    project: Path,
    image: str = typer.Option(...),
    run_date: str = typer.Option(..., "--date"),
    provider: str = typer.Option("local"),
    seed: int = typer.Option(0),
    parameters: str | None = typer.Option(None),
    resource: str | None = typer.Option(None),
    profile_identity: Annotated[
        Path | None, typer.Option(help="Baked runtime-profile.json for the reviewed image.")
    ] = None,
    known_at: str | None = typer.Option(None),
    mode: Literal["as_known", "restatement"] = typer.Option("as_known"),
    input_versions: str | None = typer.Option(None),
    cache_mode: Literal["off", "use", "refresh", "bypass"] = typer.Option("off"),
) -> None:
    values = config()
    if input_versions is not None and len(input_versions.encode()) > 65536:
        raise ResearchError("input-version metadata exceeds its byte ceiling")
    versions = json.loads(input_versions) if input_versions is not None else None
    from jobs.common.profiles import ProfileIdentity

    pinned_profile: ProfileIdentity | None
    if profile_identity is not None:
        pinned_profile = ProfileIdentity.model_validate_json(profile_identity.read_bytes())
    else:
        metadata = project / ".research/build.json"
        raw_profile = (
            json.loads(metadata.read_text()).get("runtime_profile") if metadata.exists() else None
        )
        pinned_profile = ProfileIdentity.model_validate(raw_profile) if raw_profile else None
    request = prepare(
        project,
        date.fromisoformat(run_date),
        image_digest=image.rsplit("@", 1)[-1],
        image_reference=image,
        parameters=json.loads(parameters) if parameters else None,
        seed=seed,
        resource=resource,
        known_at=datetime.fromisoformat(known_at) if known_at is not None else None,
        mode=mode,
        selections=versions,
        runtime_profile=pinned_profile,
        cache_mode=cache_mode,
    )
    receipt = project / ".research/runs" / f"{request.run_id}.json"
    record = service.submit(request, image, provider, values, receipt)
    typer.echo(
        json.dumps(
            {
                "run_id": record["run_id"],
                "receipt": str(receipt),
                "output_uri": record["output_uri"],
            }
        )
    )


@app.command("status")
def status(receipt: Path) -> None:
    typer.echo(json.dumps(service.status(receipt, config())))


@app.command("logs")
def logs(receipt: Path) -> None:
    typer.echo(service.logs(receipt, config()))


@app.command("cancel")
def cancel(receipt: Path) -> None:
    service.cancel(receipt, config())
    typer.echo("cancellation requested; verify terminal status")


@app.command("result")
def result(
    receipt: Annotated[Path | None, typer.Argument()] = None, manifest_uri: str | None = None
) -> None:
    if manifest_uri:
        record, manifest = service.from_manifest(manifest_uri)
    elif receipt:
        record = service.load(receipt)
        manifest = service.verify_result(record)
    else:
        raise ResearchError("provide a receipt or durable manifest URI")
    typer.echo(
        json.dumps(
            {
                "manifest_uri": record["output_uri"] + "/run-manifest.json",
                "outputs": [output.model_dump() for output in manifest.outputs],
                "metrics": manifest.metrics,
            }
        )
    )


@app.command("reproduce")
def reproduce(manifest_uri: str, receipt_directory: Path, provider: str = "local") -> None:
    record = service.reproduce(manifest_uri, provider, config(), receipt_directory)
    typer.echo(json.dumps({"run_id": record["run_id"], "output_uri": record["output_uri"]}))


@app.command("catalog")
def catalog(
    search: str = "",
    dataset: str | None = None,
    start: str | None = None,
    end: str | None = None,
    manifest_uri: str | None = None,
) -> None:
    config()
    from jobs.common.analysis import catalog as describe

    if manifest_uri:
        from jobs.common.research.catalog import resolve

        typer.echo(json.dumps(resolve(manifest_uri), default=str, sort_keys=True))
        return
    entries = describe()
    selected = {
        name: value
        for name, value in entries.items()
        if search.casefold() in (name + " " + json.dumps(value)).casefold()
    }
    if dataset:
        if start is None or end is None:
            raise ResearchError("snapshot discovery needs an explicit start/end date window")
        from jobs.common.research.catalog import window

        selected = {dataset: window(dataset, date.fromisoformat(start), date.fromisoformat(end))}
    typer.echo(json.dumps(selected, default=str, sort_keys=True))
