from pathlib import Path
import runpy
import pytest

ROOT=Path(__file__).resolve().parents[1]
CASE=ROOT/'extensions/python_packaging_release_engineering_tutorial/example.py'

@pytest.mark.parametrize("value",[
    "2.5.0.post1","2.5.0.dev1","1!2.0","2.5","2.5.0+build","2.5.0\n",
])
def test_partial_order_rejects_inputs_outside_documented_scope(value):
    parse=runpy.run_path(str(CASE))["parse"]
    with pytest.raises(ValueError,match="packaging.version.Version"):
        parse(value)

def test_supported_order_is_preserved():
    parse=runpy.run_path(str(CASE))["parse"]
    assert parse('2.4.1') < parse('2.5.0a0') < parse('2.5.0b0') < parse('2.5.0rc1') < parse('2.5.0')
