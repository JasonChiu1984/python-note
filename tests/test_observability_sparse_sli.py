import json
import runpy
from pathlib import Path

import pytest

EXAMPLE = Path(__file__).resolve().parents[1] / "extensions/python_observability_operations_tutorial/example.py"
FAIL = {"ts": "10:00:01", "event": "poll", "device": "M03", "ok": False, "ms": 1000, "err": "timeout"}
OK = {"ts": "10:00:02", "event": "poll", "device": "M01", "ok": True, "ms": 42}


def report(events, capsys):
    fixture = runpy.run_path(str(EXAMPLE))
    log = "\n".join(map(json.dumps, events)) if events is not None else fixture["LOG"]
    fixture["report"](log)
    return capsys.readouterr().out


@pytest.mark.parametrize("events", [[], [{"event": "config_reload"}]])
def test_no_polls_has_no_denominator(events, capsys):
    out = report(events, capsys)
    assert "輪詢 0 次，成功率無資料" in out
    assert "消耗速率無資料" in out
    assert "P95 無資料（0 筆）" in out


def test_all_failed_keeps_availability_and_error_events(capsys):
    out = report([FAIL] * 3, capsys)
    assert "輪詢 3 次，成功率 0.0%" in out
    assert "消耗速率 100.0 倍" in out
    assert "P95 無資料（0 筆）" in out
    assert "'M03': '0%'" in out
    assert out.count("'timeout'") == 3


def test_single_success_shows_sample_without_p95(capsys):
    out = report([FAIL] * 3 + [OK], capsys)
    assert "輪詢 4 次，成功率 25.0%" in out
    assert "消耗速率 75.0 倍" in out
    assert "P95 無資料（1 筆：42 ms）" in out


def test_original_window_keeps_numeric_outputs(capsys):
    out = report(None, capsys)
    assert "輪詢 9 次，成功率 77.8%" in out
    assert "P95 = 144 ms，最大 180 ms" in out
    assert "消耗速率 22.2 倍" in out


@pytest.mark.parametrize(
    ("event", "field"),
    [
        ({**OK, "ok": 2}, "ok"),
        ({**OK, "ok": "false"}, "ok"),
        ({**OK, "ms": True}, "ms"),
        ({**OK, "ms": float("nan")}, "ms"),
        ({**OK, "ms": float("inf")}, "ms"),
        ({**OK, "ms": 10 ** 320}, "ms"),
        ({**OK, "ms": -1}, "ms"),
        ({**OK, "device": ""}, "device"),
        ({**FAIL, "err": None}, "err"),
    ],
)
def test_invalid_poll_stops_before_reporting(event, field, capsys):
    with pytest.raises(ValueError, match=rf"第 2 行：.*\b{field}\b"):
        report([OK, event], capsys)
    assert capsys.readouterr().out == ""
