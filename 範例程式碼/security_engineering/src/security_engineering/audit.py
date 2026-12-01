from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


# Matched as substrings of the normalised key, so access_token, X-Api-Key and
# client_secret are covered too. A false positive (token_count) only hides a
# value; a false negative leaks one.
SENSITIVE_MARKERS = ("password", "passwd", "token", "secret", "authorization", "api_key", "apikey", "cookie")


def _is_sensitive(key: object) -> bool:
    normalised = str(key).lower().replace("-", "_")
    return any(marker in normalised for marker in SENSITIVE_MARKERS)


def _redact_value(value: Any) -> Any:
    if isinstance(value, dict):
        return redact(value)
    if isinstance(value, (list, tuple)):
        return [_redact_value(item) for item in value]
    return value


def redact(fields: dict[str, Any]) -> dict[str, Any]:
    return {key: ("***" if _is_sensitive(key) else _redact_value(value)) for key, value in fields.items()}


@dataclass
class AuditLog:
    events: list[dict[str, Any]] = field(default_factory=list)

    def record(self, event: str, actor: str, trace_id: str, **fields: Any) -> dict[str, Any]:
        item = {"event": event, "actor": actor, "trace_id": trace_id, **redact(fields)}
        self.events.append(item)
        return item
