from __future__ import annotations

from dataclasses import dataclass
import platform
import sys
from typing import Any


@dataclass(frozen=True)
class RuntimeProfile:
    major: int
    minor: int
    micro: int
    implementation: str

    @classmethod
    def current(cls) -> "RuntimeProfile":
        info = sys.version_info
        return cls(
            major=info.major,
            minor=info.minor,
            micro=info.micro,
            implementation=platform.python_implementation(),
        )

    @property
    def version_label(self) -> str:
        return f"{self.major}.{self.minor}.{self.micro}"

    def at_least(self, major: int, minor: int) -> bool:
        return (self.major, self.minor) >= (major, minor)


@dataclass(frozen=True)
class FeaturePolicy:
    name: str
    min_version: tuple[int, int]
    production_action: str
    fallback: str

    def available_on(self, profile: RuntimeProfile) -> bool:
        return profile.at_least(*self.min_version)


# Released versions are blocking CI lanes; only pre-releases go to preview.
SUPPORTED_MINIMUM: tuple[int, int] = (3, 13)
BLOCKING_CI: tuple[str, ...] = ("3.13", "3.14", "3.15")
PREVIEW_CI: tuple[str, ...] = ("3.16-dev",)

POLICIES: tuple[FeaturePolicy, ...] = (
    FeaturePolicy(
        name="template_string_literals",
        min_version=(3, 14),
        production_action="adopt only with code review rules for safe interpolation",
        fallback="keep f-string or Template based formatting",
    ),
    FeaturePolicy(
        name="deferred_annotations",
        min_version=(3, 14),
        production_action="run schema and runtime introspection regression tests",
        fallback="keep explicit typing.get_type_hints checks in compatibility layer",
    ),
    FeaturePolicy(
        name="standard_zstd",
        min_version=(3, 14),
        production_action="use compression.zstd behind a storage compatibility boundary",
        fallback="keep optional third-party zstandard adapter",
    ),
    FeaturePolicy(
        name="builtin_frozendict",
        min_version=(3, 15),
        production_action="use frozendict for read-only point maps shared across threads",
        fallback="wrap dict in types.MappingProxyType and never mutate the source",
    ),
    FeaturePolicy(
        name="explicit_lazy_imports",
        min_version=(3, 15),
        production_action="mark heavy optional imports lazy; keep import-time side effects out",
        fallback="import inside the function that needs the module",
    ),
)


def build_readiness_report(
    profile: RuntimeProfile | None = None,
    policies: tuple[FeaturePolicy, ...] = POLICIES,
) -> dict[str, Any]:
    runtime = profile or RuntimeProfile.current()
    features = []
    for policy in policies:
        available = policy.available_on(runtime)
        features.append(
            {
                "name": policy.name,
                "available": available,
                "minimum": f"{policy.min_version[0]}.{policy.min_version[1]}",
                "action": policy.production_action if available else policy.fallback,
            }
        )

    return {
        "runtime": runtime.version_label,
        "implementation": runtime.implementation,
        "supported_baseline": runtime.at_least(*SUPPORTED_MINIMUM),
        "recommended_ci": list(BLOCKING_CI),
        "preview_ci": list(PREVIEW_CI),
        "features": features,
    }

