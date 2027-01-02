"""Owned synthetic native authority; no deployment or real user data."""

import hashlib
import json
import os
import uuid
from pathlib import Path

import pytest
from psycopg import sql

from jobs.common.analysis import AnalysisPolicy
from jobs.common.profiles import POLICY, digest
from jobs.common.research.publication_admin import provision_policy
from jobs.common.research.publication_models import RetentionPolicy
from jobs.common.resources import Admission, AdmissionConfig
from jobs.common.workspaces import admin
from jobs.common.workspaces.models import HubConfig, WorkspacePolicy, WorkspaceUser
from tests.test_publication.conftest import derived_database as derived_database
from tests.test_publication.conftest import governed_native as governed_native
from tests.test_publication.conftest import publication as publication


@pytest.fixture
def workspace(publication, tmp_path, request):
    f = publication
    native = os.environ.get("JARVIS_TEST_WORKSPACE_NATIVE") == "1"
    spec = (
        json.loads(Path(os.environ["JARVIS_WORKSPACE_IMAGE_SPEC"]).read_text()) if native else None
    )
    db = f["owner"]
    suffix = uuid.uuid4().hex[:10]
    login = "ws_controller_" + suffix
    f["admin"].execute(
        sql.SQL("CREATE ROLE {} LOGIN PASSWORD {} NOINHERIT").format(
            sql.Identifier(login), sql.Literal("test-controller-only")
        )
    )
    who = sql.Identifier(login)

    def cleanup_role():
        db.rollback()
        db.execute(sql.SQL("DROP OWNED BY {}").format(who))
        db.commit()
        f["admin"].execute(sql.SQL("DROP ROLE {}").format(who))

    request.addfinalizer(cleanup_role)
    admin.install(db)
    db.execute(
        "INSERT INTO workspace_controller VALUES (%s,%s,%s,%s,TRUE)",
        (login, "rex006", "dev", "test_project"),
    )
    admin.grant_controller(db, login)
    provision_policy(
        db,
        RetentionPolicy(
            id="workspace_retention_v1",
            environment="dev",
            project="test_project",
            lifecycle="active",
            minimum_seconds=1800 if native else 600,
            expiry_seconds=None,
            approved_by="synthetic_owner",
        ),
    )
    inventory = {"numpy": "fixture", "polars": "fixture", "pyarrow": "fixture"}
    if getattr(request, "param", None) == "full_inventory":
        inventory.update({f"synthetic_package_{i:04d}": "0.0.0" for i in range(500)})
    policy = WorkspacePolicy.model_validate(
        {
            "id": "workspace_v1",
            "hub": "rex006",
            "environment": "dev",
            "project": "test_project",
            "approved_by": "synthetic_owner",
            "image": "sha256:" + "a" * 64,
            "image_digest": "sha256:" + "a" * 64,
            "profile": {
                "profile": "core",
                "cloud": "gcp",
                "architecture": "amd64",
                "policy_hash": digest(POLICY),
                "lock_hash": "a" * 64,
                "inventory": inventory,
                "inventory_hash": digest(inventory),
            },
            "resource": "small",
            "ttl_seconds": 300,
            "idle_seconds": 60,
            "home_bytes": 32 * 1024**2,
            "scratch_bytes": 1024**2,
            "pids": 64,
            "max_sessions": 2,
            "max_cpu": 2,
            "max_memory_gib": 4,
            "checkpoint_seconds": 5,
            "retention_policy": "workspace_retention_v1",
            "egress": [],
        }
    )
    if getattr(request, "param", None) == "agent_kernel":
        spec = json.loads(Path(os.environ["JARVIS_TEST_AGENT_KERNEL_SPEC"]).read_text())
        policy = WorkspacePolicy.model_validate(
            policy.model_dump(mode="json")
            | {"image": spec["image"], "image_digest": spec["image"], "profile": spec["profile"]}
        )
    if native:
        import docker

        gateway = docker.from_env().networks.get("bridge").attrs["IPAM"]["Config"][0]["Gateway"]
        data = policy.model_dump(mode="json")
        data.update(
            image=spec["image"],
            image_digest=spec["image"].rsplit("@", 1)[-1],
            profile=spec["profile"],
            ttl_seconds=900,
            idle_seconds=120,
            home_bytes=64 * 1024**2,
            pids=128,
            egress=[
                {"hostname": "db.rex006.test", "address": gateway, "port": f["params"]["port"]}
            ],
        )
        policy = WorkspacePolicy.model_validate(data)
    admin.policy(db, policy)
    users = {}
    for index, actor in enumerate(("alice", "bob")):
        analysis = f["policies"][actor]
        if native:
            data = analysis.model_dump(mode="json")
            for source in [
                *data["data"]["sources"].values(),
                data["audit"],
                data["governance"]["authority"],
            ]:
                source.update(
                    host="db.rex006.test",
                    sslmode="verify-full",
                    sslrootcert="/run/workspace/ca.pem",
                )
            analysis = AnalysisPolicy.model_validate(data)
            old = json.loads(
                db.execute(
                    "SELECT source_logins FROM research_identity WHERE login=%s",
                    (f["roles"][actor],),
                ).fetchone()[0]
            )
            for alias, source in dict(analysis.data.sources, audit=analysis.audit).items():
                old[alias] = {
                    "login": source.user,
                    "profile_hash": hashlib.sha256(source.model_dump_json().encode()).hexdigest(),
                }
            db.execute(
                "UPDATE research_identity SET source_logins=%s WHERE login=%s",
                (json.dumps(old), f["roles"][actor]),
            )
        username = f["roles"][actor] if native else actor
        assert analysis.governance is not None
        sources = [*analysis.data.sources.values(), analysis.audit, analysis.governance.authority]
        user = WorkspaceUser(
            username=username,
            hub="rex006",
            subject=username,
            issuer="pam:rex006",
            uid=100001 + index,
            policy_id=policy.id,
            analysis=analysis,
            secret_refs={
                s.credential_env: "test/" + actor + "/" + s.credential_env for s in sources
            },
        )
        admin.user(db, user)
        users[actor] = user
    db.execute("INSERT INTO workspace_operator VALUES (%s)", (users["alice"].username,))
    db.execute(
        "INSERT INTO workspace_share VALUES ('team_notes','rex006',%s,0,NULL)",
        (users["alice"].username,),
    )
    db.commit()
    authority = f["policies"]["alice"].governance.authority.model_copy(
        update={"user": login, "credential_env": "REX006_CONTROLLER"}
    )
    owner = authority.model_copy(update={"user": "postgres", "credential_env": "REX004_ADMIN"})
    with_admission = Admission(
        AdmissionConfig(state=owner, initialize=True, managed=True), f["env"]
    )
    with_admission.close()
    who = sql.Identifier(login)
    db.execute(sql.SQL("GRANT SELECT,INSERT ON resource_scope,resource_attempt TO {}").format(who))
    db.execute(sql.SQL("GRANT UPDATE(scope) ON resource_scope TO {}").format(who))
    db.execute(sql.SQL("GRANT UPDATE(status) ON resource_attempt TO {}").format(who))
    db.commit()
    config = HubConfig(
        hub="rex006",
        environment="dev",
        project="test_project",
        root=tmp_path / "hub",
        authority=authority,
        admission=AdmissionConfig(state=authority, managed=True),
        public_url="http://hub.rex006.test:8000",
        subdomain_host="http://hub.rex006.test:8000",
        auth="pam",
        auth_issuer="pam:rex006",
        secret_provider="test",
    )
    env = f["env"] | {"REX006_CONTROLLER": json.dumps({"password": "test-controller-only"})}
    env["RP_WORKSPACE_TEST_SECRETS"] = json.dumps(
        {ref: f["env"][key] for u in users.values() for key, ref in u.secret_refs.items()}
    )
    yield f | {
        "config": config,
        "controller_login": login,
        "controller_env": env,
        "workspace_users": users,
        "workspace_policy": policy,
    }
