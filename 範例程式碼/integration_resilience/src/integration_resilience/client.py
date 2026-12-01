from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from .models import (
    CircuitOpenError,
    HttpTransport,
    IntegrationRequest,
    IntegrationResponse,
    RateLimitExceededError,
    ResponseValidationError,
    RetryNotAllowedError,
)
from .policies import (
    CircuitBreaker,
    FixedWindowRateLimiter,
    IntegrationMetrics,
    RetryPolicy,
    _finite_number,
    counts_as_dependency_failure,
    validate_response,
)


def no_sleep(seconds: float) -> None:
    """Default sleep hook for examples; tests keep it as a no-op."""


@dataclass
class ResilientIntegrationClient:
    transport: HttpTransport
    retry_policy: RetryPolicy
    circuit_breaker: CircuitBreaker
    rate_limiter: FixedWindowRateLimiter
    timeout_seconds: float = 2.0
    metrics: IntegrationMetrics | None = None
    sleep: Callable[[float], None] = no_sleep

    def __post_init__(self) -> None:
        # NaN 或 0 的 timeout 等於沒有等待預算，建立時就拒絕。
        _finite_number("timeout_seconds", self.timeout_seconds, allow_zero=False)
        if self.metrics is None:
            self.metrics = IntegrationMetrics()

    def _retry_stop_reason(self, now_epoch: int) -> str | None:
        """重試前重新檢查保護：開路後不再打下游，重試也要消耗配額。"""
        if self.circuit_breaker.opened:
            return "retry_stopped_circuit_open"
        try:
            self.rate_limiter.allow(now_epoch)
        except RateLimitExceededError:
            return "retry_stopped_rate_limit"
        return None

    def call(self, request: IntegrationRequest, now_epoch: int) -> IntegrationResponse:
        assert self.metrics is not None
        try:
            self.circuit_breaker.before_call(now_epoch)
            self.rate_limiter.allow(now_epoch)
        except (CircuitOpenError, RateLimitExceededError) as exc:
            self.metrics.blocked += 1
            self.metrics.events.append(type(exc).__name__)
            raise

        last_response: IntegrationResponse | None = None
        last_error: OSError | None = None
        for attempt in range(1, self.retry_policy.max_attempts + 1):
            self.metrics.attempts += 1
            try:
                response = self.transport.send(request, timeout_seconds=self.timeout_seconds)
            except OSError as exc:
                # TimeoutError、ConnectionError 都是 OSError：要計入斷路器與指標，不能直接穿出。
                last_error, last_response = exc, None
                self.circuit_breaker.record_failure(now_epoch)
                self.metrics.failures += 1
                self.metrics.transport_errors += 1
                self.metrics.events.append(f"transport_error_{type(exc).__name__}")
                if attempt >= self.retry_policy.max_attempts:
                    break
            else:
                last_error = None
                last_response = IntegrationResponse(status_code=response.status_code, data=response.data, attempt_count=attempt)
                if last_response.ok:
                    try:
                        validate_response(last_response)
                    except ResponseValidationError:
                        self.metrics.schema_errors += 1
                        self.circuit_breaker.record_failure(now_epoch)
                        self.metrics.events.append("schema_error")
                        raise
                    self.metrics.successes += 1
                    self.circuit_breaker.record_success()
                    self.metrics.events.append("success")
                    return last_response

                if counts_as_dependency_failure(last_response.status_code):
                    self.circuit_breaker.record_failure(now_epoch)
                self.metrics.failures += 1
                if not self.retry_policy.should_retry(last_response, attempt):
                    self.metrics.events.append(f"failed_status_{last_response.status_code}")
                    return last_response
            if not request.can_retry():
                self.metrics.events.append("retry_not_allowed")
                raise RetryNotAllowedError("request cannot be retried without idempotency") from last_error
            stop_reason = self._retry_stop_reason(now_epoch)
            if stop_reason:
                self.metrics.events.append(stop_reason)
                break
            self.metrics.retries += 1
            self.metrics.events.append(f"retry_{attempt}")
            self.sleep(self.retry_policy.backoff_seconds * attempt)

        if last_error is not None:
            raise last_error
        assert last_response is not None
        return last_response
