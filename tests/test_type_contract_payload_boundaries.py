"""Boundary validation must reject invalid domain values and aggregate errors."""
import dataclasses
import math
from pathlib import Path
import runpy
import unittest

M = runpy.run_path(str(Path(__file__).resolve().parents[1] /
    "extensions/python_type_contract_engineering_tutorial/example.py"))
CONVERT = M["to_domain"]
VALID = {"name": "SAT", "addr": 0, "datatype": "int16"}


class PayloadBoundaries(unittest.TestCase):
    def test_valid_payloads(self):
        for address in (0, 1, 65535):
            for datatype in ("int16", "uint16", "float32"):
                for scale in (0.1, -0.1, 1, -2, 5e-324, 1e308):
                    raw = {**VALID, "addr": address, "datatype": datatype, "scale": scale}
                    point = CONVERT(raw)
                    self.assertEqual((point.name, point.addr, point.datatype, point.scale),
                                     ("SAT", address, datatype, float(scale)))
                    self.assertIsInstance(point.scale, float)
                    with self.assertRaises(dataclasses.FrozenInstanceError):
                        point.scale = 2
        self.assertEqual(CONVERT(VALID).scale, 1.0)

    def test_invalid_names_and_datatypes(self):
        for field, values in (("name", (None, 0, True, [], {}, "", "  ")),
                              ("datatype", (None, [], {}, 0, True, "int32", "FLOAT32"))):
            for value in values:
                with self.subTest(field=field, value=value), self.assertRaisesRegex(ValueError, field):
                    CONVERT({**VALID, field: value})

    def test_invalid_scale(self):
        for scale in (None, True, False, [], {}, "1", 0, -0.0, math.nan, math.inf, -math.inf,
                      10**400, -(10**400)):
            with self.subTest(scale=scale), self.assertRaisesRegex(ValueError, "scale"):
                CONVERT({**VALID, "scale": scale})

    def test_invalid_address(self):
        for address in (None, True, False, [], {}, "1", 1.0, -1, 65536):
            with self.subTest(address=address), self.assertRaisesRegex(ValueError, "addr"):
                CONVERT({**VALID, "addr": address})

    def test_multiple_errors_and_shape(self):
        with self.assertRaises(ValueError) as caught:
            CONVERT({"name": None, "addr": True, "datatype": [], "scale": math.nan, "units": "C"})
        for field in ("未知欄位", "name", "addr", "datatype", "scale"):
            self.assertIn(field, str(caught.exception))
        for raw in (None, [], "SAT", 42):
            with self.subTest(raw=raw), self.assertRaisesRegex(ValueError, "payload"):
                CONVERT(raw)
        with self.assertRaisesRegex(ValueError, "未知欄位"):
            CONVERT({**VALID, 7: "invalid", "unit": "C"})
        with self.assertRaises(ValueError) as missing:
            CONVERT({})
        for field in ("name", "addr", "datatype"):
            self.assertIn(f"缺少 {field}", str(missing.exception))


if __name__ == "__main__":
    unittest.main()
