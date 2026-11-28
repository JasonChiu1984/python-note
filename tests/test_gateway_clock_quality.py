import runpy
from pathlib import Path

import pytest

EXAMPLE = Path(__file__).resolve().parents[1] / "extensions/python_industrial_data_gateway_tutorial/example.py"


@pytest.mark.parametrize(
    ("raw", "age_s", "comm_ok", "expected"),
    [
        (225, -60, True, "uncertain"),
        (225, 0, True, "good"),
        (225, 30, True, "good"),
        (225, 31, True, "stale"),
        (32767, 31, True, "uncertain"),
        (None, -5, False, "bad"),
    ],
)
def test_tag_preserves_time_and_quality_priority(raw, age_s, comm_ok, expected):
    now = 1000
    sample = runpy.run_path(str(EXAMPLE))["tag"]("AHU1_SAT", raw, now - age_s, now, comm_ok)
    assert (sample.age_s, sample.source_ts, sample.quality) == (age_s, now - age_s, expected)
