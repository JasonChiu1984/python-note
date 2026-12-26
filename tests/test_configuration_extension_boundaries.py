"""Regression tests for the configuration teaching example's input boundary."""
from pathlib import Path
import runpy
import unittest

LAB = runpy.run_path(str(Path(__file__).resolve().parents[1] /
    "extensions/python_configuration_governance_tutorial/example.py"))
LOAD, EVIDENCE = LAB["load"], LAB["evidence"]
BASE = {"MODBUS_HOST": "example.invalid", "DB_PASSWORD": "synthetic"}


class ConfigurationBoundaryTests(unittest.TestCase):
    def test_type_errors_are_collected_and_no_fallback(self):
        with self.assertRaises(SystemExit) as raised:
            LOAD(dict(BASE, MODBUS_PORT=502, POLL_SECONDS=5),
                 {"MODBUS_PORT": None, "POLL_SECONDS": [], "WRITE_ENABLED": "maybe"})
        for key in ("MODBUS_PORT", "POLL_SECONDS", "WRITE_ENABLED"):
            self.assertIn(key, str(raised.exception))
        self.assertIn("env", str(raised.exception))

    def test_null_blank_and_wrong_string_types(self):
        for value in (None, "", "  ", False, 123, ["sentinel_secret"]):
            with self.subTest(value=value), self.assertRaises(SystemExit) as raised:
                LOAD(dict(BASE, DB_PASSWORD=value, MODBUS_HOST=value), {})
            self.assertIn("DB_PASSWORD", str(raised.exception))
            self.assertIn("MODBUS_HOST", str(raised.exception))
            self.assertNotIn("sentinel_secret", str(raised.exception))

    def test_numeric_types_and_ranges(self):
        for raw in (True, 1.5, 0, -1, 65536, "nan", float("inf"), 10**400):
            with self.subTest(port=raw), self.assertRaises(SystemExit):
                LOAD(dict(BASE, MODBUS_PORT=raw), {})
        for raw in (True, None, 0, -1, "nan", "inf", "-inf", 10**400, []):
            with self.subTest(poll=raw), self.assertRaises(SystemExit):
                LOAD(dict(BASE, POLL_SECONDS=raw), {})

    def test_valid_precedence_types_and_redaction(self):
        for port in (1, 65535, "502"):
            for poll in (0.125, "0.25", 5):
                vals, srcs = LOAD(dict(BASE, MODBUS_PORT=502, POLL_SECONDS=1),
                                  {"MODBUS_PORT": port, "POLL_SECONDS": poll})
                self.assertEqual(vals["MODBUS_PORT"], int(port))
                self.assertEqual(vals["POLL_SECONDS"], float(poll))
                self.assertIs(type(vals["MODBUS_PORT"]), int)
                self.assertIs(type(vals["POLL_SECONDS"]), float)
                self.assertFalse(vals["WRITE_ENABLED"])
                self.assertEqual(srcs["WRITE_ENABLED"], "default")
                self.assertEqual(srcs["MODBUS_PORT"], "env")
                self.assertEqual(EVIDENCE(vals, srcs)["DB_PASSWORD"], ("***", "file"))
                self.assertNotIn("synthetic", str(EVIDENCE(vals, srcs)))


if __name__ == "__main__":
    unittest.main()
