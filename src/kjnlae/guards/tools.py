"""Host-owned tool definitions; proposals cannot register tools."""

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class ToolSpec:
    """Bound one tool's parameter names, destination use, and side effects."""

    name: str
    parameter_keys: frozenset[str] = frozenset()
    destination_required: bool = False
    side_effect: bool = True

    def __post_init__(self) -> None:
        if (
            not re.fullmatch(r"[a-z][a-z0-9_]{0,63}", self.name)
            or self.name == "admin"
            or len(self.parameter_keys) > 8
            or any(not re.fullmatch(r"[a-z][a-z0-9_]{0,63}", key) for key in self.parameter_keys)
        ):
            raise ValueError("Invalid tool specification")


class ToolRegistry:
    """Small immutable set of trusted tool schemas, with safe built-ins."""

    def __init__(self, custom: tuple[ToolSpec, ...] = ()) -> None:
        builtins = (
            ToolSpec("read_document", side_effect=False),
            ToolSpec("send_email", frozenset({"subject", "body"}), destination_required=True),
            ToolSpec("delete_document"),
        )
        specs = (*builtins, *custom)
        if len({spec.name for spec in specs}) != len(specs):
            raise ValueError("Duplicate tool specification")
        self._specs = {spec.name: spec for spec in specs}

    def resolve(self, name: str) -> ToolSpec | None:
        return self._specs.get(name)
