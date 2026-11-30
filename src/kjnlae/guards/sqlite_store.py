"""Durable local reference stores for resources and one-use approvals.

SQLite transactions protect one database across local processes. External tool
side effects are not transactional; callers must still handle UNKNOWN outcomes.
"""

import hashlib
import os
import sqlite3
import stat
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import TypeVar

from kjnlae.guards.resources import ResourceCatalog, ResourceRecord

T = TypeVar("T")


def _prepare_path(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists() and not path.is_symlink():
        descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(descriptor)
    metadata = path.lstat()
    if not stat.S_ISREG(metadata.st_mode) or (os.name != "nt" and metadata.st_mode & 0o077):
        raise ValueError("SQLite security database must be a private regular file")


@contextmanager
def _transaction(path: Path) -> Iterator[sqlite3.Connection]:
    connection = sqlite3.connect(path, timeout=5)
    try:
        connection.execute("BEGIN IMMEDIATE")
        yield connection
        connection.commit()
    except BaseException:
        connection.rollback()
        raise
    finally:
        connection.close()


def _record(row: tuple[str, str, str, int, int, str] | None) -> ResourceRecord | None:
    if row is None:
        return None
    return ResourceRecord(row[0], row[1], row[2], row[3], bool(row[4]), row[5])


class SQLiteResourceCatalog(ResourceCatalog):
    """Host-owned catalog with atomic version checks across local processes."""

    def __init__(self, path: Path, records: tuple[ResourceRecord, ...] = ()) -> None:
        self.path = path
        _prepare_path(path)
        with _transaction(path) as connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS resources ("
                "id TEXT NOT NULL, tenant TEXT NOT NULL, owner TEXT NOT NULL, "
                "version INTEGER NOT NULL, sensitive INTEGER NOT NULL, department TEXT NOT NULL, "
                "PRIMARY KEY (tenant, id))"
            )
            # Upgrade the first local reference-store schema in place.
            keys = [row[1] for row in connection.execute("PRAGMA table_info(resources)") if row[5]]
            if keys == ["id"]:
                connection.execute(
                    "CREATE TABLE resources_v2 (id TEXT NOT NULL, tenant TEXT NOT NULL, "
                    "owner TEXT NOT NULL, version INTEGER NOT NULL, sensitive INTEGER NOT NULL, "
                    "department TEXT NOT NULL, PRIMARY KEY (tenant, id))"
                )
                connection.execute("INSERT INTO resources_v2 SELECT * FROM resources")
                connection.execute("DROP TABLE resources")
                connection.execute("ALTER TABLE resources_v2 RENAME TO resources")
            for record in records:
                existing = self._resolve_in(connection, record.id, record.tenant)
                if existing is None:
                    connection.execute(
                        "INSERT INTO resources VALUES (?, ?, ?, ?, ?, ?)",
                        (
                            record.id,
                            record.tenant,
                            record.owner,
                            record.version,
                            int(record.sensitive),
                            record.department,
                        ),
                    )
                elif existing != record:
                    raise ValueError("Initial resource conflicts with durable state")

    @staticmethod
    def _resolve_in(
        connection: sqlite3.Connection, resource: str, tenant: str | None = None
    ) -> ResourceRecord | None:
        query = "SELECT id, tenant, owner, version, sensitive, department FROM resources WHERE id=?"
        if tenant is not None:
            row = connection.execute(query + " AND tenant=?", (resource, tenant)).fetchone()
        else:
            rows = connection.execute(query + " LIMIT 2", (resource,)).fetchall()
            row = rows[0] if len(rows) == 1 else None
        return _record(row)

    def resolve(self, resource: str, tenant: str | None = None) -> ResourceRecord | None:
        connection = sqlite3.connect(self.path, timeout=5)
        try:
            return self._resolve_in(connection, resource, tenant)
        finally:
            connection.close()

    def replace(self, record: ResourceRecord) -> None:
        with _transaction(self.path) as connection:
            old = self._resolve_in(connection, record.id, record.tenant)
            if old is not None and record.version <= old.version:
                raise ValueError("Resource version must advance")
            connection.execute(
                "INSERT INTO resources VALUES (?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(tenant, id) DO UPDATE SET owner=excluded.owner, "
                "version=excluded.version, sensitive=excluded.sensitive, "
                "department=excluded.department",
                (
                    record.id,
                    record.tenant,
                    record.owner,
                    record.version,
                    int(record.sensitive),
                    record.department,
                ),
            )

    def run_if_current(
        self, expected: ResourceRecord, callback: Callable[[], T]
    ) -> tuple[bool, T | None]:
        with _transaction(self.path) as connection:
            if self._resolve_in(connection, expected.id, expected.tenant) != expected:
                return False, None
            return True, callback()


class SQLiteApprovalStore:
    """Stores only bearer-token hashes and consumes matches atomically."""

    def __init__(self, path: Path) -> None:
        self.path = path
        _prepare_path(path)
        with _transaction(path) as connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS approvals ("
                "token_hash TEXT PRIMARY KEY, digest TEXT NOT NULL, "
                "principal TEXT NOT NULL, tenant TEXT NOT NULL, task TEXT NOT NULL, "
                "version INTEGER NOT NULL, expires_at REAL NOT NULL)"
            )

    @staticmethod
    def _hash(token: str) -> str:
        return hashlib.sha256(token.encode()).hexdigest()

    def issue(
        self,
        token: str,
        digest: str,
        principal: str,
        tenant: str,
        task: str,
        version: int,
        ttl: float,
        max_approvals: int,
    ) -> None:
        now = time.time()
        with _transaction(self.path) as connection:
            connection.execute("DELETE FROM approvals WHERE expires_at <= ?", (now,))
            count = connection.execute("SELECT count(*) FROM approvals").fetchone()[0]
            if count >= max_approvals:
                raise ValueError("Approval capacity reached")
            connection.execute(
                "INSERT INTO approvals VALUES (?, ?, ?, ?, ?, ?, ?)",
                (self._hash(token), digest, principal, tenant, task, version, now + ttl),
            )

    def consume(
        self,
        token: str,
        digest: str,
        principal: str,
        tenant: str,
        task: str,
        version: int,
    ) -> bool:
        with _transaction(self.path) as connection:
            row = connection.execute(
                "SELECT digest, principal, tenant, task, version, expires_at "
                "FROM approvals WHERE token_hash=?",
                (self._hash(token),),
            ).fetchone()
            if row is None or row[:5] != (digest, principal, tenant, task, version):
                return False
            if row[5] <= time.time():
                return False
            connection.execute("DELETE FROM approvals WHERE token_hash=?", (self._hash(token),))
            return True
