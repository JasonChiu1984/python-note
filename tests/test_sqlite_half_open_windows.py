import runpy
from pathlib import Path

import pytest

EXAMPLE = Path(__file__).resolve().parents[1] / "extensions/python_database_engineering_tutorial/example.py"


@pytest.mark.parametrize("query,points", [("q1", 1), ("q2", 50)])
def test_adjacent_hour_windows_assign_boundary_once(query, points):
    example = runpy.run_path(str(EXAMPLE))
    first = example[query].replace("avg(value)", "ts")
    second = first.replace("1795803600", "1795807200").replace("1795800000", "1795803600")
    try:
        previous = [t for (t,) in example["db"].execute(first)]
        following = [t for (t,) in example["db"].execute(second)]
    finally:
        example["db"].close()
    assert len(previous) == len(following) == 60 * points
    assert 1795803600 not in previous
    assert following.count(1795803600) == points
    assert set(previous).isdisjoint(following)
