"""Native individually authenticated publication fixtures; synthetic data only."""

import hashlib
import json
import os
import subprocess
import sys
from datetime import date

import pytest
from psycopg import sql

from ctl.research.scaffold import initialize
from ctl.research.service import from_manifest
from jobs.common.analysis import AnalysisPolicy
from jobs.common.research.api import prepare
from jobs.common.research.project import source_contract
from jobs.common.research.publication_admin import grant_runtime, install, provision_policy
from jobs.common.research.publication_models import RetentionPolicy
from tests.test_governance.conftest import (
    actor_environment,
)
from tests.test_governance.conftest import (
    derived_database as derived_database,
)
from tests.test_governance.conftest import (
    governed_native as governed_native,
)

DAY = date(2026, 12, 20)


@pytest.fixture
def publication(governed_native, derived_database, monkeypatch, tmp_path):
    f = governed_native
    owner = f["owner"]
    install(owner)
    downloads = tmp_path / "downloads"
    downloads.mkdir(mode=0o700)
    for identifier, state, minimum, expiry, deletion in [
        ("scratch_v1", "scratch", 0, 0, True),
        ("active_v1", "active", 0, 3600, True),
        ("published_v1", "published", 60, None, False),
        ("regulated_v1", "regulated", 3600, None, False),
    ]:
        provision_policy(
            owner,
            RetentionPolicy(
                id=identifier,
                environment="dev",
                project="test_project",
                lifecycle=state,
                minimum_seconds=minimum,
                expiry_seconds=expiry,
                delete_enabled=deletion,
                approved_by="synthetic_owner",
                download_roots=(str(downloads),),
            ),
        )
    for actor in ("alice", "bob", "ops"):
        grant_runtime(owner, f["roles"][actor])
    for capability in ("review", "operate", "read_published"):
        owner.execute(
            "INSERT INTO publication_capability VALUES (%s,%s)", (f["roles"]["ops"], capability)
        )
    mapping = (
        f["policies"]["alice"]
        .data.datasets["positions"]
        .model_copy(update={"calendar": "UTC_calendar"})
    )
    owner.execute(
        "INSERT INTO research_dataset_policy VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
        (
            "dev",
            "positions",
            "owner_v1",
            hashlib.sha256(mapping.model_dump_json().encode()).hexdigest(),
            "internal",
            json.dumps(dict.fromkeys(mapping.columns, "internal")),
            "[]",
            "{}",
        ),
    )
    policies = {}
    for actor in ("alice", "bob"):
        raw = f["policies"][actor].model_dump(mode="json")
        for dataset in ("positions", "ohlcv_hourly"):
            raw["data"]["datasets"][dataset]["calendar"] = "UTC_calendar"
        raw["catalog"]["ohlcv_hourly"]["calendar"] = "UTC_calendar"
        raw["grants"]["positions"] = {"max_rows": 100, "timeout_seconds": 30}
        raw["catalog"]["positions"] = {
            "description": "Synthetic historical membership",
            "owner": mapping.contract.owner,
            "license": "synthetic_fixture_only",
            "quality": "validated",
            "calendar": mapping.calendar,
            "adjustments": "not_applicable",
            "classification": "internal",
        }
        policies[actor] = AnalysisPolicy.model_validate(raw)
        who = f["roles"][actor]
        owner.execute("UPDATE research_dataset_grant SET bulk_rows=max_rows WHERE login=%s", (who,))
        owner.execute(
            "INSERT INTO research_dataset_grant VALUES (%s,%s,%s,%s,%s,%s)",
            (who, "positions", '["query","export"]', json.dumps(list(mapping.columns)), 100, 100),
        )
        f["source_admin"].execute(
            sql.SQL("GRANT SELECT ON derived_positions TO {}").format(
                sql.Identifier(f["roles"]["reader_" + actor])
            )
        )
        for dataset in ("ohlcv_hourly", "positions"):
            current = policies[actor].data.datasets[dataset]
            owner.execute(
                "INSERT INTO publication_dataset VALUES (%s,%s,%s,%s,TRUE,TRUE)",
                (
                    who,
                    dataset,
                    "owner_v1",
                    hashlib.sha256(current.model_dump_json().encode()).hexdigest(),
                ),
            )
    ops = policies["alice"].model_dump(mode="json")
    owner.execute(
        "UPDATE research_dataset_policy SET mapping_hash=%s WHERE dataset='ohlcv_hourly'",
        (
            hashlib.sha256(
                policies["alice"].data.datasets["ohlcv_hourly"].model_dump_json().encode()
            ).hexdigest(),
        ),
    )
    ops["principal"] = "ops"
    ops["governance"]["authority"].update(user=f["roles"]["ops"], credential_env="REX004_AUTH_OPS")
    policies["ops"] = AnalysisPolicy.model_validate(ops)
    f["source_admin"].commit()
    owner.commit()
    project = tmp_path / "project"
    initialize(project, "test_project", "maintainer")
    for name, value in (
        ("user.name", "Synthetic Fixture"),
        ("user.email", "fixture@example.invalid"),
    ):
        subprocess.run(
            ["git", "-C", str(project), "config", name, value], check=True, capture_output=True
        )
    path = project / "research.toml"
    path.write_text(
        path.read_text()
        .replace('dataset = "universe"', 'dataset = "positions"')
        .replace('dataset = "prices"', 'dataset = "ohlcv_hourly"')
        .replace("deterministic = false", 'deterministic = true\npolicy = "active_v1"')
    )
    subprocess.run(
        ["git", "-C", str(project), "add", "research.toml"], check=True, capture_output=True
    )
    subprocess.run(
        ["git", "-C", str(project), "commit", "-m", "Pin native synthetic inputs and cache policy"],
        check=True,
        capture_output=True,
    )

    def environment(actor="alice"):
        if actor == "ops":
            values = {
                "RP_ENV": "dev",
                "RP_ANALYSIS_MODE": "governed",
                "REX004_AUTH_OPS": f["env"]["REX004_AUTH_OPS"],
            }
        else:
            values = actor_environment(f, actor)
        return values | {
            "RP_ANALYSIS_CONFIG": policies[actor].model_dump_json(),
            "RP_CLOUD": "local",
            "RP_LOCAL_ROOT": str(tmp_path / "outputs"),
        }

    def request(actor="alice", mode="use", parameters=None):
        with monkeypatch.context() as context:
            for key, value in environment(actor).items():
                context.setenv(key, value)
            return prepare(
                project,
                DAY,
                image_digest="sha256:" + "a" * 64,
                seed=17,
                cache_mode=mode,
                parameters=parameters,
            )

    def run(actor="alice", mode="use"):
        selected = request(actor, mode)
        build = source_contract(project)
        build_file = tmp_path / "build.json"
        build_file.write_text(build.model_dump_json())
        worker = (
            dict(os.environ)
            | environment(actor)
            | {
                "RP_RESEARCH_REQUEST": selected.model_dump_json(),
                "RP_IMAGE_DIGEST": selected.image_digest,
                "RP_RESOURCE_CLASS": selected.resource_class,
                "PYTHONHASHSEED": str(selected.seed),
                "RP_RESEARCH_PROJECT_ROOT": str(project),
                "RP_RESEARCH_BUILD_FILE": str(build_file),
                "RP_RESEARCH_PLATFORM_LOCK": str(project / "environment/uv.lock"),
            }
        )
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "jobs.research",
                "--date",
                str(DAY),
                "--run-id",
                selected.run_id,
            ],
            env=worker,
            capture_output=True,
            text=True,
            timeout=60,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        uri = str(
            tmp_path / "outputs" / "artifacts/research" / selected.run_id / "run-manifest.json"
        )
        return uri, from_manifest(uri)[1]

    return f | {
        "policies": policies,
        "environment": environment,
        "request": request,
        "run": run,
        "project": project,
        "downloads": downloads,
        "publish_snapshot": derived_database[0],
        "bars": derived_database[1],
    }
