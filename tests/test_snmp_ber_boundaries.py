"""Offline BER boundary fixtures (no sockets or device access)."""
import random
import runpy
import unittest
from pathlib import Path

M = runpy.run_path(str(Path(__file__).resolve().parents[1] /
    "extensions/python_snmp_deep_dive/example.py"))


def content(tlv):
    first = tlv[1]
    if first < 128:
        n, offset = first, 2
    else:
        k = first & 127
        n, offset = int.from_bytes(tlv[2:2 + k], "big"), 2 + k
    assert len(tlv) == n + offset
    return tlv[offset:]


def decode_oid(tlv):
    values, v, pending = [], 0, False
    for b in content(tlv):
        if not pending:
            assert b != 0x80, "non-minimal base128"
        v = v * 128 + (b & 127)
        pending = bool(b & 128)
        if not pending:
            values.append(v)
            v = 0
    assert not pending
    root = min(values[0] // 40, 2)
    return [root, values[0] - 40 * root, *values[1:]]


class BERBoundaries(unittest.TestCase):
    def test_oid_combined_arc_boundaries(self):
        for oid, expected in {
            "1.3.6.1": "06032b0601",
            "2.47.0": "06027f00",
            "2.48.0": "0603810000",
            "2.999.1": "0603883701",
            "1.3.300": "06032b822c",
        }.items():
            self.assertEqual(M["oid"](oid).hex(), expected)
        self.assertEqual(decode_oid(M["oid"]("2.4294967295.4294967295")),
                         [2, 4294967295, 4294967295])

    def test_oid_roundtrip(self):
        rng = random.Random(20261225)
        for _ in range(1500):
            root = rng.randrange(3)
            second = rng.randrange(40 if root < 2 else 2**32)
            parts = [root, second] + [rng.randrange(2**32) for _ in range(rng.randrange(127))]
            self.assertEqual(decode_oid(M["oid"](".".join(map(str, parts)))), parts)

    def test_invalid_oid(self):
        for oid in ("", "1", "3.0", "0.40.1", "1.40", "-1.3", "1.-1",
                    "1.3.-1", "2.4294967296", "1.3.4294967296", "1..3",
                    ".".join(["1", "3"] + ["1"] * 127)):
            with self.subTest(oid=oid), self.assertRaises(ValueError):
                M["oid"](oid)

    def test_minimum_integer_octets(self):
        for v, expected in {
            -32769: "0203ff7fff", -32768: "02028000", -129: "0202ff7f",
            -128: "020180", -1: "0201ff", 0: "020100", 127: "02017f",
            128: "02020080", 32767: "02027fff", 32768: "0203008000",
        }.items():
            self.assertEqual(M["integer"](v).hex(), expected)
        for v in range(-65536, 65537):
            body = content(M["integer"](v))
            self.assertEqual(int.from_bytes(body, "big", signed=True), v)
            if len(body) > 1:
                self.assertFalse((body[0] == 0 and body[1] < 128) or
                                 (body[0] == 255 and body[1] >= 128))


if __name__ == "__main__":
    unittest.main()
