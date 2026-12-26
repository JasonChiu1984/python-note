"""Offline MQTT examples: code checks for the corrected learning notes."""
from pathlib import Path
import runpy
import unittest

EXAMPLE = Path(__file__).resolve().parents[1] / "extensions/python_mqtt_deep_dive/example.py"


class MqttExtensionSemanticsTests(unittest.TestCase):
    def setUp(self):
        self.example = runpy.run_path(str(EXAMPLE))

    def test_sequence_gap_can_be_late_delivery(self):
        sink = self.example["IdempotentSink"]()
        def gaps():
            seqs = sorted(row[1] for row in sink.rows)
            return set(range(seqs[0], seqs[-1] + 1)) - set(seqs)
        for seq in (1001, 1002, 1004):
            sink.handle("AHU-01", seq, 13.2)
        self.assertEqual(gaps(), {1003})
        sink.handle("AHU-01", 1003, 13.6)
        self.assertEqual(gaps(), set())
        sink.handle("AHU-01", 1003, 13.6)
        self.assertEqual(len(sink.rows), 4)

    def test_same_payload_different_remaining_length_width(self):
        encode = self.example["encode_remaining_length"]
        # MQTT 3.1.1 QoS 0: 2-byte Topic Name length + UTF-8 name + payload.
        for topic, want in (("a/b", 2), ("a" * 16_384, 3)):
            remaining = 2 + len(topic.encode("utf-8")) + 200
            wire = encode(remaining)
            self.assertEqual(len(wire), want)
            self.assertEqual(sum((b & 0x7F) << (7*i) for i,b in enumerate(wire)), remaining)

    def test_system_topic_matches_only_explicit_prefix(self):
        matches = self.example["topic_matches"]
        self.assertFalse(matches("#", "$SYS/broker/uptime"))
        self.assertFalse(matches("+/broker/uptime", "$SYS/broker/uptime"))
        self.assertTrue(matches("$SYS/#", "$SYS/broker/uptime"))


if __name__ == "__main__":
    unittest.main()
