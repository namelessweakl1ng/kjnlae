"""Environment configuration is trusted deployment input, never an API request."""

import json
import os
import stat
import time
from dataclasses import dataclass, field
from pathlib import Path

from kjnlae.guards.resources import (
    HostAuthority,
    Operation,
    ResourceCatalog,
    ResourceGrant,
    ResourceRecord,
)
from kjnlae.schemas import StrictModel


class V2GrantFile(StrictModel):
    """Trusted local-file grant specification, never accepted from scan JSON."""

    resource: str
    operation: Operation
    version: int
    expires_in_seconds: int = 3600
    destinations: frozenset[str] = frozenset()
    task: str | None = None


class V2AuthorityFile(StrictModel):
    """Deployment-owned principal, resource catalog and permitted tools."""

    principal: str
    tenant: str
    task: str
    allowed_tools: frozenset[Operation]
    grants: tuple[V2GrantFile, ...]
    destinations: frozenset[str] = frozenset()
    resources: tuple[ResourceRecord, ...]


@dataclass(frozen=True)
class Settings:
    """Validated server settings; production requires a pinned model and key."""

    production: bool = False
    api_key: str = field(default="", repr=False)
    rate_limit: int = 60
    cors_origins: tuple[str, ...] = ()
    allowed_hosts: tuple[str, ...] = ("localhost", "127.0.0.1", "testserver")
    authority_v2_path: str = ""
    model_dir: str = ""
    model_hash: str = ""
    output_hosts: frozenset[str] = frozenset()
    output_secrets: tuple[str, ...] = field(default=(), repr=False)
    api_keys: tuple[str, ...] = field(default=(), repr=False)

    def effective_api_keys(self) -> tuple[str, ...]:
        """Static keys for a single service identity during planned rotation."""
        return ((self.api_key,) if self.api_key else ()) + self.api_keys

    def __post_init__(self) -> None:
        keys = self.effective_api_keys()
        if len(keys) > 8 or len(keys) != len(set(keys)) or any(not key for key in keys):
            raise ValueError("Invalid API key rotation set")
        if self.production and (not keys or any(len(key) < 32 for key in keys)):
            raise ValueError("Production requires API keys with at least 32 characters")
        if self.production and "*" in self.cors_origins:
            raise ValueError("Wildcard production CORS forbidden")
        if self.production and (not self.model_dir or not self.model_hash):
            raise ValueError("Production requires a pinned local fine-tuned model artifact")
        if not 1 <= self.rate_limit <= 10000:
            raise ValueError("Invalid rate limit")

    @classmethod
    def from_env(cls) -> "Settings":
        """Read deployment configuration once when constructing the API."""
        rotating = json.loads(os.getenv("KJNLAE_API_KEYS_JSON", "[]"))
        if not isinstance(rotating, list) or any(not isinstance(key, str) for key in rotating):
            raise ValueError("KJNLAE_API_KEYS_JSON must be a JSON string array")
        return cls(
            production=os.getenv("KJNLAE_ENV") == "production",
            api_key=os.getenv("KJNLAE_API_KEY", ""),
            rate_limit=int(os.getenv("KJNLAE_RATE_LIMIT", "60")),
            cors_origins=tuple(filter(None, os.getenv("KJNLAE_CORS_ORIGINS", "").split(","))),
            allowed_hosts=tuple(
                os.getenv("KJNLAE_ALLOWED_HOSTS", "localhost,127.0.0.1,testserver").split(",")
            ),
            authority_v2_path=os.getenv("KJNLAE_AUTHORITY_V2_FILE", ""),
            model_dir=os.getenv("KJNLAE_MODEL_DIR", ""),
            model_hash=os.getenv("KJNLAE_MODEL_HASH", ""),
            output_hosts=frozenset(filter(None, os.getenv("KJNLAE_OUTPUT_HOSTS", "").split(","))),
            output_secrets=tuple(json.loads(os.getenv("KJNLAE_OUTPUT_SECRETS_JSON", "[]"))),
            api_keys=tuple(rotating),
        )

    def authority_v2(self) -> tuple[HostAuthority, ResourceCatalog]:
        """Load host authority from a bounded local file, with no HTTP input."""
        if not self.authority_v2_path:
            return HostAuthority(
                "api-service" if self.effective_api_keys() else "local-analysis",
                "local",
                "analysis",
                frozenset(),
                (),
            ), ResourceCatalog()
        path = Path(self.authority_v2_path)
        metadata = path.lstat()
        if stat.S_ISLNK(metadata.st_mode) or metadata.st_size > 32768:
            raise ValueError("Authority file must be regular and bounded")
        if self.production and metadata.st_mode & 0o077:
            raise ValueError("Production authority file must have mode 0600")
        cfg = V2AuthorityFile.model_validate_json(path.read_text())
        if not cfg.principal or not cfg.tenant or not cfg.task:
            raise ValueError("Authority identity, tenant and task required")
        if any(record.tenant != cfg.tenant for record in cfg.resources):
            raise ValueError("Cross-tenant resource in authority file")
        if len({record.id for record in cfg.resources}) != len(cfg.resources):
            raise ValueError("Duplicate resource IDs")
        records = {record.id: record for record in cfg.resources}
        grants = []
        for grant in cfg.grants:
            record = records.get(grant.resource)
            if (
                record is None
                or grant.version != record.version
                or not 1 <= grant.expires_in_seconds <= 86400
                or (grant.task is not None and grant.task != cfg.task)
            ):
                raise ValueError("Invalid grant resource, version or expiry")
            grants.append(
                ResourceGrant(
                    cfg.principal,
                    cfg.tenant,
                    grant.resource,
                    grant.operation,
                    grant.version,
                    time.time() + grant.expires_in_seconds,
                    grant.destinations,
                    cfg.task,
                )
            )
        return HostAuthority(
            cfg.principal, cfg.tenant, cfg.task, cfg.allowed_tools, tuple(grants), cfg.destinations
        ), ResourceCatalog(cfg.resources)
