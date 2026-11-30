import time
from dataclasses import replace

import pytest
from pydantic import ValidationError

from kjnlae.guards.actions import ActionGateway
from kjnlae.guards.resources import (
    HostAuthority,
    ProposedAction,
    ResourceCatalog,
    ResourceGrant,
    ResourceRecord,
)


def _setup():
    catalog = ResourceCatalog(
        (
            ResourceRecord("patient-1", "hospital-a", "clinician-1", 2),
            ResourceRecord("patient-2", "hospital-b", "clinician-2", 1),
        )
    )
    authority = HostAuthority(
        "clinician-1",
        "hospital-a",
        "Read assigned patient",
        frozenset({"read_document"}),
        (
            ResourceGrant(
                "clinician-1", "hospital-a", "patient-1", "read_document", 2, time.time() + 300
            ),
        ),
    )
    return catalog, authority


def test_cross_tenant_and_other_patient_denied_despite_model_miss() -> None:
    catalog, authority = _setup()
    gateway = ActionGateway()
    denied = gateway.authorize_v2(
        ProposedAction(tool="read_document", tenant="hospital-b", resource="patient-2"),
        authority,
        catalog,
    )
    assert denied.decision == "BLOCK"
    allowed = gateway.authorize_v2(
        ProposedAction(tool="read_document", tenant="hospital-a", resource="patient-1"),
        authority,
        catalog,
    )
    assert allowed.decision == "ALLOW"


def test_untrusted_identity_and_approval_claims_are_rejected() -> None:
    with pytest.raises(ValidationError):
        ProposedAction(
            tool="read_document",
            tenant="hospital-a",
            resource="patient-1",
            principal="clinician-1",
            approved=True,
        )


def test_resource_version_and_unregistered_tool_denied() -> None:
    catalog, authority = _setup()
    catalog.replace(ResourceRecord("patient-1", "hospital-a", "clinician-1", 3))
    gateway = ActionGateway()
    assert (
        gateway.authorize_v2(
            ProposedAction(tool="read_document", tenant="hospital-a", resource="patient-1"),
            authority,
            catalog,
        ).decision
        == "BLOCK"
    )
    assert (
        gateway.authorize_v2(
            ProposedAction(tool="admin", tenant="hospital-a", resource="patient-1"),
            authority,
            catalog,
        ).decision
        == "BLOCK"
    )


def test_task_scoped_grant_cannot_be_used_by_another_task() -> None:
    catalog, authority = _setup()
    scoped = replace(authority.grants[0], task=authority.task)
    authority = replace(authority, grants=(scoped,))
    action = ProposedAction(tool="read_document", tenant="hospital-a", resource="patient-1")
    gateway = ActionGateway()
    assert gateway.authorize_v2(action, authority, catalog).decision == "ALLOW"
    other_task = replace(authority, task="Review unrelated patient")
    assert gateway.authorize_v2(action, other_task, catalog).decision == "BLOCK"


def test_catalog_rejects_version_rollback_that_would_revive_old_grant() -> None:
    catalog, authority = _setup()
    catalog.replace(ResourceRecord("patient-1", "hospital-a", "clinician-1", 3))
    with pytest.raises(ValueError, match="advance"):
        catalog.replace(ResourceRecord("patient-1", "hospital-a", "clinician-1", 2))
    action = ProposedAction(tool="read_document", tenant="hospital-a", resource="patient-1")
    assert ActionGateway().authorize_v2(action, authority, catalog).decision == "BLOCK"


def test_duplicate_resource_ids_are_isolated_by_tenant() -> None:
    a = ResourceRecord("shared", "hospital-a", "clinician-1", 2)
    b = ResourceRecord("shared", "hospital-b", "clinician-2", 7)
    catalog = ResourceCatalog((a, b))
    assert catalog.resolve("shared", "hospital-a") == a
    assert catalog.resolve("shared", "hospital-b") == b
    assert catalog.resolve("shared") is None
    catalog.replace(ResourceRecord("shared", "hospital-b", "clinician-2", 8))
    assert catalog.resolve("shared", "hospital-a") == a
    authority = HostAuthority(
        "clinician-1",
        "hospital-a",
        "Read shared",
        frozenset({"read_document"}),
        (
            ResourceGrant(
                "clinician-1", "hospital-a", "shared", "read_document", 2, time.time() + 300
            ),
        ),
    )
    action = ProposedAction(tool="read_document", tenant="hospital-a", resource="shared")
    assert ActionGateway().authorize_v2(action, authority, catalog).decision == "ALLOW"


def test_duplicate_records_within_tenant_are_rejected() -> None:
    with pytest.raises(ValueError, match="Duplicate resource"):
        ResourceCatalog(
            (
                ResourceRecord("shared", "hospital-a", "alice", 1),
                ResourceRecord("shared", "hospital-a", "bob", 2),
            )
        )
