from pathlib import Path
import runpy

import pytest


SEVERITY = runpy.run_path(str(Path(__file__).resolve().parents[1] /
    "extensions/python_opcua_deep_dive/example.py"))["severity"]


@pytest.mark.parametrize(("prefix", "expected"), [
    (0b00, "Good"), (0b01, "Uncertain"), (0b10, "Bad"), (0b11, "Bad"),
])
def test_severity_including_reserved(prefix, expected):
    # OPC 10000-4 §7.38.1, Table 176: reserved 11 is treated as Bad.
    for low_bits in (0, 0x80, 0x4000, 0x123456, 0x3FFFFFFF):
        assert SEVERITY((prefix << 30) | low_bits) == expected


@pytest.mark.parametrize("invalid", [-1, 0x100000000, True, 0.0, "0x0", None])
def test_status_code_must_be_uint32(invalid):
    with pytest.raises(ValueError, match="32 位元無號整數"):
        SEVERITY(invalid)
