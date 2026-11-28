from decimal import Decimal as D
from pathlib import Path
import runpy

import pytest


DEMO = runpy.run_path(str(Path(__file__).resolve().parents[1] /
                          "extensions/python_factory_energy_metrics_tutorial/example.py"))


def test_existing_month_and_overlapping_submeter():
    main, subtotal = DEMO["MAIN_KWH"], sum(DEMO["SUB"].values())
    assert DEMO["reconcile"](main, subtotal) == (D("5800"), D("5800") / main, False)
    result = DEMO["reconcile"](main, subtotal + D("27600"))
    assert result == (D("-21800"), D("-21800") / main, True)


@pytest.mark.parametrize(("subtotal", "expected"), [("94", True), ("95", False), ("105", False), ("106", True)])
def test_strict_threshold_in_both_directions(subtotal, expected):
    assert DEMO["reconcile"](D("100"), D(subtotal))[2] is expected
