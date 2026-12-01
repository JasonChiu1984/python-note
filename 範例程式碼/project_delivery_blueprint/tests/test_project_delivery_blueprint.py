from __future__ import annotations

import unittest

from project_delivery_blueprint.config import ServiceConfig
from project_delivery_blueprint.domain import Snapshot
from project_delivery_blueprint.service import DeliveryCoordinator, MemoryOutbox, build_release_evidence


def snap(device: str, mid: str, temp: float, status: str = "ok") -> Snapshot:
    return Snapshot(device_id=device, message_id=mid, temperature_c=temp, status=status)


class FlakyOutbox(MemoryOutbox):
    def __init__(self, failures: int) -> None:
        super().__init__()
        self.failures = failures

    def publish(self, payload: dict[str, object]) -> None:
        if self.failures:
            self.failures -= 1
            raise ConnectionError("broker unavailable")
        super().publish(payload)


class ConfigTest(unittest.TestCase):
    def test_config_requires_site_name(self) -> None:
        with self.assertRaises(ValueError):
            ServiceConfig.from_mapping({})

    def test_non_finite_alarm_threshold_is_rejected(self) -> None:
        for raw in ("nan", "inf", "-inf"):
            with self.subTest(raw=raw), self.assertRaisesRegex(ValueError, "finite"):
                ServiceConfig.from_mapping({"site_name": "plant-a", "temperature_alarm_c": raw})

    def test_misspelled_key_is_rejected_instead_of_using_default(self) -> None:
        with self.assertRaisesRegex(ValueError, "temperature_alarm"):
            ServiceConfig.from_mapping({"site_name": "plant-a", "temperature_alarm": "40"})

    def test_bad_integer_names_the_key(self) -> None:
        with self.assertRaisesRegex(ValueError, "poll_interval_seconds"):
            ServiceConfig.from_mapping({"site_name": "plant-a", "poll_interval_seconds": "15s"})


class CycleTest(unittest.TestCase):
    def setUp(self) -> None:
        self.outbox = MemoryOutbox()
        config = ServiceConfig.from_mapping({"site_name": "plant-a", "temperature_alarm_c": "40.0"})
        self.service = DeliveryCoordinator(config=config, outbox=self.outbox)

    def test_duplicate_snapshot_is_skipped(self) -> None:
        report = self.service.run_cycle([snap("ahu-01", "m-1", 36.2), snap("ahu-01", "m-1", 36.2)])
        self.assertEqual(report.processed_count, 1)
        self.assertEqual(report.duplicate_count, 1)
        self.assertEqual(len(self.outbox.events), 1)

    def test_alarm_snapshot_emits_fail_safe_evidence(self) -> None:
        report = self.service.run_cycle([snap("boiler-01", "m-2", 48.5, "warning")])
        evidence = build_release_evidence(report)
        self.assertEqual(report.alarm_count, 1)
        self.assertEqual(report.fail_safe_reasons, (("boiler-01", "high_temperature"),))
        self.assertEqual(evidence["operator_action"], "notify_and_hold_fail_safe_devices")

    def test_untrusted_reading_goes_fail_safe_not_normal(self) -> None:
        report = self.service.run_cycle(
            [snap("ahu-01", "m-3", float("nan")), snap("ahu-02", "m-4", 30.0, "comm_loss")]
        )
        self.assertEqual(report.alarm_count, 0)
        self.assertEqual(
            report.fail_safe_reasons,
            (("ahu-01", "invalid_reading"), ("ahu-02", "status:comm_loss")),
        )
        self.assertEqual([e["kind"] for e in self.outbox.events], ["device.snapshot.fail_safe"] * 2)
        self.assertNotEqual(build_release_evidence(report)["operator_action"], "continue_monitoring")

    def test_same_device_listed_once(self) -> None:
        report = self.service.run_cycle([snap("oven-02", "m-5", 50.0), snap("oven-02", "m-6", 51.0)])
        self.assertEqual(report.alarm_count, 2)
        self.assertEqual(report.fail_safe_devices, ("oven-02",))

    def test_overflow_is_deferred_and_processed_next_cycle(self) -> None:
        config = ServiceConfig.from_mapping({"site_name": "plant-a", "max_batch_size": "2"})
        service = DeliveryCoordinator(config=config, outbox=self.outbox)
        first = service.run_cycle([snap("ahu-01", f"m-{i}", 30.0) for i in range(5)])
        self.assertEqual((first.processed_count, first.deferred_count), (2, 3))
        self.assertEqual(build_release_evidence(first)["operator_action"], "resend_deferred_snapshots")
        second = service.run_cycle(first.deferred)
        self.assertEqual((second.processed_count, second.deferred_count), (2, 1))
        third = service.run_cycle(second.deferred)
        self.assertEqual((third.processed_count, third.deferred_count), (1, 0))
        self.assertEqual(len(self.outbox.events), 5)

    def test_failed_publish_is_retried_not_counted_as_duplicate(self) -> None:
        outbox = FlakyOutbox(failures=1)
        service = DeliveryCoordinator(
            config=ServiceConfig.from_mapping({"site_name": "plant-a"}), outbox=outbox
        )
        with self.assertRaises(ConnectionError):
            service.run_cycle([snap("ahu-01", "m-7", 30.0)])
        retry = service.run_cycle([snap("ahu-01", "m-7", 30.0)])
        self.assertEqual((retry.processed_count, retry.duplicate_count), (1, 0))
        self.assertEqual(len(outbox.events), 1)


if __name__ == "__main__":
    unittest.main()
