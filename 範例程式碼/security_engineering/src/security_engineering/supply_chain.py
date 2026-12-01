from __future__ import annotations

from dataclasses import dataclass
import re


SHA256_RE = re.compile(r"sha256:[0-9a-f]{64}")
# An exact release such as 1.2.3, 2.0rc1 or 1!2.0.post1; ranges and "*" are not pins.
EXACT_VERSION_RE = re.compile(r"(?:\d+!)?\d+(?:\.\d+)*(?:(?:a|b|rc)\d+)?(?:\.post\d+)?(?:\.dev\d+)?")


@dataclass(frozen=True)
class DependencyRecord:
    name: str
    version: str
    hash: str


def _normalise(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def validate_manifest(records: list[DependencyRecord]) -> dict[str, object]:
    missing = [
        item.name
        for item in records
        if not EXACT_VERSION_RE.fullmatch(item.version or "")
        or not SHA256_RE.fullmatch(item.hash or "")
    ]
    seen: set[str] = set()
    duplicates: list[str] = []
    for item in records:
        key = _normalise(item.name)
        if key in seen and key not in duplicates:
            duplicates.append(key)
        seen.add(key)
    return {
        "dependencies_total": len(records),
        # An empty manifest proves nothing about what was shipped.
        "passed": bool(records) and not missing and not duplicates,
        "missing_or_invalid": missing,
        "duplicates": duplicates,
    }
