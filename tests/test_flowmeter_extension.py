import runpy
from pathlib import Path

import pytest

example = runpy.run_path(str(Path(__file__).resolve().parents[1] /
                            "extensions/python_flowmeter_calculation_tutorial/example.py"))
convert = example["ma_to_flow_dp"]


def test_dp_cutoff_preserves_five_percent_boundary():
    assert convert(4.04, 100, 0) == 5
    assert convert(4.039999999999999, 100) == 0
    assert convert(4.04, 100) == 0
    assert convert(4.040000000000001, 100) > 5
    assert convert(8, 100) == 50


def test_counter_diagram_requires_strict_increment_bound_and_no_reset():
    from xml.etree import ElementTree as ET

    rollover = 65_536
    previous = 100
    candidates = (1, rollover + 1)
    reads = [(previous + delta) % rollover for delta in candidates]
    assert reads == [101, 101]
    assert (previous + candidates[1]) // rollover == 1
    assert example["pulse_delta"](previous, reads[0]) == 1
    assert example["pulse_delta"](65_530, 120) == 126
    # Even equality is ambiguous: no new pulses or one complete counter cycle.
    assert (previous + rollover) % rollover == previous

    source = Path(example["__file__"]).with_name("diagram-signal-architecture.svg")
    svg = ET.parse(source)
    labels = [t.text for t in svg.findall(".//{http://www.w3.org/2000/svg}text")]
    assert any("增量須小於 65,536" in (label or "") and "未重置" in label
               for label in labels)
    description = svg.find("{http://www.w3.org/2000/svg}desc").text
    assert "65,537" in description and "100" in description and "101" in description
    published = source.parents[2] / "python_flowmeter_calculation_tutorial.html"
    assert source.read_text(encoding="utf-8").strip() in published.read_text(encoding="utf-8")


@pytest.mark.parametrize("previous,current,modulus,expected", [
    (65_530, 0, 65_536, 6),
    (65_534, 65_535, 65_536, 1),
    (65_535, 65_535, 65_536, 0),
    (99, 0, 100, 1),
    (3, 9, 100, 6),
])
def test_counter_accepts_canonical_unsigned_samples(previous, current, modulus, expected):
    assert example["pulse_delta"](previous, current, rollover=modulus) == expected


@pytest.mark.parametrize("previous,current,modulus", [
    (65_530, 65_536, 65_536),
    (-1, 5, 65_536),
    (1, 2.5, 65_536),
    (0, 0, 0),
    (0, 0, -1),
    (0, 1, 2.0),
    (0, 1, True),
    (False, 1, 10),
    (1, True, 10),
    (100, 1, 100),
    (1, 100, 100),
])
def test_counter_rejects_noncanonical_samples_before_subtraction(previous, current, modulus):
    with pytest.raises(ValueError, match="計數器"):
        example["pulse_delta"](previous, current, rollover=modulus)
