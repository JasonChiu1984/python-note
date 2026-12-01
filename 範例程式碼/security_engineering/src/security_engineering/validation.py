from __future__ import annotations

import re
from dataclasses import dataclass


MAX_EMAIL_LENGTH = 120
ALLOWED_ROLES = frozenset({"admin", "operator", "auditor"})
EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


class ValidationError(ValueError):
    pass


@dataclass(frozen=True)
class UserPayload:
    email: str
    role: str


def validate_user_payload(payload: object) -> UserPayload:
    # Every malformed shape must end as ValidationError (a 400), never as a
    # TypeError/AttributeError that the caller turns into a 500.
    if not isinstance(payload, dict):
        raise ValidationError("payload must be an object")
    email = payload.get("email")
    role = payload.get("role")
    if not isinstance(email, str):
        raise ValidationError("invalid email")
    # Bound the size before running any pattern over the value.
    if len(email) > MAX_EMAIL_LENGTH:
        raise ValidationError("email too long")
    if not EMAIL_RE.fullmatch(email):
        raise ValidationError("invalid email")
    if not isinstance(role, str) or role not in ALLOWED_ROLES:
        raise ValidationError("invalid role")
    return UserPayload(email=email, role=role)


def safe_error_response(error_code: str, trace_id: str) -> dict[str, str]:
    return {"error": error_code, "trace_id": trace_id}
