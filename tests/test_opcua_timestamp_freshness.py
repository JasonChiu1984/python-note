import json
import runpy
from datetime import datetime, timedelta, timezone
from pathlib import Path

EXAMPLE = Path(__file__).resolve().parents[1] / "extensions/python_opcua_deep_dive/example.py"
freshness = runpy.run_path(str(EXAMPLE))["freshness"]
NOW = datetime(2026, 11, 28, 10, tzinfo=timezone.utc)


def test_future_source_is_not_fresh():
    assert freshness(NOW + timedelta(seconds=5), NOW, NOW).startswith("時戳異常")


def test_server_timestamp_can_be_absent():
    out = freshness(NOW - timedelta(seconds=5), None, NOW)
    assert out.startswith("新鮮")
    assert "伺服器時間未提供" in out
    assert freshness(NOW - timedelta(seconds=31), None, NOW).startswith("過期")


def test_missing_source_cannot_be_replaced_by_server_time():
    assert freshness(None, NOW, NOW) == "無來源時間，無法判斷來源資料時效"
    assert freshness(None, None, NOW) == freshness(None, NOW, NOW)


def test_unsynchronized_or_unqualified_timestamps_are_not_fresh():
    source = NOW - timedelta(seconds=5)
    assert freshness(source, source - timedelta(seconds=1), NOW).startswith("時戳異常")
    assert freshness(source, NOW + timedelta(seconds=1), NOW).startswith("時戳異常")
    assert freshness(source.replace(tzinfo=None), NOW, NOW).startswith("時戳異常")


def test_utc_offsets_and_expiration_boundary():
    source = (NOW - timedelta(seconds=30)).astimezone(timezone(timedelta(hours=8)))
    assert freshness(source, NOW, NOW).startswith("新鮮（來源時間距今 30s")
    assert freshness(source - timedelta(microseconds=1), NOW, NOW).startswith("過期")


def test_missing_source_exercise_agrees_with_example():
    root = EXAMPLE.parents[2]
    metadata = json.loads(EXAMPLE.with_name("meta.json").read_text(encoding="utf-8"))
    question = "若 SourceTimestamp 為空，只有 ServerTimestamp，資料時效該怎麼判斷？"
    answers = [exercise["a"] for exercise in metadata["exercises"] if exercise["q"] == question]
    assert len(answers) == 1
    answer, = answers
    assert freshness(None, NOW, NOW) in answer
    assert "不能用它補成來源時戳" in answer
    assert "只能以伺服器時間近似" not in answer
    expected = f'<p>{question}</p><details><summary>看解答</summary>{answer}</details>'
    rendered = (root / "python_opcua_deep_dive.html").read_text(encoding="utf-8")
    assert rendered.count(expected) == 1
