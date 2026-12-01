from __future__ import annotations

import math
from dataclasses import dataclass, field

from .models import CircuitOpenError, IntegrationResponse, RateLimitExceededError, ResponseValidationError


def _positive_int(name: str, value: object) -> None:
    # bool 是 int 的子類別，True 會被當成 1，要先排除。
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f"{name} must be a positive integer, got {value!r}")


def _finite_number(name: str, value: object, *, allow_zero: bool) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{name} must be a finite number, got {value!r}")
    if value < 0 or (value == 0 and not allow_zero):
        raise ValueError(f"{name} is out of range, got {value!r}")


def counts_as_dependency_failure(status_code: int) -> bool:
    """只有下游可用性錯誤才計入斷路器；400/404/422 是呼叫端的問題，429 是配額問題。"""
    return status_code == 408 or status_code >= 500


@dataclass(frozen=True)
class RetryPolicy:
    max_attempts: int = 3
    backoff_seconds: float = 0.2
    retry_statuses: tuple[int, ...] = (408, 429, 500, 502, 503, 504)

    def __post_init__(self) -> None:
        _positive_int("max_attempts", self.max_attempts)
        _finite_number("backoff_seconds", self.backoff_seconds, allow_zero=True)

    def should_retry(self, response: IntegrationResponse, attempt: int) -> bool:
        return attempt < self.max_attempts and response.status_code in self.retry_statuses


@dataclass
class CircuitBreaker:
    failure_threshold: int = 2
    reset_timeout_seconds: int = 30
    failure_count: int = 0
    opened: bool = False
    opened_at: int | None = None
    half_open: bool = False

    def __post_init__(self) -> None:
        _positive_int("failure_threshold", self.failure_threshold)
        _positive_int("reset_timeout_seconds", self.reset_timeout_seconds)

    @property
    def state(self) -> str:
        if self.half_open:
            return "half_open"
        return "open" if self.opened else "closed"

    def before_call(self, now_epoch: int) -> None:
        if not self.opened:
            return
        assert self.opened_at is not None
        if now_epoch - self.opened_at < self.reset_timeout_seconds:
            raise CircuitOpenError("external dependency circuit is open")
        # 冷卻期滿：放行一次試探，結果決定回 closed 或重新 open。
        self.half_open = True

    def record_success(self) -> None:
        self.failure_count = 0
        self.opened = False
        self.opened_at = None
        self.half_open = False

    def record_failure(self, now_epoch: int) -> None:
        self.failure_count += 1
        if self.half_open or self.failure_count >= self.failure_threshold:
            self.opened = True
            self.opened_at = now_epoch
            self.half_open = False


@dataclass
class FixedWindowRateLimiter:
    limit: int
    window_seconds: int = 60
    _window_start: int | None = None
    _count: int = 0

    def __post_init__(self) -> None:
        _positive_int("limit", self.limit)
        _positive_int("window_seconds", self.window_seconds)

    def allow(self, now_epoch: int) -> None:
        if self._window_start is None or now_epoch - self._window_start >= self.window_seconds:
            self._window_start = now_epoch
            self._count = 0
        if self._count >= self.limit:
            raise RateLimitExceededError("external dependency rate limit exceeded")
        self._count += 1


@dataclass
class IntegrationMetrics:
    attempts: int = 0
    retries: int = 0
    successes: int = 0
    failures: int = 0
    transport_errors: int = 0
    blocked: int = 0
    schema_errors: int = 0
    events: list[str] = field(default_factory=list)


def validate_response(response: IntegrationResponse) -> None:
    data = response.data
    if not isinstance(data, dict):
        raise ResponseValidationError("response data must be a dict")
    if data.get("status") not in {"ok", "accepted", "degraded"}:
        raise ResponseValidationError("response status must be ok, accepted, or degraded")
    if not isinstance(data.get("payload"), dict):
        raise ResponseValidationError("response payload must be a dict")
