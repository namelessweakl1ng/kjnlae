import time

from kjnlae.guards.actions import ActionGateway
from kjnlae.guards.executor import GuardedExecutor
from kjnlae.guards.resources import (
    HostAuthority,
    ProposedAction,
    ResourceCatalog,
    ResourceGrant,
    ResourceRecord,
)
from kjnlae.guards.tools import ToolRegistry, ToolSpec


def _case():
    catalog = ResourceCatalog((ResourceRecord("report", "acme", "alice", 1),))
    authority = HostAuthority(
        "alice",
        "acme",
        "Export report",
        frozenset({"export_report"}),
        (
            ResourceGrant(
                "alice",
                "acme",
                "report",
                "export_report",
                1,
                time.time() + 300,
                frozenset({"archive.example"}),
                "Export report",
            ),
        ),
        frozenset({"archive.example"}),
    )
    action = ProposedAction(
        tool="export_report",
        tenant="acme",
        resource="report",
        destination="archive.example",
        parameters={"format": "csv"},
    )
    return catalog, authority, action


def test_unregistered_custom_tool_is_denied_even_with_host_grant() -> None:
    catalog, authority, action = _case()
    assert ActionGateway().authorize_v2(action, authority, catalog).decision == "BLOCK"


def test_registered_custom_tool_requires_exact_approval_and_schema() -> None:
    catalog, authority, action = _case()
    registry = ToolRegistry(
        (ToolSpec("export_report", frozenset({"format"}), destination_required=True),)
    )
    gateway = ActionGateway(tool_registry=registry)
    assert gateway.authorize_v2(action, authority, catalog).decision == "REQUIRE_REVIEW"
    unexpected = action.model_copy(update={"parameters": {"path": "/private"}})
    assert gateway.authorize_v2(unexpected, authority, catalog).decision == "BLOCK"
    token = gateway.approve_v2(action, authority, catalog, reviewer="reviewer")
    sent = []
    outcome = GuardedExecutor(gateway, catalog).execute(
        action,
        authority,
        lambda approved: sent.append(approved.parameters["format"]),
        approval_token=token,
    )
    assert outcome.status == "EXECUTED"
    assert sent == ["csv"]
