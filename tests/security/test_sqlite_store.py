"""Durable reference storage must preserve the same authorization invariants."""

import os
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from kjnlae.guards.actions import ActionGateway
from kjnlae.guards.executor import GuardedExecutor
from kjnlae.guards.resources import (
    HostAuthority,
    ProposedAction,
    ResourceCatalog,
    ResourceGrant,
    ResourceRecord,
)


def _case(db):
    catalog = ResourceCatalog.sqlite(db, (ResourceRecord("report", "acme", "alice", 1),))
    authority = HostAuthority(
        "alice",
        "acme",
        "Send report",
        frozenset({"send_email"}),
        (
            ResourceGrant(
                "alice",
                "acme",
                "report",
                "send_email",
                1,
                time.time() + 300,
                frozenset({"approved.example"}),
                "Send report",
            ),
        ),
        frozenset({"approved.example"}),
    )
    action = ProposedAction(
        tool="send_email", tenant="acme", resource="report", destination="approved.example"
    )
    return catalog, authority, action


def test_sqlite_resource_state_survives_reopen_and_rejects_rollback(tmp_path) -> None:
    db = tmp_path / "security.db"
    catalog, _, _ = _case(db)
    catalog.replace(ResourceRecord("report", "acme", "alice", 2))
    reopened = ResourceCatalog.sqlite(db)
    assert reopened.resolve("report") == ResourceRecord("report", "acme", "alice", 2)
    with pytest.raises(ValueError, match="advance"):
        reopened.replace(ResourceRecord("report", "acme", "alice", 1))


def test_sqlite_approval_survives_reopen_and_is_consumed_once(tmp_path) -> None:
    db = tmp_path / "security.db"
    catalog, authority, action = _case(db)
    token = ActionGateway(approval_db=db).approve_v2(
        action, authority, catalog, reviewer="reviewer"
    )
    reopened_catalog = ResourceCatalog.sqlite(db)
    first = GuardedExecutor(ActionGateway(approval_db=db), reopened_catalog).execute(
        action, authority, lambda _: "sent", approval_token=token
    )
    second = GuardedExecutor(ActionGateway(approval_db=db), reopened_catalog).execute(
        action, authority, lambda _: "sent again", approval_token=token
    )
    assert first.status == "EXECUTED"
    assert second.status == "DENIED"


def test_sqlite_approval_has_one_winner_under_concurrency(tmp_path) -> None:
    db = tmp_path / "security.db"
    catalog, authority, action = _case(db)
    token = ActionGateway(approval_db=db).approve_v2(
        action, authority, catalog, reviewer="reviewer"
    )

    def attempt() -> str:
        executor = GuardedExecutor(ActionGateway(approval_db=db), ResourceCatalog.sqlite(db))
        return executor.execute(action, authority, lambda _: "sent", approval_token=token).status

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(lambda _: attempt(), range(2)))
    assert sorted(outcomes) == ["DENIED", "EXECUTED"]


@pytest.mark.skipif(os.name == "nt", reason="Windows uses ACLs rather than POSIX mode bits")
def test_sqlite_store_rejects_permissive_existing_file(tmp_path) -> None:
    db = tmp_path / "security.db"
    db.touch()
    os.chmod(db, 0o644)
    with pytest.raises(ValueError, match="private"):
        ResourceCatalog.sqlite(db)
