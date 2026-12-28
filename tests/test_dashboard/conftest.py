"""Owned native app identities and independent publisher/reviewer SQL logins."""

import base64
import hashlib
import json
import os
import uuid

import pytest
from psycopg import sql

from jobs.common.analysis import AnalysisPolicy
from jobs.common.dashboard import admin
from jobs.common.dashboard.models import App, Release, Viewer
from jobs.common.dashboard.publication import DashboardStore
from jobs.common.data_access.contracts import canonical_json
from jobs.common.research.publication_admin import provision_policy
from jobs.common.research.publication_models import RetentionPolicy
from jobs.common.workspaces import admin as workspace_admin
from jobs.common.workspaces.models import WorkspaceUser
from jobs.common.workspaces.store import Registry
from tests.test_workspaces.conftest import derived_database as derived_database
from tests.test_workspaces.conftest import governed_native as governed_native
from tests.test_workspaces.conftest import publication as publication
from tests.test_workspaces.conftest import workspace as workspace


@pytest.fixture
def dashboard(workspace):
    f = workspace
    db = f["owner"]
    admin.install(db)
    admin.grant_controller(db, f["controller_login"])
    for actor in ("alice", "bob", "ops"):
        admin.grant_publisher(db, f["roles"][actor])
    app = App(id="demo", hub=f["config"].hub, owner=f["workspace_users"]["alice"].username)
    admin.app(db, app)
    db.commit()
    native = os.environ.get("JARVIS_TEST_WORKSPACE_NATIVE") == "1"
    if native:
        from tests.test_dashboard.native_worker import manifest as native_manifest

        manifest = native_manifest(f)
    else:
        _, manifest = f["run"](mode="bypass")
    policy = f["workspace_policy"].model_copy(
        update={
            "id": "dashboard_runtime_v1",
            "profile": f["workspace_policy"].profile.model_copy(
                update={
                    "lock_hash": manifest.request.dependency_lock_hash,
                }
            ),
            "max_sessions": 10,
            "max_cpu": 10,
            "max_memory_gib": 20,
        }
    )
    workspace_admin.policy(db, policy)
    provision_policy(
        db,
        RetentionPolicy(
            id="dashboard_retention_v1",
            environment="dev",
            project="test_project",
            lifecycle="published",
            minimum_seconds=604800,
            expiry_seconds=604800,
            delete_enabled=True,
            approved_by="synthetic_owner",
        ),
    )
    db.commit()
    suffix = uuid.uuid4().hex[:8]
    roles = {
        key: "dash_" + key + "_" + suffix
        for key in (
            "reader_a",
            "reader_b",
            "reader_c",
            "auditor_a",
            "auditor_b",
            "auditor_c",
            "auth_a",
            "auth_b",
            "auth_c",
        )
    }
    for key, role in roles.items():
        f["admin"].execute(
            sql.SQL(
                "CREATE ROLE {} LOGIN PASSWORD {} NOINHERIT NOSUPERUSER "
                "NOCREATEDB NOCREATEROLE NOBYPASSRLS"
            ).format(sql.Identifier(role), sql.Literal("owned-synthetic-" + key))
        )
    accounts = {}
    environments = {}
    try:
        for label in ("a", "b", "c"):
            f["source_admin"].execute(
                sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(
                    sql.Identifier(roles["reader_" + label])
                )
            )
            if label != "c":
                f["source_admin"].execute(
                    sql.SQL(
                        "GRANT SELECT ON derived_bars,derived_positions,derived_publications TO {}"
                    ).format(sql.Identifier(roles["reader_" + label]))
                )
            db.execute(
                sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(
                    sql.Identifier(roles["auditor_" + label])
                )
            )
            db.execute(
                sql.SQL("GRANT INSERT ON analysis_query_event TO {}").format(
                    sql.Identifier(roles["auditor_" + label])
                )
            )
        f["source_admin"].commit()
        secret_map = json.loads(f["controller_env"]["RP_WORKSPACE_TEST_SECRETS"])
        for label, human in (("a", "alice"), ("b", "bob"), ("c", "third")):
            raw = f["workspace_users"]["alice"].analysis.model_dump(mode="json")
            raw["principal"] = "denied_viewer" if label == "c" else "dashboard_demo"
            for source in raw["data"]["sources"].values():
                source.update(user=roles["reader_" + label], credential_env="REX008_DASH_READER")
            raw["audit"].update(
                user=roles["auditor_" + label], credential_env="REX008_DASH_AUDITOR"
            )
            raw["governance"]["authority"].update(
                user=roles["auth_" + label], credential_env="REX008_DASH_AUTH_" + label.upper()
            )
            analysis = AnalysisPolicy.model_validate(raw)
            source_logins = {
                alias: {
                    "login": src.user,
                    "profile_hash": hashlib.sha256(src.model_dump_json().encode()).hexdigest(),
                }
                for alias, src in dict(analysis.data.sources, audit=analysis.audit).items()
            }
            login = roles["auth_" + label]
            db.execute(
                "INSERT INTO research_identity VALUES(%s,%s,%s,%s,'research',TRUE,%s)",
                (
                    login,
                    analysis.principal,
                    analysis.project,
                    analysis.environment,
                    json.dumps(source_logins),
                ),
            )
            who = sql.Identifier(login)
            db.execute(sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(who))
            db.execute(
                sql.SQL(
                    "GRANT SELECT ON research_identity,research_dataset_policy,"
                    "research_dataset_grant,"
                    "research_approval,research_observation,research_quality_status TO {}"
                ).format(who)
            )
            db.execute(
                sql.SQL(
                    "GRANT INSERT ON research_governance_event,research_observation TO {}"
                ).format(who)
            )
            for dataset, mapping in analysis.data.datasets.items():
                if label == "c" or dataset not in {"ohlcv_hourly", "positions"}:
                    continue
                db.execute(
                    "INSERT INTO research_dataset_grant VALUES(%s,%s,%s,%s,100,100)",
                    (login, dataset, '["query","export"]', json.dumps(list(mapping.columns))),
                )
                db.execute(
                    "INSERT INTO publication_dataset VALUES(%s,%s,'owner_v1',%s,TRUE,TRUE)",
                    (
                        login,
                        dataset,
                        hashlib.sha256(mapping.model_dump_json().encode()).hexdigest(),
                    ),
                )
            bindings = {
                "REX008_DASH_READER": "reader_" + label,
                "REX008_DASH_AUDITOR": "auditor_" + label,
                "REX008_DASH_AUTH_" + label.upper(): "auth_" + label,
            }
            refs = {key: "owned-dashboard/" + role for key, role in bindings.items()}
            values = {
                key: json.dumps({"password": "owned-synthetic-" + role})
                for key, role in bindings.items()
            }
            secret_map.update({refs[key]: value for key, value in values.items()})
            username = "denied_" + suffix if label == "c" else "dash_" + label + "_" + suffix
            user = WorkspaceUser(
                username=username,
                hub=app.hub,
                subject=username if label == "c" else f["workspace_users"][human].username,
                issuer=(
                    f["config"].auth_issuer
                    if label == "c"
                    else "jarvis-dashboard/" + app.hub + "/" + app.id
                ),
                uid=100003 if label == "c" else 100201 + (label == "b"),
                policy_id=f["workspace_policy"].id if label == "c" else policy.id,
                analysis=analysis,
                secret_refs=refs,
            )
            workspace_admin.user(db, user)
            if label == "c":
                f["workspace_users"][human] = user
                continue
            admin.viewer(
                db,
                Viewer(
                    app=app.id, username=f["workspace_users"][human].username, account=user.username
                ),
            )
            accounts[human] = user
            environments[human] = values | {
                "RP_ENV": "dev",
                "RP_ANALYSIS_MODE": "governed",
                "RP_ANALYSIS_CONFIG": analysis.model_dump_json(),
            }
        admin.group(db, app.hub, "demo_group")
        admin.member(db, app.hub, "demo_group", f["workspace_users"]["bob"].username)
        db.commit()
        env = f["controller_env"] | {"RP_WORKSPACE_TEST_SECRETS": json.dumps(secret_map)}
        release = Release(
            app=app.id,
            manifest=manifest,
            source={
                name: base64.b64encode((f["project"] / name).read_bytes()).decode()
                for name in manifest.code.source_files
            },
            entrypoint="notebooks/marimo/study.py",
            workspace_policy=policy.id,
            data_bindings={
                u.username: hashlib.sha256(u.model_dump_json().encode()).hexdigest()
                for u in accounts.values()
            },
            audience_users=(f["workspace_users"]["alice"].username,),
            audience_groups=("demo_group",),
            parameter_schema={
                "type": "object",
                "properties": {"scale": {"type": "number", "minimum": 0, "maximum": 100}},
                "additionalProperties": False,
            },
            data_disclosure=(
                "Owned synthetic aggregate metrics only; no raw downloads or real-market access."
            ),
            readiness_parameters=manifest.request.parameters,
            readiness_metrics_sha256=hashlib.sha256(canonical_json(manifest.metrics)).hexdigest(),
        )

        def publisher(actor="alice"):
            policy = f["policies"][actor]
            if actor in f["workspace_users"]:
                # The host publisher uses the same sealed source profiles as
                # the native workspace, with its separate host authority path.
                policy = f["workspace_users"][actor].analysis.model_copy(
                    update={"governance": policy.governance}
                )
            return DashboardStore(policy, f["environment"](actor))

        def controller(statement, values=()):
            with Registry(f["config"], env) as registry:
                result = registry.db.execute(statement, values).fetchone()
                registry.db.commit()
                return result

        yield f | {
            "app": app,
            "release": release,
            "accounts": accounts,
            "dashboard_env": env,
            "data_environments": environments,
            "publisher": publisher,
            "controller": controller,
            "dashboard_roles": roles,
        }
    finally:
        db.rollback()
        f["source_admin"].rollback()
        for role in roles.values():
            db.execute(sql.SQL("DROP OWNED BY {}").format(sql.Identifier(role)))
            f["source_admin"].execute(sql.SQL("DROP OWNED BY {}").format(sql.Identifier(role)))
        db.commit()
        f["source_admin"].commit()
        for role in roles.values():
            f["admin"].execute(sql.SQL("DROP ROLE {}").format(sql.Identifier(role)))
