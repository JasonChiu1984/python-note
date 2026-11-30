from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class DependencyState:
    name: str
    ok: bool
    latency_ms: float
    timeout_ms: float = 100.0
    required: bool = True  # False: the service can still answer in a degraded mode.

    @property
    def timed_out(self) -> bool:
        return self.latency_ms > self.timeout_ms


def build_health_report(dependencies: list[DependencyState]) -> dict[str, object]:
    """Liveness never checks dependencies; readiness fails only on required ones.

    An optional dependency that fails (or any dependency near its timeout)
    marks the service degraded but keeps it in rotation, so a shared outage
    does not pull every replica out of the load balancer at once.
    """
    failed = [item for item in dependencies if not item.ok or item.timed_out]
    blocking = [item for item in failed if item.required]
    degraded = [item for item in dependencies if item.ok and item.latency_ms > item.timeout_ms * 0.75]
    return {
        "live": "ok",  # Reaching this code means the process can still respond.
        "ready": "fail" if blocking else "ok",
        "status": "degraded" if failed or degraded else "ok",
        "dependencies": [
            {
                "name": item.name,
                "ok": item.ok,
                "required": item.required,
                "latency_ms": item.latency_ms,
                "timed_out": item.timed_out,
            }
            for item in dependencies
        ],
    }
