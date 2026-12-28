"""Owner-provisioned synthetic load identities; never shares app SQL credentials."""

import hashlib
import json
import uuid

from psycopg import sql

from jobs.common.analysis import AnalysisPolicy
from jobs.common.dashboard import admin
from jobs.common.dashboard.models import Viewer
from jobs.common.workspaces import admin as workspace_admin
from jobs.common.workspaces.models import WorkspaceUser


def provision(f):
    db = f["owner"]
    secrets = json.loads(f["dashboard_env"]["RP_WORKSPACE_TEST_SECRETS"])
    bindings = dict(f["release"].data_bindings)
    admin.capacity(
        db,
        "dev",
        max_cpu=10,
        max_memory_gib=20,
        small_concurrency=10,
        approved_by="synthetic_owner",
    )
    for index in range(2, 10):
        suffix = uuid.uuid4().hex[:8]
        actor = "load_" + str(index)
        pair = {}
        for kind in ("human", "app"):
            roles = {
                name: f"dashload_{index}_{kind}_{name}_{suffix}"
                for name in ("reader", "auditor", "auth")
            }
            values, refs = {}, {}
            for name, role in roles.items():
                password = "owned-load-only-" + role
                f["admin"].execute(
                    sql.SQL(
                        "CREATE ROLE {} LOGIN PASSWORD {} NOINHERIT NOSUPERUSER "
                        "NOCREATEDB NOCREATEROLE NOBYPASSRLS"
                    ).format(sql.Identifier(role), sql.Literal(password))
                )
                f["dashboard_roles"][role] = role
                key = f"REX008_LOAD_{index}_{kind.upper()}_{name.upper()}"
                values[name] = key
                refs[key] = "owned-load/" + role
                secrets[refs[key]] = json.dumps({"password": password})
            template = f["workspace_users"]["alice"] if kind == "human" else f["accounts"]["alice"]
            raw = template.analysis.model_dump(mode="json")
            username = f"load_{kind}_{index}_{suffix}"
            raw["principal"] = username if kind == "human" else "dashboard_demo"
            for source in raw["data"]["sources"].values():
                source.update(user=roles["reader"], credential_env=values["reader"])
            raw["audit"].update(user=roles["auditor"], credential_env=values["auditor"])
            raw["governance"]["authority"].update(user=roles["auth"], credential_env=values["auth"])
            analysis = AnalysisPolicy.model_validate(raw)
            f["source_admin"].execute(
                sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(
                    sql.Identifier(roles["reader"])
                )
            )
            if kind == "app":
                f["source_admin"].execute(
                    sql.SQL(
                        "GRANT SELECT ON derived_bars,derived_positions,derived_publications TO {}"
                    ).format(sql.Identifier(roles["reader"]))
                )
            db.execute(
                sql.SQL("GRANT USAGE ON SCHEMA public TO {},{}").format(
                    sql.Identifier(roles["auditor"]), sql.Identifier(roles["auth"])
                )
            )
            db.execute(
                sql.SQL("GRANT INSERT ON analysis_query_event TO {}").format(
                    sql.Identifier(roles["auditor"])
                )
            )
            sources = {
                alias: {
                    "login": s.user,
                    "profile_hash": hashlib.sha256(s.model_dump_json().encode()).hexdigest(),
                }
                for alias, s in dict(analysis.data.sources, audit=analysis.audit).items()
            }
            db.execute(
                "INSERT INTO research_identity VALUES(%s,%s,%s,%s,'research',TRUE,%s)",
                (
                    roles["auth"],
                    analysis.principal,
                    analysis.project,
                    analysis.environment,
                    json.dumps(sources),
                ),
            )
            db.execute(
                sql.SQL(
                    "GRANT SELECT ON research_identity,research_dataset_policy,"
                    "research_dataset_grant,"
                    "research_approval,research_observation,research_quality_status TO {}"
                ).format(sql.Identifier(roles["auth"]))
            )
            db.execute(
                sql.SQL(
                    "GRANT INSERT ON research_governance_event,research_observation TO {}"
                ).format(sql.Identifier(roles["auth"]))
            )
            if kind == "app":
                for dataset, mapping in analysis.data.datasets.items():
                    if dataset not in {"ohlcv_hourly", "positions"}:
                        continue
                    db.execute(
                        "INSERT INTO research_dataset_grant VALUES(%s,%s,%s,%s,100,100)",
                        (
                            roles["auth"],
                            dataset,
                            '["query","export"]',
                            json.dumps(list(mapping.columns)),
                        ),
                    )
                    db.execute(
                        "INSERT INTO publication_dataset VALUES(%s,%s,'owner_v1',%s,TRUE,TRUE)",
                        (
                            roles["auth"],
                            dataset,
                            hashlib.sha256(mapping.model_dump_json().encode()).hexdigest(),
                        ),
                    )
            user = WorkspaceUser(
                username=username,
                hub=f["app"].hub,
                subject=username,
                issuer=f["config"].auth_issuer
                if kind == "human"
                else "jarvis-dashboard/" + f["app"].hub + "/demo",
                uid=1001000 + index * 2 + (kind == "app"),
                policy_id=f["workspace_policy"].id
                if kind == "human"
                else f["release"].workspace_policy,
                analysis=analysis,
                secret_refs=refs,
            )
            workspace_admin.user(db, user)
            pair[kind] = user
        human, app = pair["human"], pair["app"]
        admin.viewer(db, Viewer(app="demo", username=human.username, account=app.username))
        admin.member(db, f["app"].hub, "demo_group", human.username)
        f["workspace_users"][actor], f["accounts"][actor] = human, app
        bindings[app.username] = hashlib.sha256(app.model_dump_json().encode()).hexdigest()
    f["source_admin"].commit()
    db.commit()
    f["dashboard_env"]["RP_WORKSPACE_TEST_SECRETS"] = json.dumps(secrets)
    f["release"] = f["release"].model_copy(update={"data_bindings": bindings})
