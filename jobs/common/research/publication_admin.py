"""Owner-only publication bootstrap and trusted, consistent backup/restore proof."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from psycopg import sql
from psycopg.types.json import Jsonb

from jobs.common.data_access.contracts import canonical_json
from jobs.common.data_access.incremental import StateStore
from jobs.common.data_access.models import Source
from jobs.common.private_files import assert_private, secure_file
from jobs.common.research.models import ResearchError
from jobs.common.research.publication_models import RetentionPolicy
from jobs.common.research.publication_store import FUNCTIONS, TABLES

ORDER = {
    "publication_policy": "id",
    "publication_capability": "login,capability",
    "publication_dataset": "login,dataset",
    "publication_record": "id",
    "publication_reference": "parent,child",
    "publication_review": "id",
    "publication_hold": "record_id,ticket",
    "publication_recovery": "record_id,backup_sha256",
    "publication_event": "id",
    "study_control": "hub,project",
    "study_template": "hub,project,id",
    "study_template_revision": "hub,project,id,revision",
    "study_policy": "hub,project,id",
    "study_record": "hub,project,id",
    "study_grant": "hub,project,record,username",
    "study_revision": "hub,project,record,revision",
    "study_operation": "hub,project,record,id",
}
STUDY_TABLES = tuple(name for name in ORDER if name.startswith("study_"))


def _study_backup_tables(connection, environment, project):
    row = connection.execute(
        "SELECT count(*),coalesce(bool_and(relrowsecurity AND relforcerowsecurity "
        "AND pg_has_role(session_user,relowner,'USAGE')),FALSE) FROM pg_class "
        "WHERE relnamespace='public'::regnamespace AND relname=ANY(%s)",
        (list(STUDY_TABLES),),
    ).fetchone()
    if row[0] == 0:
        return ()
    if row != (len(STUDY_TABLES), True):
        raise ResearchError("study backup authority incomplete or unsafe")
    present = connection.execute(
        "SELECT EXISTS(SELECT 1 FROM study_control s JOIN workspace_controller c ON c.hub=s.hub "
        "WHERE c.environment=%s AND s.project=%s AND c.project=s.project)",
        (environment, project),
    ).fetchone()[0]
    return STUDY_TABLES if present else ()


@contextmanager
def owner(source: Source, env: dict[str, str]):
    state = StateStore(source, env)
    try:
        if not state.postgres:
            raise ResearchError("publication maintenance requires native PostgreSQL")
        connection = state.connection
        connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        connection.execute("SET statement_timeout='60s'")
        connection.execute("SET lock_timeout='5s'")
        connection.execute("SET idle_in_transaction_session_timeout='120s'")
        row = connection.execute(
            "SELECT count(*)=%s AND coalesce(bool_and(pg_has_role(session_user,c.relowner,'USAGE') "
            "AND c.relrowsecurity AND c.relforcerowsecurity),false) FROM pg_class c "
            "JOIN pg_namespace n ON n.oid=c.relnamespace "
            "WHERE n.nspname='public' AND c.relname=ANY(%s)",
            (len(TABLES), list(TABLES)),
        ).fetchone()
        if row != (True,):
            raise ResearchError("publication maintenance requires the schema owner")
        yield connection
        connection.commit()
    except Exception:
        state.connection.rollback()
        raise
    finally:
        state.close()


def install(connection) -> None:
    connection.execute(Path(__file__).with_name("publication-schema.sql").read_text())


def install_completed_runs(connection) -> None:
    with connection.transaction():
        connection.execute(Path(__file__).with_name("publication-run-schema.sql").read_text())


def grant_completed_runs(connection, login: str, *, enabled: bool = True) -> None:
    connection.execute(
        sql.SQL(
            ("GRANT EXECUTE ON FUNCTION public.publication_run_put(TEXT,BYTEA) TO {}")
            if enabled
            else ("REVOKE EXECUTE ON FUNCTION public.publication_run_put(TEXT,BYTEA) FROM {}")
        ).format(sql.Identifier(login))
    )


def grant_runtime(connection, login: str) -> None:
    who = sql.Identifier(login)
    connection.execute(sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(who))
    connection.execute(
        sql.SQL("GRANT SELECT ON {} TO {}").format(
            sql.SQL(",").join(sql.Identifier("public", name) for name in TABLES), who
        )
    )
    for name in FUNCTIONS:
        signatures = connection.execute(
            "SELECT oid::regprocedure::text FROM pg_proc "
            "WHERE pronamespace='public'::regnamespace AND proname=%s",
            (name,),
        ).fetchall()
        for (signature,) in signatures:
            # Signature is obtained from pg_catalog, never caller text.
            connection.execute(
                sql.SQL("GRANT EXECUTE ON FUNCTION {} TO {}").format(sql.SQL(signature), who)
            )


def provision_policy(connection, policy: RetentionPolicy) -> None:
    row = connection.execute(
        "SELECT * FROM public.publication_policy WHERE id=%s", (policy.id,)
    ).fetchone()
    values = (
        policy.id,
        policy.environment,
        policy.project,
        policy.lifecycle,
        policy.minimum_seconds,
        policy.expiry_seconds,
        policy.delete_enabled,
        policy.approved_by,
        json.dumps(policy.download_roots),
    )
    if row is not None:
        if row != values:
            raise ResearchError("retention policy versions cannot be replaced; choose a new ID")
        return
    connection.execute(
        "INSERT INTO public.publication_policy VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)", values
    )


def allow_dataset(connection, login: str, dataset: str, *, cache: bool, report: bool) -> None:
    row = connection.execute(
        "SELECT p.revision,p.mapping_hash FROM public.research_identity i "
        "JOIN public.research_dataset_grant g ON g.login=i.login "
        "JOIN public.research_dataset_policy p ON p.environment=i.environment "
        "AND p.dataset=g.dataset "
        "WHERE i.login=%s AND p.dataset=%s",
        (login, dataset),
    ).fetchone()
    if row is None:
        raise ResearchError("publication permission requires an existing individual dataset grant")
    connection.execute(
        "INSERT INTO public.publication_dataset VALUES (%s,%s,%s,%s,%s,%s) "
        "ON CONFLICT(login,dataset) DO UPDATE SET policy_revision=excluded.policy_revision,"
        "mapping_hash=excluded.mapping_hash,allow_cache=excluded.allow_cache,allow_report=excluded.allow_report",
        (login, dataset, row[0], row[1], cache, report),
    )


def _columns(connection, table):
    rows = connection.execute(
        "SELECT a.attname,format_type(a.atttypid,a.atttypmod) FROM pg_attribute a "
        "WHERE a.attrelid=%s::regclass AND a.attnum>0 AND NOT a.attisdropped ORDER BY a.attnum",
        ("public." + table,),
    ).fetchall()
    return [r[0] for r in rows], [r[1] for r in rows]


def snapshot(connection, environment: str, project: str) -> dict:
    if connection.execute(
        "SELECT EXISTS(SELECT 1 FROM publication_record WHERE kind='agent' "
        "AND environment=%s AND project=%s)", (environment, project),
    ).fetchone()[0]:
        raise ResearchError("agent actions require full environment backup with agent authority")
    tables = {}
    extra = _study_backup_tables(connection, environment, project)
    if (
        not extra
        and connection.execute(
            "SELECT EXISTS(SELECT 1 FROM publication_record WHERE kind='study' "
            "AND environment=%s AND project=%s)",
            (environment, project),
        ).fetchone()[0]
    ):
        raise ResearchError("study payloads require their authority metadata backup")
    for table in (*TABLES, *extra):
        columns, types = _columns(connection, table)
        if table.startswith("study_"):
            where = (
                "EXISTS(SELECT 1 FROM public.workspace_controller c WHERE c.hub=t.hub "
                "AND c.environment=%s AND c.project=t.project) AND t.project=%s"
            )
        elif table in {"publication_policy", "publication_record", "publication_event"}:
            where = "t.environment=%s AND t.project=%s"
        elif table in {"publication_capability", "publication_dataset"}:
            where = (
                "EXISTS(SELECT 1 FROM public.research_identity i WHERE i.login=t.login "
                "AND i.environment=%s AND i.project=%s)"
            )
        elif table == "publication_review":
            where = (
                "EXISTS(SELECT 1 FROM public.publication_record r WHERE r.id=t.draft_id "
                "AND r.environment=%s AND r.project=%s)"
            )
        else:
            key = "parent" if table == "publication_reference" else "record_id"
            where = (
                "EXISTS(SELECT 1 FROM public.publication_record r WHERE r.id=t."
                + key
                + " AND r.environment=%s AND r.project=%s)"
            )
        query = sql.SQL(
            "SELECT t.* FROM {} t WHERE " + where + " ORDER BY " + ORDER[table] + " LIMIT 10001"
        ).format(sql.Identifier("public", table))
        rows = connection.execute(query, (environment, project)).fetchall()
        if len(rows) > 10000:
            raise ResearchError("publication backup row ceiling")
        encoded = []
        for row in rows:
            encoded.append(
                [
                    base64.b64encode(bytes(v)).decode()
                    if kind == "bytea" and v is not None
                    else v.astimezone(UTC).isoformat()
                    if isinstance(v, datetime)
                    else v
                    for v, kind in zip(row, types, strict=True)
                ]
            )
        tables[table] = {"columns": columns, "types": types, "rows": encoded}
    return {
        "schema_version": 2 if extra else 1,
        "environment": environment,
        "project": project,
        "tables": tables,
    }


def backup(
    source: Source, env: dict[str, str], environment: str, project: str, destination: Path
) -> dict:
    if env.get("RP_ENV") != environment:
        raise ResearchError("backup environment differs from owner context")
    if any(p.is_symlink() for p in (destination, *destination.parents)):
        raise ResearchError("backup cannot follow a symlink")
    assert_private(destination.parent)
    with owner(source, env) as connection:
        data = snapshot(connection, environment, project)
    raw = canonical_json(data)
    if len(raw) > 64_000_000:
        raise ResearchError("publication backup byte ceiling")
    descriptor = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(descriptor, "wb") as stream:
        secure_file(destination)
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    return {
        "sha256": hashlib.sha256(raw).hexdigest(),
        "bytes": len(raw),
        "rows": {name: len(table["rows"]) for name, table in data["tables"].items()},
    }


def _read_backup(
    path: Path, expected_sha256: str, environment: str, project: str
) -> tuple[dict, bytes]:
    assert_private(path)
    if path.is_symlink():
        raise ResearchError("backup cannot be a symlink")
    with path.open("rb") as stream:
        raw = stream.read(64_000_001)
    if len(raw) > 64_000_000 or hashlib.sha256(raw).hexdigest() != expected_sha256:
        raise ResearchError("backup differs from trusted checksum")
    value = json.loads(raw)
    if value.get("schema_version") not in {1, 2} or (
        value.get("environment"),
        value.get("project"),
    ) != (
        environment,
        project,
    ):
        raise ResearchError("backup environment/project differs from restore context")
    expected = (*TABLES, *STUDY_TABLES) if value["schema_version"] == 2 else TABLES
    if set(value.get("tables", {})) != set(expected):
        raise ResearchError("incomplete publication backup")
    for row in value["tables"]["publication_record"]["rows"]:
        names = value["tables"]["publication_record"]["columns"]
        record = dict(zip(names, row, strict=True))
        if record["kind"] == "study" and value["schema_version"] != 2:
            raise ResearchError("study revisions require their complete authority metadata backup")
        if (record["environment"], record["project"]) != (environment, project):
            raise ResearchError("foreign publication in backup")
        if record["payload"] is not None:
            payload = base64.b64decode(record["payload"], validate=True)
            if hashlib.sha256(payload).hexdigest() != record["sha256"]:
                raise ResearchError("backup publication payload integrity mismatch")
    for table in STUDY_TABLES if value["schema_version"] == 2 else ():
        data = value["tables"][table]
        for row in data["rows"]:
            record = dict(zip(data["columns"], row, strict=True))
            if record["project"] != project:
                raise ResearchError("foreign study authority in backup")
    return value, raw


def restore(
    source: Source,
    env: dict[str, str],
    environment: str,
    project: str,
    path: Path,
    expected_sha256: str,
) -> dict:
    if env.get("RP_ENV") != environment:
        raise ResearchError("restore environment differs from owner context")
    value, raw = _read_backup(path, expected_sha256, environment, project)
    with owner(source, env) as connection:
        if value["schema_version"] == 2:
            from jobs.common.studies.privacy import configure as private_database

            private_database(connection)
        if any(
            connection.execute(
                sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier("public", table))
            ).fetchone()[0]
            for table in value["tables"]
        ):
            raise ResearchError("publication restore target must be empty")
        for table in (*TABLES, *(STUDY_TABLES if value["schema_version"] == 2 else ())):
            data = value["tables"][table]
            if _columns(connection, table) != (data["columns"], data["types"]):
                raise ResearchError("publication restore schema mismatch")
            query = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
                sql.Identifier("public", table),
                sql.SQL(",").join(map(sql.Identifier, data["columns"])),
                sql.SQL(",").join(sql.Placeholder() for _ in data["columns"]),
            )
            for row in data["rows"]:
                values = [
                    base64.b64decode(v, validate=True)
                    if kind == "bytea" and v is not None
                    else Jsonb(v)
                    if kind == "jsonb"
                    else v
                    for kind, v in zip(data["types"], row, strict=True)
                ]
                connection.execute(query, values)
        restored = snapshot(connection, environment, project)
        if canonical_json(restored) != raw:
            raise ResearchError("restored publication digest differs from backup")
    return {
        "sha256": expected_sha256,
        "restored_digest": hashlib.sha256(raw).hexdigest(),
        "rows": {name: len(value["tables"][name]["rows"]) for name in TABLES},
        "row_security_preserved": True,
    }


def certify_recovery(
    source: Source,
    target: Source,
    env: dict[str, str],
    environment: str,
    project: str,
    path: Path,
    expected_sha256: str,
) -> dict:
    if env.get("RP_ENV") != environment:
        raise ResearchError("recovery certification environment differs from owner context")
    value, raw = _read_backup(path, expected_sha256, environment, project)
    with owner(target, env) as connection:
        target_identity = connection.execute(
            "SELECT current_database(),oid,inet_server_addr()::text,inet_server_port() "
            "FROM pg_database WHERE datname=current_database()"
        ).fetchone()
        restored = snapshot(connection, environment, project)
        if canonical_json(restored) != raw:
            raise ResearchError("recovery target does not match the trusted backup")
    records = value["tables"]["publication_record"]
    reviews = value["tables"]["publication_review"]
    review_hashes = {
        item["id"]: item["sha256"]
        for row in reviews["rows"]
        if (item := dict(zip(reviews["columns"], row, strict=True)))["payload"] is not None
    }
    with owner(source, env) as connection:
        source_identity = connection.execute(
            "SELECT current_database(),oid,inet_server_addr()::text,inet_server_port() "
            "FROM pg_database WHERE datname=current_database()"
        ).fetchone()
        if source_identity == target_identity:
            raise ResearchError("recovery proof requires an independent restored database")
        verified = []
        for values in records["rows"]:
            record = dict(zip(records["columns"], values, strict=True))
            if record["payload"] is None:
                continue
            current = connection.execute(
                "SELECT sha256,payload FROM public.publication_record "
                "WHERE id=%s AND environment=%s AND project=%s FOR SHARE",
                (record["id"], environment, project),
            ).fetchone()
            if (
                current is None
                or current[1] is None
                or current[0] != record["sha256"]
                or hashlib.sha256(bytes(current[1])).hexdigest() != record["sha256"]
            ):
                raise ResearchError("source changed before recovery certification")
            connection.execute(
                "INSERT INTO public.publication_recovery VALUES "
                "(%s,%s,%s,%s,clock_timestamp(),session_user,%s) ON CONFLICT DO NOTHING",
                (
                    record["id"],
                    record["sha256"],
                    expected_sha256,
                    hashlib.sha256(raw).hexdigest(),
                    Jsonb(review_hashes),
                ),
            )
            verified.append(record["id"])
    return {
        "backup_sha256": expected_sha256,
        "restored_digest": hashlib.sha256(raw).hexdigest(),
        "certified_records": len(verified),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    setup = sub.add_parser("install")
    setup.add_argument("--login", action="append", default=[])
    runs = sub.add_parser("install-runs")
    runs.add_argument("--login", action="append", default=[])
    writer = sub.add_parser("run-writer")
    writer.add_argument("login")
    writer.add_argument("--revoke", action="store_true")
    policy = sub.add_parser("policy")
    policy.add_argument("path", type=Path)
    capability = sub.add_parser("capability")
    capability.add_argument("login")
    capability.add_argument("capability", choices=("review", "operate", "read_published"))
    dataset = sub.add_parser("dataset")
    dataset.add_argument("login")
    dataset.add_argument("dataset")
    dataset.add_argument("--cache", action="store_true")
    dataset.add_argument("--report", action="store_true")
    for command in ("backup", "restore", "certify-recovery"):
        action = sub.add_parser(command)
        action.add_argument("--environment", required=True, choices=("dev", "stage", "prod"))
        action.add_argument("--project", required=True)
        action.add_argument("--path", type=Path, required=True)
        if command != "backup":
            action.add_argument("--sha256", required=True)
    args = parser.parse_args(argv)
    env = dict(os.environ)
    source = Source.model_validate_json(env.get("RP_RESEARCH_PUBLICATION_OWNER_CONFIG", ""))
    result: dict = {"state": "complete"}
    if args.command == "install":
        state = StateStore(source, env)
        try:
            if not state.postgres:
                raise ResearchError("publication bootstrap requires PostgreSQL")
            install(state.connection)
            for login in args.login:
                grant_runtime(state.connection, login)
            state.connection.commit()
        finally:
            state.close()
    elif args.command == "install-runs":
        with owner(source, env) as connection:
            install_completed_runs(connection)
            for login in args.login:
                grant_completed_runs(connection, login)
    elif args.command == "run-writer":
        with owner(source, env) as connection:
            grant_completed_runs(connection, args.login, enabled=not args.revoke)
    elif args.command in {"policy", "capability", "dataset"}:
        with owner(source, env) as connection:
            if args.command == "policy":
                raw = args.path.read_bytes()
                if len(raw) > 65536:
                    raise ResearchError("retention policy file exceeds its byte ceiling")
                provision_policy(connection, RetentionPolicy.model_validate_json(raw))
            elif args.command == "capability":
                connection.execute(
                    "INSERT INTO public.publication_capability VALUES (%s,%s) "
                    "ON CONFLICT DO NOTHING",
                    (args.login, args.capability),
                )
            else:
                allow_dataset(
                    connection, args.login, args.dataset, cache=args.cache, report=args.report
                )
    elif args.command == "backup":
        result = backup(source, env, args.environment, args.project, args.path)
    elif args.command == "restore":
        result = restore(source, env, args.environment, args.project, args.path, args.sha256)
    else:
        target = Source.model_validate_json(env.get("RP_RESEARCH_PUBLICATION_RESTORE_CONFIG", ""))
        result = certify_recovery(
            source, target, env, args.environment, args.project, args.path, args.sha256
        )
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
