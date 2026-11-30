from __future__ import annotations

from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Mapping


Permission = tuple[str, str]


def _default_permissions() -> dict[str, set[Permission]]:
    return {
        "admin": {("read", "order"), ("write", "order"), ("delete", "order"), ("read", "audit")},
        "operator": {("read", "order"), ("write", "order")},
        "auditor": {("read", "order"), ("read", "audit")},
    }


@dataclass(frozen=True)
class RolePolicy:
    permissions: Mapping[str, frozenset[Permission]] = field(default_factory=_default_permissions)

    def __post_init__(self) -> None:
        # frozen=True only stops attribute assignment; freeze the contents too so
        # no caller can grant itself a permission at runtime.
        frozen = {role: frozenset(perms) for role, perms in self.permissions.items()}
        object.__setattr__(self, "permissions", MappingProxyType(frozen))

    def can(self, role: str, action: str, resource: str) -> bool:
        return (action, resource) in self.permissions.get(role, frozenset())
