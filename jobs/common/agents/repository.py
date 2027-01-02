"""One explicit GitHub App/repository; new immutable branch and draft PR only."""

import hashlib
import json
import re
import time
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Literal

import httpx
from pydantic import Field, field_validator

from jobs.common.agents.action_models import AgentRepositoryPath, RepositoryName
from jobs.common.agents.executor import EffectNotStarted, EffectResult
from jobs.common.agents.service import source_view
from jobs.common.data_access import deadline
from jobs.common.data_access.contracts import canonical_json
from jobs.common.data_access.models import Model, Name
from jobs.common.projects.models import ProjectConflict, ProjectUnavailable

API = "https://api.github.com"
VERSION = "2026-03-10"
PERMISSIONS = {"contents": "write", "pull_requests": "write"}


class RepositoryProfile(Model):
    classification: Literal["synthetic"]
    repository: RepositoryName
    repository_id: int = Field(ge=1)
    app_id: int = Field(ge=1)
    installation_id: int = Field(ge=1)
    private_key_file: Path
    author_name: str = Field(min_length=1, max_length=100, pattern=r"^[^\r\n<>]+$")
    author_email: str = Field(
        min_length=3, max_length=200, pattern=r"^[A-Za-z0-9._+-]+@[A-Za-z0-9.-]+$"
    )

    @field_validator("private_key_file")
    @classmethod
    def absolute_key(cls, value):
        if not value.is_absolute():
            raise ValueError("explicit absolute App key path required")
        return value


class Configuration(Model):
    schema_version: Literal[1] = 1
    profiles: dict[Name, RepositoryProfile] = Field(min_length=1, max_length=16)


def profile_hash(profile):
    return hashlib.sha256(canonical_json(profile.model_dump(mode="json"))).hexdigest()


def configuration(env):
    from ctl.agent_client import read_private

    try:
        return Configuration.model_validate_json(
            read_private(env["RP_AGENT_REPOSITORY_PROFILES_FILE"], 64000)
        )
    except (KeyError, ValueError, OSError):
        raise ProjectUnavailable("explicit private repository profile unavailable") from None


def selected(service, grant, data):
    scope = grant.policy.repository
    if (
        scope is None
        or data.repository != scope.repository
        or data.base_commit != scope.base_commit
    ):
        raise ProjectConflict("repository proposal scope changed")
    profile = configuration(service.env).profiles.get(scope.profile)
    if (
        profile is None
        or profile.repository != scope.repository
        or profile_hash(profile) != scope.profile_sha256
    ):
        raise ProjectConflict("approved repository profile changed")
    return scope, profile


def validate(service, native, grant, user, data):
    scope, _ = selected(service, grant, data)
    project, _ = service.projects._project(native, grant.binding.human, grant.binding.project)
    if project.repository != scope.repository:
        raise ProjectConflict("current project repository changed")
    files = service._files(native, grant.binding.human, grant.binding, grant.policy)
    pins = {p.path: p for p in scope.paths}
    if len({f.path for f in data.files}) != len(data.files):
        raise ProjectConflict("duplicate repository edit")
    if sum(len(f.content.encode()) for f in data.files) > scope.max_bytes:
        raise ProjectUnavailable("repository proposal byte bound")
    for change in data.files:
        if change.blob_sha == blob(change.content):
            raise ProjectConflict("repository source already matches the observed blob")
        if pins.get(change.path) != AgentRepositoryPath(
            path=change.path, blob_sha=change.blob_sha, source_path=change.source_path
        ):
            raise ProjectConflict("repository path or observed blob changed")
        raw = files.get(change.source_path)
        if raw is None or hashlib.sha256(raw).hexdigest() != change.source_sha256:
            raise ProjectConflict("exact retained repository source changed")
        if source_view(raw, change.source_path)[0].decode() != change.content:
            raise ProjectConflict("repository content differs from approved source-only view")


def transport():
    return httpx.Client(
        trust_env=False,
        follow_redirects=False,
        timeout=httpx.Timeout(3),
        transport=httpx.HTTPTransport(retries=0, trust_env=False, verify=True),
        headers={
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": VERSION,
            "Accept-Encoding": "identity",
        },
    )


def sha(value):
    if not isinstance(value, str) or re.fullmatch(r"[0-9a-f]{40}", value) is None:
        raise ValueError("invalid Git object identity")
    return value


def blob(content):
    raw = content.encode()
    return hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()


def branch(proposal):
    return "jarvis-agent/" + proposal.id


def marker(proposal):
    return (
        "Jarvis agent operation "
        + proposal.id
        + " "
        + hashlib.sha256(canonical_json(proposal.model_dump(mode="json"))).hexdigest()
    )


class Session:
    def __init__(self, profile):
        self.profile = profile
        self.client = transport()
        self.token = None
        self.expires = time.monotonic() + 25
        self.revoked = False

    def check(self):
        deadline.check()
        if time.monotonic() >= self.expires:
            raise TimeoutError("repository operation budget")

    def call(self, method, path, *, body=None, credential=None, missing=False):
        self.check()
        if not path.startswith("/") or path.startswith("//"):
            raise ValueError("fixed API path required")
        credential = credential or self.token
        if not credential:
            raise ValueError("explicit App credential required")
        with self.client.stream(
            method, API + path, json=body, headers={"Authorization": "Bearer " + credential}
        ) as response:
            if missing and response.status_code == 404:
                return None
            expected = {"GET": 200, "POST": 201, "DELETE": 204}.get(method)
            if expected is None or response.status_code != expected:
                raise ProjectUnavailable("scoped repository API denied or unresolved")
            raw = bytearray()
            for chunk in response.iter_raw():
                self.check()
                raw.extend(chunk)
                if len(raw) > 256000:
                    raise ValueError("repository response bound")
            if response.status_code == 204:
                return {}
            return json.loads(raw)

    def authenticate(self):
        import jwt

        from ctl.agent_client import read_private

        profile = self.profile
        now = int(time.time())
        assertion = jwt.encode(
            {"iat": now - 60, "exp": now + 540, "iss": str(profile.app_id)},
            read_private(profile.private_key_file, 16384),
            algorithm="RS256",
        )
        installation = self.call(
            "GET", "/app/installations/" + str(profile.installation_id), credential=assertion
        )
        if (
            installation["id"] != profile.installation_id
            or installation["app_id"] != profile.app_id
            or installation.get("suspended_at") is not None
            or installation["account"]["login"].lower() != profile.repository.split("/")[0].lower()
        ):
            raise EffectNotStarted("approved App installation changed")
        issued = self.call(
            "POST",
            f"/app/installations/{profile.installation_id}/access_tokens",
            credential=assertion,
            body={"repository_ids": [profile.repository_id], "permissions": PERMISSIONS},
        )
        token = issued["token"]
        if not isinstance(token, str) or not 16 <= len(token) <= 500:
            raise ValueError("invalid installation token")
        self.token = token
        permissions = issued["permissions"]
        if {
            k: v for k, v in permissions.items() if k != "metadata"
        } != PERMISSIONS or permissions.get("metadata", "read") != "read":
            raise EffectNotStarted("installation token permissions expanded")
        expiry = datetime.fromisoformat(issued["expires_at"].replace("Z", "+00:00"))
        if not 30 <= (expiry - datetime.now(UTC)).total_seconds() <= 3660:
            raise EffectNotStarted("installation token lifetime changed")
        repositories = self.call("GET", "/installation/repositories?per_page=2")
        if (
            repositories["total_count"] != 1
            or len(repositories["repositories"]) != 1
            or repositories["repositories"][0]["id"] != profile.repository_id
        ):
            raise EffectNotStarted("installation token repository scope expanded")
        repo = self.call("GET", "/repos/" + profile.repository)
        if repo["id"] != profile.repository_id or repo["full_name"] != profile.repository:
            raise EffectNotStarted("repository identity changed")

    def permission(self, scope):
        value = self.call(
            "GET", f"/repos/{scope.repository}/collaborators/{scope.github_login}/permission"
        )
        if value["user"]["login"].lower() != scope.github_login.lower() or value[
            "permission"
        ] not in {"write", "admin", "maintain"}:
            raise EffectNotStarted("current GitHub collaborator write permission required")

    def base(self, scope):
        value = self.call("GET", f"/repos/{scope.repository}/git/ref/heads/{scope.base_branch}")
        if (
            value["ref"] != "refs/heads/" + scope.base_branch
            or value["object"]["sha"] != scope.base_commit
        ):
            raise EffectNotStarted("approved base branch advanced")

    def source_pins(self, scope, data):
        prefix = "/repos/" + scope.repository + "/git/"
        commit = self.call("GET", prefix + "commits/" + scope.base_commit)
        if commit["sha"] != scope.base_commit:
            raise EffectNotStarted("approved base commit changed")
        root = sha(commit["tree"]["sha"])
        cache = {}
        for change in data.files:
            tree, found = root, None
            parts = change.path.split("/")
            for index, part in enumerate(parts):
                if tree not in cache:
                    value = self.call("GET", prefix + "trees/" + tree)
                    if value.get("truncated") or value["sha"] != tree:
                        raise EffectNotStarted("bounded complete base tree required")
                    cache[tree] = {entry["path"]: entry for entry in value["tree"]}
                    if len(cache[tree]) != len(value["tree"]):
                        raise EffectNotStarted("ambiguous repository tree")
                found = cache[tree].get(part)
                if found is None:
                    break
                if index < len(parts) - 1:
                    if found["type"] != "tree" or found["mode"] != "040000":
                        raise EffectNotStarted("repository directory type changed")
                    tree = sha(found["sha"])
            if change.blob_sha is None:
                if found is not None:
                    raise EffectNotStarted("new repository path already exists")
            elif (
                found is None
                or found["type"] != "blob"
                or found["mode"] != "100644"
                or found["sha"] != change.blob_sha
            ):
                raise EffectNotStarted("observed repository blob changed")
        return root

    def verify_commit(self, proposal, commit_id):
        data = proposal.data
        prefix = "/repos/" + data.repository
        value = self.call("GET", prefix + "/git/commits/" + sha(commit_id))
        if (
            value["sha"] != commit_id
            or [p["sha"] for p in value["parents"]] != [data.base_commit]
            or value["message"] != data.title + "\n\n" + marker(proposal)
            or value["author"]["name"] != self.profile.author_name
            or value["author"]["email"] != self.profile.author_email
        ):
            raise ProjectConflict("repository commit differs from approved operation")
        comparison = self.call(
            "GET", prefix + f"/compare/{data.base_commit}...{commit_id}?per_page=100"
        )
        expected = {f.path: f for f in data.files}
        files = comparison["files"]
        if comparison["total_commits"] != 1 or len(files) != len(expected):
            raise ProjectConflict("repository diff exceeds approved operation")
        if {f["filename"] for f in files} != set(expected):
            raise ProjectConflict("repository diff paths changed")
        for actual in files:
            change = expected[actual["filename"]]
            if actual["status"] != ("added" if change.blob_sha is None else "modified") or actual[
                "sha"
            ] != blob(change.content):
                raise ProjectConflict("repository diff contents changed")
        self.source_pins(
            SimpleNamespace(repository=data.repository, base_commit=commit_id),
            SimpleNamespace(
                files=[f.model_copy(update={"blob_sha": blob(f.content)}) for f in data.files]
            ),
        )

    def verify_pr(self, proposal, scope, value):
        data = proposal.data
        if (
            type(value["number"]) is not int
            or not 1 <= value["number"] <= 2147483647
            or value["state"] != "open"
            or value["draft"] is not True
            or value["title"] != data.title
            or value.get("body") != data.description + "\n\n<!-- " + marker(proposal) + " -->"
            or value["base"]["ref"] != scope.base_branch
            or value["base"]["sha"] != data.base_commit
            or value["base"]["repo"]["id"] != self.profile.repository_id
            or value["head"]["ref"] != branch(proposal)
            or value["head"]["repo"]["id"] != self.profile.repository_id
        ):
            raise ProjectConflict("draft PR differs from approved operation")
        commit_id = sha(value["head"]["sha"])
        self.source_pins(scope, data)
        self.verify_commit(proposal, commit_id)
        return {
            "repository": data.repository,
            "branch": branch(proposal),
            "commit": commit_id,
            "base_commit": data.base_commit,
            "pull_request": value["number"],
            "pull_request_url": f"https://github.com/{data.repository}/pull/{value['number']}",
            "status": "draft",
        }

    def close(self):
        self.expires = time.monotonic() + 2
        if self.token is not None:
            with suppress(Exception):
                self.call("DELETE", "/installation/token")
                self.revoked = True
        self.token = None
        with suppress(Exception):
            self.client.close()


def propose(service, grant, user, proposal, guard):
    try:
        scope, profile = selected(service, grant, proposal.data)
        session = Session(profile)
    except Exception as error:
        raise EffectNotStarted("repository preconditions unavailable") from error
    started, phase, details = False, "authenticate", {}
    outcome = None

    def current():
        guard()
        with service.registry() as native:
            service._evidence(grant.binding.human, grant.binding.project, grant.policy, user)
            validate(service, native, grant, user, proposal.data)
        session.permission(scope)

    try:
        session.authenticate()
        current()
        session.base(scope)
        root = session.source_pins(scope, proposal.data)
        prefix = "/repos/" + scope.repository
        if (
            session.call("GET", prefix + "/git/ref/heads/" + branch(proposal), missing=True)
            is not None
        ):
            raise EffectNotStarted("operation branch already exists")
        current()
        session.base(scope)
        phase, started = "tree", True
        tree = session.call(
            "POST",
            prefix + "/git/trees",
            body={
                "base_tree": root,
                "tree": [
                    {"path": f.path, "mode": "100644", "type": "blob", "content": f.content}
                    for f in proposal.data.files
                ],
            },
        )
        details["tree"] = sha(tree["sha"])
        current()
        phase = "commit"
        commit = session.call(
            "POST",
            prefix + "/git/commits",
            body={
                "message": proposal.data.title + "\n\n" + marker(proposal),
                "tree": details["tree"],
                "parents": [scope.base_commit],
                "author": {"name": profile.author_name, "email": profile.author_email},
            },
        )
        details["commit"] = sha(commit["sha"])
        session.verify_commit(proposal, details["commit"])
        current()
        session.base(scope)
        phase = "branch"
        reference = session.call(
            "POST",
            prefix + "/git/refs",
            body={"ref": "refs/heads/" + branch(proposal), "sha": details["commit"]},
        )
        if (
            reference["ref"] != "refs/heads/" + branch(proposal)
            or reference["object"]["sha"] != details["commit"]
        ):
            raise ValueError("operation ref identity changed")
        current()
        session.base(scope)
        phase = "draft"
        value = session.call(
            "POST",
            prefix + "/pulls",
            body={
                "title": proposal.data.title,
                "body": proposal.data.description + "\n\n<!-- " + marker(proposal) + " -->",
                "head": branch(proposal),
                "base": scope.base_branch,
                "draft": True,
                "maintainer_can_modify": False,
            },
        )
        confirmed = session.verify_pr(proposal, scope, value)
        details["pull_request"] = confirmed["pull_request"]
        current()
        session.base(scope)
        outcome = EffectResult("complete", confirmed)
        return outcome
    except Exception as error:
        if started:
            outcome = EffectResult(
                "uncertain",
                {
                    "code": "repository_effect_unconfirmed",
                    "phase": phase,
                    "branch": branch(proposal),
                    **details,
                },
            )
            return outcome
        raise EffectNotStarted("repository precondition unavailable") from error
    finally:
        session.close()
        if outcome is not None:
            outcome.result["token_revoked"] = session.revoked


def readback(service, grant, user, proposal, number):
    scope, profile = selected(service, grant, proposal.data)
    session = Session(profile)
    details = None
    try:
        session.authenticate()
        session.permission(scope)
        session.base(scope)
        value = session.call("GET", f"/repos/{scope.repository}/pulls/{number}")
        if value["number"] != number:
            raise ProjectConflict("candidate draft identity changed")
        details = session.verify_pr(proposal, scope, value)
        return details
    except (ProjectConflict, ProjectUnavailable):
        raise
    except Exception:
        raise ProjectUnavailable("exact repository readback unavailable") from None
    finally:
        session.close()
        if details is not None:
            details["token_revoked"] = session.revoked
