"""Versioned non-secret targets and private, checkout-independent user settings."""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import uuid
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, model_validator

from jobs.common.private_files import assert_private, secure_file
from jobs.common.profiles import ProfileIdentity

Name = str
SAFE_NAME = r"^[a-z][a-z0-9_]{0,62}$"
ENVIRONMENTS = {
    "dev": "dev",
    "development": "dev",
    "stage": "stage",
    "staging": "stage",
    "testing": "stage",
    "prod": "prod",
    "production": "prod",
}


class StartupError(Exception):
    def __init__(self, code: str, message: str, repair: str, *, status: int = 1):
        self.code, self.message, self.repair, self.status = code, message, repair, status
        super().__init__(message)


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


def validate_origin(value: str) -> str:
    parsed = urlparse(value)
    try:
        _ = parsed.port
    except ValueError:
        raise ValueError("invalid endpoint port") from None
    if (
        not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
        or parsed.path not in {"", "/"}
        or (
            parsed.scheme != "https"
            and not (parsed.scheme == "http" and parsed.hostname in {"localhost", "127.0.0.1"})
        )
    ):
        raise ValueError("use a credential-free HTTPS Hub origin")
    return value.rstrip("/")


class Target(Strict):
    project: str = Field(pattern=SAFE_NAME)
    environment: Literal["dev", "stage", "prod"]
    kind: Literal["local", "remote"]
    provider: Literal["gcp", "aws", "azure"]
    profile: Literal["core", "quant", "ml"] = "core"
    image: str = Field(pattern=r"^(?:[a-zA-Z0-9./:_-]+@)?sha256:[0-9a-f]{64}$")
    identity: ProfileIdentity | None = None
    origin: str | None = None
    hub: str | None = Field(default=None, pattern=SAFE_NAME)
    ttl_seconds: int = Field(default=1800, ge=30, le=7200)

    @model_validator(mode="after")
    def boundary(self) -> Target:
        if self.kind == "local":
            if self.environment != "dev" or self.origin or self.hub or self.identity is None:
                raise ValueError("local targets require a development runtime identity")
            if (self.identity.profile, self.identity.cloud) != (self.profile, self.provider):
                raise ValueError("local profile/provider mismatch")
            from jobs.common.resources import resource_class

            if self.ttl_seconds > resource_class("small")["timeout_seconds"]:
                raise ValueError("local lifetime exceeds the small resource class")
        elif not self.origin or not self.hub or validate_origin(self.origin) != self.origin:
            raise ValueError("remote targets require a normalized Hub origin and identity")
        return self

    @property
    def key(self) -> str:
        return f"{self.project}/{self.environment}/{self.kind}"

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(self.model_dump_json().encode()).hexdigest()

    @property
    def credential_key(self) -> str:
        # A token is never reused at a changed origin or across environments.
        value = [self.project, self.environment, self.hub, self.origin]
        return hashlib.sha256(json.dumps(value).encode()).hexdigest()


class Bundle(Strict):
    schema_version: Literal[1] = 1
    targets: tuple[Target, ...] = Field(min_length=1, max_length=64)

    @model_validator(mode="after")
    def unique(self) -> Bundle:
        if len({t.key for t in self.targets}) != len(self.targets):
            raise ValueError("duplicate startup targets")
        return self


class Settings(Bundle):
    owner: str = Field(pattern=r"^[0-9a-f]{32}$")
    default_project: str | None = Field(default=None, pattern=SAFE_NAME)


def home() -> Path:
    if os.environ.get("JARVIS_HOME"):
        value = Path(os.environ["JARVIS_HOME"]).expanduser()
    elif os.name == "nt":
        value = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData/Local"))) / "Jarvis"
    else:
        value = Path(os.environ.get("XDG_CONFIG_HOME", str(Path.home() / ".config"))) / "jarvis"
    if (
        not value.is_absolute()
        or value in {Path(value.anchor), Path.home()}
        or any(part.is_symlink() for part in (value, *value.parents))
    ):
        raise StartupError(
            "unsafe_settings",
            "Settings need a private absolute directory.",
            "Choose a dedicated JARVIS_HOME directory.",
        )
    return value


def private_directory(path: Path) -> None:
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise StartupError(
            "unsafe_settings",
            "A settings path is a symlink.",
            "Choose a dedicated private directory.",
        )
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    secure_file(path)
    assert_private(path)


def read_json(path: Path, *, private: bool = False, limit: int = 1048576):
    if any(p.is_symlink() for p in (path, *path.parents)) or path.stat().st_size > limit:
        raise ValueError("unsafe or oversized configuration file")
    if private:
        assert_private(path)
        assert_private(path.parent)
    return json.loads(path.read_text(encoding="utf-8"))


def atomic_write(path: Path, value: bytes) -> None:
    private_directory(path.parent)
    if path.is_symlink():
        raise ValueError("refusing a linked settings file")
    fd, name = tempfile.mkstemp(prefix=".jarvis-", dir=path.parent)
    temporary = Path(name)
    try:
        os.close(fd)
        secure_file(temporary)
        with temporary.open("wb") as stream:
            stream.write(value)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def load() -> Settings:
    try:
        return Settings.model_validate(read_json(home() / "settings.json", private=True))
    except FileNotFoundError:
        raise StartupError(
            "not_configured",
            "Jarvis has no configured startup targets.",
            "Run ctl setup --bundle <operator-provided-targets.json>.",
        ) from None
    except (ValueError, OSError):
        raise StartupError(
            "invalid_settings",
            "Jarvis settings are invalid or not private.",
            "Restore a valid private settings.json backup or correct its permissions before setup.",
        ) from None


def configure(bundle: Path, project: str | None) -> Settings:
    try:
        supplied = Bundle.model_validate(read_json(bundle))
    except (OSError, ValueError):
        raise StartupError(
            "invalid_bundle",
            "The target bundle is invalid or unavailable.",
            "Obtain a version-1 target bundle from the workspace operator.",
        ) from None
    existing = home() / "settings.json"
    previous = load() if existing.exists() else None
    targets = {t.key: t for t in previous.targets} if previous else {}
    targets.update({t.key: t for t in supplied.targets})
    projects = sorted({t.project for t in targets.values()})
    selected = project or (previous.default_project if previous else None)
    if selected is None and len(projects) == 1:
        selected = projects[0]
    if selected is not None and selected not in projects:
        raise StartupError(
            "unknown_project",
            "The selected project is not configured.",
            "Run ctl setup --project <configured-project>.",
        )
    values = dict(targets=tuple(targets.values()), default_project=selected)
    values["owner"] = previous.owner if previous else uuid.uuid4().hex
    settings = Settings.model_validate(values)
    atomic_write(existing, settings.model_dump_json(indent=2).encode() + b"\n")
    return settings


def repository_project(directory: Path) -> str | None:
    for parent in (directory, *directory.parents):
        path = parent / ".jarvis.json"
        if path.exists():
            try:
                value = read_json(path, limit=4096)
                if set(value) != {"schema_version", "project"} or value["schema_version"] != 1:
                    raise ValueError
                if not isinstance(value["project"], str) or not re.fullmatch(
                    SAFE_NAME, value["project"]
                ):
                    raise ValueError
                return value["project"]
            except (OSError, ValueError, TypeError):
                raise StartupError(
                    "invalid_project",
                    "Repository project metadata is invalid.",
                    "Use --project and fix .jarvis.json; only a project name is allowed.",
                ) from None
    return None


def resolve(
    settings: Settings,
    environment: str,
    project: str | None,
    kind: str | None = None,
    profile: str | None = None,
) -> Target:
    normalized = ENVIRONMENTS.get(environment)
    if normalized is None:
        raise StartupError(
            "unknown_environment",
            "Unknown environment selection.",
            "Use dev, stage or prod.",
            status=2,
        )
    project = project or repository_project(Path.cwd()) or settings.default_project
    projects = sorted({t.project for t in settings.targets})
    if project is None and len(projects) == 1:
        project = projects[0]
    if project is None:
        raise StartupError(
            "ambiguous_project",
            "More than one project is configured.",
            "Pass --project <name> or set a default with ctl setup.",
        )
    choices = [t for t in settings.targets if t.project == project and t.environment == normalized]
    if kind:
        choices = [t for t in choices if t.kind == kind]
    elif any(t.kind == "local" for t in choices):
        choices = [t for t in choices if t.kind == "local"]
    if len(choices) != 1:
        raise StartupError(
            "target_unavailable",
            "No unambiguous target is configured for this context.",
            "Use ctl setup, --project and --local/--remote to select an explicit target.",
        )
    target = choices[0]
    if profile is not None and target.profile != profile:
        raise StartupError(
            "profile_mismatch",
            "The requested profile is not approved for this target.",
            "Select the configured profile or import its reviewed target bundle.",
        )
    return target
