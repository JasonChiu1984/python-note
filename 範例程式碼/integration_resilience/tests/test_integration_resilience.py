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

    def test_transport_timeouts_open_breaker_without_replay(self) -> None:
        class TimedOutTransport:
            def send(self, request, timeout_seconds):
                calls.append((request, timeout_seconds))
                raise error

        calls = []
        sleeps = []
        error = TimeoutError("no response")
        client = ResilientIntegrationClient(
            TimedOutTransport(), RetryPolicy(max_attempts=3),
            CircuitBreaker(failure_threshold=2), FixedWindowRateLimiter(limit=10),
            sleep=sleeps.append,
        )
        request = IntegrationRequest(Method.GET, "/api/status")
        for epoch in (1, 2):
            with self.assertRaises(TimeoutError) as captured:
                client.call(request, epoch)
            self.assertIs(captured.exception, error)
        with self.assertRaises(CircuitOpenError):
            client.call(request, 3)
        self.assertEqual(calls, [(request, 2.0), (request, 2.0)])
        self.assertEqual(sleeps, [])
        self.assertEqual(client.circuit_breaker.failure_count, 2)
        self.assertEqual((client.metrics.attempts, client.metrics.failures,
                          client.metrics.retries, client.metrics.blocked), (2, 2, 0, 1))
        self.assertEqual(client.metrics.events, ["transport_timeout", "transport_timeout", "CircuitOpenError"])

    def test_write_timeout_and_programmer_exception_are_distinct(self) -> None:
        for key in (None, "example-key"):
            for err, counted in ((TimeoutError("response lost"), 1),
                                 (TypeError("adapter bug"), 0)):
                with self.subTest(key=key, error=type(err).__name__):
                    sent = []
                    sleeps = []

                    class Stub:
                        def send(self, request, timeout_seconds):
                            sent.append(request)
                            raise err

                    client = ResilientIntegrationClient(
                        Stub(), RetryPolicy(), CircuitBreaker(failure_threshold=1),
                        FixedWindowRateLimiter(limit=10), sleep=sleeps.append,
                    )
                    request = IntegrationRequest(Method.POST, "/api/write", idempotency_key=key)
                    with self.assertRaises(type(err)) as captured:
                        client.call(request, 1)
                    self.assertIs(captured.exception, err)
                    self.assertEqual(sent, [request])
                    self.assertEqual(sleeps, [])
                    self.assertEqual(client.metrics.attempts, 1)
                    self.assertEqual(client.metrics.retries, 0)
                    self.assertEqual(client.metrics.failures, counted)
                    self.assertEqual(client.circuit_breaker.failure_count, counted)
                    self.assertEqual(client.metrics.events, ["transport_timeout"] if counted else [])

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

    def test_open_breaker_or_empty_quota_stops_retry_without_sleep(self) -> None:
        for threshold, quota, event in (
            (1, 10, "retry_blocked_CircuitOpenError"),
            (5, 1, "retry_blocked_RateLimitExceededError"),
        ):
            with self.subTest(threshold=threshold, quota=quota):
                transport = FakeTransport([
                    IntegrationResponse(503, {"status": "degraded", "payload": {}}, 1),
                    IntegrationResponse(200, {"status": "ok", "payload": {}}, 2),
                ])
                sleeps: list[float] = []
                client = ResilientIntegrationClient(
                    transport, RetryPolicy(), CircuitBreaker(failure_threshold=threshold),
                    FixedWindowRateLimiter(limit=quota), sleep=sleeps.append,
                )
                response = client.call(IntegrationRequest(Method.GET, "/api/status"), 1)
                self.assertEqual((response.status_code, response.attempt_count), (503, 1))
                self.assertEqual(len(transport.calls), 1)
                self.assertEqual(sleeps, [])
                self.assertIsNotNone(client.metrics)
                self.assertEqual((client.metrics.attempts, client.metrics.retries, client.metrics.blocked), (1, 0, 1))
                self.assertIn(event, client.metrics.events)

    def test_sent_retry_consumes_quota(self) -> None:
        transport = FakeTransport([
            IntegrationResponse(503, {"status": "degraded", "payload": {}}, 1),
            IntegrationResponse(200, {"status": "ok", "payload": {}}, 2),
        ])
        sleeps: list[float] = []
        client = ResilientIntegrationClient(
            transport, RetryPolicy(), CircuitBreaker(failure_threshold=5),
            FixedWindowRateLimiter(limit=2), sleep=sleeps.append,
        )
        request = IntegrationRequest(Method.GET, "/api/status")
        response = client.call(request, now_epoch=1)
        self.assertEqual((response.status_code, response.attempt_count), (200, 2))
        self.assertEqual(sleeps, [0.2])
        with self.assertRaises(RateLimitExceededError):
            client.call(request, now_epoch=2)
        self.assertEqual(len(transport.calls), 2)

    def test_open_circuit_does_not_consume_quota(self) -> None:
        transport = FakeTransport([IntegrationResponse(200, {"status": "ok", "payload": {}}, 1)])
        breaker = CircuitBreaker(opened=True)
        client = ResilientIntegrationClient(
            transport, RetryPolicy(), breaker, FixedWindowRateLimiter(limit=1),
        )
        request = IntegrationRequest(Method.GET, "/api/status")
        with self.assertRaises(CircuitOpenError):
            client.call(request, now_epoch=1)
        self.assertEqual(transport.calls, [])
        breaker.record_success()  # Simulate an explicit reset; no half-open logic in this sample.
        self.assertEqual(client.call(request, now_epoch=1).status_code, 200)

    def test_response_schema_validation_blocks_bad_payload(self) -> None:
        for body in (
            {"status": "ok"},
            {"status": [], "payload": {}},
            {"status": {}, "payload": {}},
            {"status": "unknown", "payload": {}},
        ):
            with self.subTest(body=body):
                client = make_client([IntegrationResponse(200, body, 1)], max_attempts=1)
                with self.assertRaises(ResponseValidationError):
                    client.call(IntegrationRequest(Method.GET, "/api/status"), now_epoch=1778677200)
                self.assertEqual(client.metrics.schema_errors, 1)
                self.assertEqual(client.circuit_breaker.failure_count, 1)
                self.assertEqual(client.metrics.events, ["schema_error"])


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
