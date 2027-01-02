"""Owner-approved tenancy contracts; no browser-supplied image or host paths."""

from __future__ import annotations

import ipaddress
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator

from jobs.common.analysis import AnalysisPolicy
from jobs.common.data_access.models import Model, Name, Source
from jobs.common.profiles import ProfileIdentity
from jobs.common.research.models import ImageDigest
from jobs.common.resources import AdmissionConfig, resource_class


class WorkspaceError(RuntimeError):
    """A safe, bounded workspace failure without credentials or source contents."""


class WorkspaceConcurrencyError(WorkspaceError):
    """Native admission is busy; identify an existing account without exposing it."""

    def __init__(self, *, same_account: bool):
        self.same_account = same_account
        super().__init__("workspace concurrency quota exceeded")


class Endpoint(Model):
    hostname: str = Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9.-]{0,252}$")
    address: str
    port: int = Field(ge=1, le=65535)

    @model_validator(mode="after")
    def routable(self) -> Endpoint:
        address = ipaddress.IPv4Address(self.address)
        if (
            address.is_loopback
            or address.is_link_local
            or address.is_multicast
            or address.is_unspecified
        ):
            raise ValueError("workspace egress cannot select local/metadata/multicast endpoints")
        return self


class WorkspacePolicy(Model):
    id: Name
    hub: Name
    environment: Literal["dev", "stage", "prod"]
    project: Name
    approved_by: Name
    image: str = Field(pattern=r"^(?:[a-zA-Z0-9./:_-]+@)?sha256:[0-9a-f]{64}$")
    image_digest: ImageDigest
    profile: ProfileIdentity
    resource: Literal["small", "medium", "large-memory"]
    ttl_seconds: int = Field(ge=10, le=7200)
    idle_seconds: int = Field(ge=5, le=7200)
    home_bytes: int = Field(ge=16777216, le=8589934592)
    scratch_bytes: int = Field(ge=1048576, le=2147483648)
    pids: int = Field(ge=32, le=512)
    max_sessions: int = Field(ge=1, le=100)
    max_cpu: int = Field(ge=1, le=128)
    max_memory_gib: int = Field(ge=1, le=1024)
    checkpoint_seconds: int = Field(ge=5, le=3600)
    retention_policy: Name
    egress: tuple[Endpoint, ...] = Field(max_length=16)

    @model_validator(mode="after")
    def bounds(self) -> WorkspacePolicy:
        shape = resource_class(self.resource)
        self.profile.allows(self.resource)
        if self.image.rsplit("@", 1)[-1] != self.image_digest:
            raise ValueError("workspace image digest mismatch")
        if not self.idle_seconds <= self.ttl_seconds <= shape["timeout_seconds"]:
            raise ValueError("workspace lifetime exceeds its approved resource class")
        if self.max_cpu < shape["cpu"] or self.max_memory_gib < shape["memory_gib"]:
            raise ValueError("workspace aggregate quota cannot admit its resource class")
        if len({(x.hostname, x.port) for x in self.egress}) != len(self.egress):
            raise ValueError("duplicate approved endpoint")
        return self


class WorkspaceUser(Model):
    username: Name
    hub: Name
    subject: str = Field(min_length=1, max_length=500)
    issuer: str = Field(min_length=1, max_length=500)
    uid: int = Field(ge=100001, le=2000000000)
    policy_id: Name
    analysis: AnalysisPolicy
    # Only names/references, never material, are retained in registry policy.
    secret_refs: dict[str, str] = Field(default_factory=dict, max_length=32)

    @model_validator(mode="after")
    def individual(self) -> WorkspaceUser:
        if (
            self.analysis.governance is None
            or self.analysis.governance.authority.plugin != "postgresql"
        ):
            raise ValueError("individual PostgreSQL authority is required")
        if any(not key.startswith(("REX", "RP_DB_", "JARVIS_DB_")) for key in self.secret_refs):
            raise ValueError("workspace credential bindings need a dedicated namespace")
        sources = [
            *self.analysis.data.sources.values(),
            self.analysis.audit,
            self.analysis.governance.authority,
        ]
        if any(source.plugin != "postgresql" for source in sources):
            raise ValueError("managed workspaces require approved PostgreSQL connections")
        if any(source.secret_id is not None for source in sources):
            raise ValueError("workspace credentials must be individually projected by the broker")
        needed = {source.credential_env for source in sources}
        if None in needed or needed != self.secret_refs.keys():
            raise ValueError("individual credential references are incomplete or extraneous")
        return self


class HubConfig(Model):
    hub: Name
    environment: Literal["dev", "stage", "prod"]
    project: Name
    root: Path
    authority: Source
    admission: AdmissionConfig
    public_url: str
    subdomain_host: str
    api_port: int = Field(default=8081, ge=1024, le=65535)
    port: int = Field(default=8000, ge=1024, le=65535)
    auth: Literal["pam", "oauth"]
    auth_issuer: str
    secret_provider: Literal["gcp", "aws", "azure", "test"]
    reconcile_seconds: int = Field(default=2, ge=1, le=10)
    oauth_authorize_url: str | None = None
    oauth_token_url: str | None = None
    oauth_userdata_url: str | None = None
    oauth_client_id: str | None = None
    collaboration: bool = False
    dashboards: bool = False
    project_hub: bool = False
    research_records: bool = False
    registry_workers: int = Field(default=4, ge=1, le=16)
    registry_queue_limit: int = Field(default=16, ge=0, le=64)
    registry_principal_limit: int = Field(default=2, ge=1, le=8)
    registry_principal_queue_limit: int = Field(default=6, ge=0, le=16)
    registry_project_limit: int = Field(default=16, ge=2, le=64)
    registry_service_limit: int = Field(default=12, ge=2, le=32)
    registry_principal_rate: float = Field(default=20, ge=1, le=100)
    registry_revalidation_workers: int = Field(default=4, ge=1, le=4)
    registry_control_workers: int = Field(default=2, ge=1, le=4)
    registry_lifecycle_workers: int = Field(default=4, ge=1, le=8)
    registry_timeout_seconds: float = Field(default=5, ge=0.1, le=30)
    registry_mutation_timeout_seconds: float = Field(default=30, ge=1, le=120)
    registry_lifecycle_timeout_seconds: float = Field(default=120, ge=5, le=3600)

    @model_validator(mode="after")
    def authority_and_transport(self) -> HubConfig:
        if self.research_records and not self.project_hub:
            raise ValueError("research records require the project hub")
        if self.authority.plugin != "postgresql" or not self.admission.managed:
            raise ValueError("hub needs PostgreSQL authority and managed admission")
        if not self.root.is_absolute() or self.root == Path("/"):
            raise ValueError("hub storage root must be an approved absolute private directory")
        if self.environment != "dev" and (
            not self.public_url.startswith("https://")
            or not self.subdomain_host.startswith("https://")
            or self.secret_provider == "test"
        ):
            raise ValueError("deployed hub requires HTTPS and attached-identity secret resolution")
        from urllib.parse import urlparse

        for endpoint in (self.public_url, self.subdomain_host):
            parsed = urlparse(endpoint)
            if (
                parsed.scheme not in {"http", "https"}
                or not parsed.hostname
                or parsed.username
                or parsed.password
                or parsed.query
                or parsed.fragment
                or parsed.path not in {"", "/"}
            ):
                raise ValueError("invalid Hub or per-user subdomain URL")
            try:
                ipaddress.ip_address(parsed.hostname)
            except ValueError:
                pass
            else:
                raise ValueError("managed Hub requires distinct per-user DNS subdomains")
        public, subdomain = urlparse(self.public_url), urlparse(self.subdomain_host)
        assert public.hostname is not None and subdomain.hostname is not None
        if (
            public.scheme != subdomain.scheme
            or public.port != subdomain.port
            or public.hostname != subdomain.hostname
        ):
            raise ValueError("Hub public and subdomain origins must match")
        if self.auth == "oauth" and not all(
            value and value.startswith("https://")
            for value in (
                self.auth_issuer,
                self.oauth_authorize_url,
                self.oauth_token_url,
                self.oauth_userdata_url,
            )
        ):
            raise ValueError("OAuth provider endpoints must use verified HTTPS")
        if self.auth == "oauth" and not self.oauth_client_id:
            raise ValueError("OAuth client registration is required")
        return self
