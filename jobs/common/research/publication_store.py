"""Individual PostgreSQL publication authority; no runtime table mutation."""

from __future__ import annotations

import hashlib
import json
import uuid
from typing import Any

from jobs.common.analysis import AnalysisPolicy
from jobs.common.data_access.contracts import canonical_json
from jobs.common.research.governance import Controls, reject
from jobs.common.research.models import ResearchError

TABLES = (
    "publication_policy",
    "publication_capability",
    "publication_dataset",
    "publication_record",
    "publication_reference",
    "publication_review",
    "publication_hold",
    "publication_recovery",
    "publication_event",
)
FUNCTIONS = (
    "publication_put",
    "publication_review_reserve",
    "publication_review_seal",
    "publication_review_revoke",
    "publication_publish",
    "publication_set_hold",
    "publication_purge",
    "publication_readable",
    "publication_has_capability",
)


class PublicationStore:
    def __init__(self, policy: AnalysisPolicy, env: dict[str, str]):
        self.policy, self.env = policy, env
        self.controls = Controls(policy, env)

    def __enter__(self) -> PublicationStore:
        self.controls.__enter__()
        try:
            assert self.controls.store is not None
            self.connection = self.controls.store.connection
            self.connection.execute("SET statement_timeout='30s'")
            self.connection.execute("SET lock_timeout='5s'")
            self.connection.execute("SET idle_in_transaction_session_timeout='120s'")
            safe = self.connection.execute(
                "SELECT count(*)=%s AND coalesce(bool_and(c.relrowsecurity "
                "AND c.relforcerowsecurity "
                "AND NOT pg_has_role(session_user,c.relowner,'MEMBER') "
                "AND NOT has_table_privilege(session_user,c.oid,"
                "'INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER') "
                "AND NOT has_any_column_privilege(session_user,c.oid,"
                "'INSERT,UPDATE,REFERENCES')),false) "
                "FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace "
                "WHERE n.nspname='public' AND c.relname=ANY(%s)",
                (len(TABLES), list(TABLES)),
            ).fetchone()
            if safe != (True,):
                reject("unsafe_or_missing_publication_authority")
            self.connection.commit()
            self.identity = self.controls.check_identity()
            self.connection.commit()
            return self
        except Exception:
            self.controls.close()
            raise

    def __exit__(self, *args) -> None:
        self.controls.close()

    def _call(self, sql: str, values: tuple = ()) -> Any:
        try:
            self.controls.check_identity()
            result = self.connection.execute(sql, values).fetchone()
            self.connection.commit()
            return result
        except Exception as error:
            self.connection.rollback()
            if getattr(getattr(error, "diag", None), "message_primary", "") == (
                "publication deterministic cache conflict"
            ):
                raise ResearchError("deterministic cache results disagree") from None
            raise ResearchError("publication database operation denied or unresolved") from None

    def put(
        self, kind: str, policy: str, value: dict, *, producer: str, refs: tuple[str, ...] = ()
    ) -> str:
        raw = canonical_json(value)
        if len(raw) > 16_000_000:
            reject("publication_byte_ceiling")
        row = self._call(
            "SELECT public.publication_put(%s,%s,%s,%s,%s)",
            (kind, policy, raw, producer, list(refs)),
        )
        return str(row[0])

    def get(self, record_id: str) -> dict[str, Any]:
        row = self._call(
            "SELECT id,kind,sha256,payload,metadata,inputs,logical_key,created_at,retain_until,"
            "expires_at,purged_at,policy_id,lifecycle,environment,project,login,principal "
            "FROM public.publication_record WHERE id=%s",
            (record_id,),
        )
        if row is None:
            reject("publication_not_visible")
        keys = (
            "id",
            "kind",
            "sha256",
            "payload",
            "metadata",
            "inputs",
            "logical_key",
            "created_at",
            "retain_until",
            "expires_at",
            "purged_at",
            "policy_id",
            "lifecycle",
            "environment",
            "project",
            "login",
            "principal",
        )
        result = dict(zip(keys, row, strict=True))
        if result["payload"] is not None:
            raw = bytes(result["payload"])
            if hashlib.sha256(raw).hexdigest() != result["sha256"]:
                reject("publication_integrity_failure")
            result["value"] = json.loads(raw)
        return result

    def cache(self, key: str) -> dict[str, Any] | None:
        row = self._call(
            "SELECT id FROM public.publication_record WHERE kind='cache' AND logical_key=%s "
            "AND login=session_user AND payload IS NOT NULL "
            "AND (expires_at IS NULL OR expires_at>clock_timestamp()) "
            "ORDER BY created_at DESC,id LIMIT 1",
            (key,),
        )
        return self.get(row[0]) if row else None

    def require_inputs(self, inputs, mode: str) -> None:
        for pin in inputs:
            rule = self.controls.rule(pin.dataset)
            row = self._call(
                "SELECT policy_revision,mapping_hash,allow_cache,allow_report "
                "FROM public.publication_dataset WHERE login=session_user AND dataset=%s",
                (pin.dataset,),
            )
            if (
                row is None
                or row[0] != rule.revision
                or row[1] != pin.mapping_hash
                or "no_export" in rule.restrictions
                or not row[2 if mode == "cache" else 3]
            ):
                reject("publication_dataset_permission_missing_or_changed")

    def reserve_review(self, draft: str, policy: str, ttl: int = 3600) -> dict:
        identifier = uuid.uuid4().hex
        row = self._call(
            "SELECT id,draft_id,reviewer_login,reviewer_principal,policy_id,reserved_at,expires_at "
            "FROM public.publication_review_reserve(%s,%s,%s,%s)",
            (identifier, draft, policy, ttl),
        )
        return dict(
            zip(
                (
                    "id",
                    "draft_id",
                    "reviewer_login",
                    "reviewer_principal",
                    "policy_id",
                    "reserved_at",
                    "expires_at",
                ),
                row,
                strict=True,
            )
        )

    def seal_review(self, review: str, bundle: dict) -> str:
        return str(
            self._call(
                "SELECT public.publication_review_seal(%s,%s)", (review, canonical_json(bundle))
            )[0]
        )

    def publish(self, review: str) -> str:
        return str(self._call("SELECT public.publication_publish(%s)", (review,))[0])

    def revoke_review(self, review: str) -> None:
        self._call("SELECT public.publication_review_revoke(%s)", (review,))

    def hold(self, record: str, ticket: str, *, release: bool = False) -> None:
        self._call("SELECT public.publication_set_hold(%s,%s,%s)", (record, ticket, release))

    def purge(self, record: str, *, dry_run: bool = True) -> str:
        return str(self._call("SELECT public.publication_purge(%s,%s)", (record, dry_run))[0])
