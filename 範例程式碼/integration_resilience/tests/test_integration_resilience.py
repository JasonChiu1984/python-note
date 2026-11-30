from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from integration_resilience.client import ResilientIntegrationClient
from integration_resilience.models import (
    CircuitOpenError,
    IntegrationRequest,
    IntegrationResponse,
    Method,
    RateLimitExceededError,
    ResponseValidationError,
    RetryNotAllowedError,
)
from integration_resilience.policies import CircuitBreaker, FixedWindowRateLimiter, RetryPolicy
from integration_resilience.report import IntegrationReport, write_integration_report
from integration_resilience.testing import FakeTransport


def status(code: int) -> IntegrationResponse:
    data = {"status": "ok", "payload": {}} if 200 <= code < 300 else {"status": "degraded", "payload": {}}
    return IntegrationResponse(status_code=code, data=data, attempt_count=1)


def make_client(responses: list[IntegrationResponse], max_attempts: int = 3) -> ResilientIntegrationClient:
    return ResilientIntegrationClient(
        transport=FakeTransport(responses=responses),
        retry_policy=RetryPolicy(max_attempts=max_attempts),
        circuit_breaker=CircuitBreaker(failure_threshold=5),
        rate_limiter=FixedWindowRateLimiter(limit=10),
    )


class IntegrationResilienceTests(unittest.TestCase):
    def test_retry_succeeds_for_idempotent_post(self) -> None:
        client = make_client(
            [
                IntegrationResponse(status_code=503, data={"status": "degraded", "payload": {}}, attempt_count=1),
                IntegrationResponse(status_code=200, data={"status": "ok", "payload": {"value": 1}}, attempt_count=2),
            ]
        )
        request = IntegrationRequest(method=Method.POST, path="/api/write", idempotency_key="write-1")
        response = client.call(request, now_epoch=1778677200)
        self.assertTrue(response.ok)
        self.assertEqual(response.attempt_count, 2)
        self.assertEqual(client.metrics.retries, 1)

    def test_post_without_idempotency_is_not_retried(self) -> None:
        client = make_client(
            [IntegrationResponse(status_code=503, data={"status": "degraded", "payload": {}}, attempt_count=1)]
        )
        request = IntegrationRequest(method=Method.POST, path="/api/write")
        with self.assertRaises(RetryNotAllowedError):
            client.call(request, now_epoch=1778677200)

    def test_circuit_breaker_blocks_after_threshold(self) -> None:
        transport = FakeTransport(
            responses=[
                IntegrationResponse(status_code=503, data={"status": "degraded", "payload": {}}, attempt_count=1),
                IntegrationResponse(status_code=503, data={"status": "degraded", "payload": {}}, attempt_count=2),
            ]
        )
        client = ResilientIntegrationClient(
            transport=transport,
            retry_policy=RetryPolicy(max_attempts=1),
            circuit_breaker=CircuitBreaker(failure_threshold=2),
            rate_limiter=FixedWindowRateLimiter(limit=10),
        )
        request = IntegrationRequest(method=Method.GET, path="/api/status")
        client.call(request, now_epoch=1778677200)
        client.call(request, now_epoch=1778677201)
        with self.assertRaises(CircuitOpenError):
            client.call(request, now_epoch=1778677202)

    def test_rate_limiter_blocks_excess_calls(self) -> None:
        client = ResilientIntegrationClient(
            transport=FakeTransport(
                responses=[
                    IntegrationResponse(status_code=200, data={"status": "ok", "payload": {}}, attempt_count=1),
                    IntegrationResponse(status_code=200, data={"status": "ok", "payload": {}}, attempt_count=1),
                ]
            ),
            retry_policy=RetryPolicy(max_attempts=1),
            circuit_breaker=CircuitBreaker(failure_threshold=5),
            rate_limiter=FixedWindowRateLimiter(limit=1),
        )
        request = IntegrationRequest(method=Method.GET, path="/api/status")
        client.call(request, now_epoch=1778677200)
        with self.assertRaises(RateLimitExceededError):
            client.call(request, now_epoch=1778677201)

    def test_response_schema_validation_blocks_bad_payload(self) -> None:
        client = make_client([IntegrationResponse(status_code=200, data={"status": "ok"}, attempt_count=1)], max_attempts=1)
        with self.assertRaises(ResponseValidationError):
            client.call(IntegrationRequest(method=Method.GET, path="/api/status"), now_epoch=1778677200)
        self.assertEqual(client.metrics.schema_errors, 1)

    def test_timeout_is_counted_and_retried(self) -> None:
        client = make_client([TimeoutError("gateway read timed out"), status(200)])
        response = client.call(IntegrationRequest(method=Method.GET, path="/api/status"), now_epoch=1778677200)
        self.assertTrue(response.ok)
        self.assertEqual(client.metrics.transport_errors, 1)
        self.assertEqual(client.metrics.events, ["transport_error_TimeoutError", "retry_1", "success"])

    def test_repeated_timeouts_open_circuit_and_reraise(self) -> None:
        breaker = CircuitBreaker(failure_threshold=2)
        client = ResilientIntegrationClient(
            transport=FakeTransport(responses=[TimeoutError("t1"), TimeoutError("t2"), status(200)]),
            retry_policy=RetryPolicy(max_attempts=3),
            circuit_breaker=breaker,
            rate_limiter=FixedWindowRateLimiter(limit=10),
        )
        with self.assertRaises(TimeoutError):
            client.call(IntegrationRequest(method=Method.GET, path="/api/status"), now_epoch=1778677200)
        self.assertTrue(breaker.opened)
        self.assertEqual(client.metrics.attempts, 2)
        self.assertEqual(client.metrics.events[-1], "retry_stopped_circuit_open")

    def test_retry_stops_once_circuit_opens(self) -> None:
        transport = FakeTransport(responses=[status(503)] * 5)
        client = ResilientIntegrationClient(
            transport=transport,
            retry_policy=RetryPolicy(max_attempts=5),
            circuit_breaker=CircuitBreaker(failure_threshold=2),
            rate_limiter=FixedWindowRateLimiter(limit=10),
        )
        response = client.call(IntegrationRequest(method=Method.GET, path="/api/status"), now_epoch=1778677200)
        self.assertEqual(response.status_code, 503)
        self.assertEqual(len(transport.calls), 2)

    def test_retries_consume_rate_limit(self) -> None:
        transport = FakeTransport(responses=[status(503)] * 3)
        client = ResilientIntegrationClient(
            transport=transport,
            retry_policy=RetryPolicy(max_attempts=3),
            circuit_breaker=CircuitBreaker(failure_threshold=5),
            rate_limiter=FixedWindowRateLimiter(limit=2),
        )
        client.call(IntegrationRequest(method=Method.GET, path="/api/status"), now_epoch=1778677200)
        self.assertEqual(len(transport.calls), 2)
        self.assertEqual(client.metrics.events[-1], "retry_stopped_rate_limit")

    def test_client_errors_do_not_open_circuit(self) -> None:
        breaker = CircuitBreaker(failure_threshold=2)
        client = ResilientIntegrationClient(
            transport=FakeTransport(responses=[status(404), status(404), status(200)]),
            retry_policy=RetryPolicy(max_attempts=1),
            circuit_breaker=breaker,
            rate_limiter=FixedWindowRateLimiter(limit=10),
        )
        request = IntegrationRequest(method=Method.GET, path="/api/points/unknown")
        client.call(request, now_epoch=1778677200)
        client.call(request, now_epoch=1778677201)
        self.assertEqual(breaker.state, "closed")
        self.assertTrue(client.call(request, now_epoch=1778677202).ok)

    def test_circuit_half_open_probe_recovers_or_reopens(self) -> None:
        breaker = CircuitBreaker(failure_threshold=1, reset_timeout_seconds=30)
        client = ResilientIntegrationClient(
            transport=FakeTransport(responses=[status(503), status(503), status(200)]),
            retry_policy=RetryPolicy(max_attempts=1),
            circuit_breaker=breaker,
            rate_limiter=FixedWindowRateLimiter(limit=10),
        )
        request = IntegrationRequest(method=Method.GET, path="/api/status")
        client.call(request, now_epoch=0)
        with self.assertRaises(CircuitOpenError):
            client.call(request, now_epoch=29)
        client.call(request, now_epoch=30)
        self.assertEqual((breaker.state, breaker.opened_at), ("open", 30))
        with self.assertRaises(CircuitOpenError):
            client.call(request, now_epoch=45)
        self.assertTrue(client.call(request, now_epoch=60).ok)
        self.assertEqual(breaker.state, "closed")

    def test_invalid_policy_values_are_rejected(self) -> None:
        bad = [
            lambda: RetryPolicy(max_attempts=0),
            lambda: RetryPolicy(backoff_seconds=float("nan")),
            lambda: CircuitBreaker(failure_threshold=True),
            lambda: CircuitBreaker(reset_timeout_seconds=0),
            lambda: FixedWindowRateLimiter(limit=0),
            lambda: ResilientIntegrationClient(
                transport=FakeTransport(responses=[]),
                retry_policy=RetryPolicy(),
                circuit_breaker=CircuitBreaker(),
                rate_limiter=FixedWindowRateLimiter(limit=1),
                timeout_seconds=float("nan"),
            ),
        ]
        for index, factory in enumerate(bad):
            with self.subTest(index=index), self.assertRaises(ValueError):
                factory()

    def test_integration_report_is_written_as_json(self) -> None:
        metrics = make_client(
            [IntegrationResponse(status_code=200, data={"status": "ok", "payload": {}}, attempt_count=1)],
            max_attempts=1,
        ).metrics
        report = IntegrationReport(
            policy_version="1.0",
            timeout_seconds=2.0,
            max_attempts=3,
            idempotency_checked=True,
            circuit_breaker_checked=True,
            schema_validation_checked=True,
            metrics=metrics,
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "integration_resilience_report.json"
            write_integration_report(path, report)
            text = path.read_text(encoding="utf-8")
        self.assertIn('"policy_version": "1.0"', text)
        self.assertIn('"schema_validation_checked": true', text)


if __name__ == "__main__":
    unittest.main()
