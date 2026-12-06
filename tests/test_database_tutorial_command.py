"""Execute the documented stock-Python smoke test from a fresh checkout."""
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def test_unit_of_work_card_command_matches_actual_unittest_output():
    html = (ROOT / "python_database_engineering_tutorial.html").read_text(encoding="utf-8")
    line = re.search(r'^\s*(\["sample-tests", .+\])$', html, re.MULTILINE)
    assert line is not None
    _, _, _, _, command, expected = json.loads(line[1])
    cd, unittest = map(shlex.split, command.splitlines())
    assert cd == ["cd", "範例程式碼/database_unit_of_work"]
    assert unittest == [
        "PYTHONPATH=src", "python3", "-m", "unittest", "discover", "-s", "tests", "-v"
    ]
    result = subprocess.run(
        [sys.executable, *unittest[2:]],
        cwd=ROOT / cd[1],
        env={**os.environ, "PYTHONPATH": "src", "PYTHONNOUSERSITE": "1"},
        text=True,
        capture_output=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    count = re.search(r"Ran (\d+) tests? in ", result.stderr)
    assert count and int(count[1]) > 0
    assert f"{count[1]} 項測試" in expected
    assert result.stderr.rstrip().endswith("OK")
