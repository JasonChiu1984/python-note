from __future__ import annotations

import json
from pathlib import Path

import pytest

from pandas_etl_report.pipeline import build_report, load_orders, write_report


def test_load_orders_validates_required_columns(tmp_path):
    csv_path = tmp_path / "orders.csv"
    csv_path.write_text("order_id,amount\no-001,1200\n", encoding="utf-8")

    with pytest.raises(ValueError, match="missing columns"):
        load_orders(csv_path)


def test_build_report_quality_and_revenue(tmp_path):
    csv_path = tmp_path / "orders.csv"
    csv_path.write_text(
        "order_id,customer_id,country,created_at,amount\n"
        "o-001,c-001,TW,2026-05-01T10:20:00+08:00,1200\n"
        "o-002,c-002,JP,2026-05-02T09:30:00+09:00,\n",
        encoding="utf-8",
    )

    report = build_report(load_orders(csv_path))

    assert report["quality"]["rows"] == 2
    assert report["quality"]["amount_missing_ratio"] == 0.5
    assert report["revenue"] == [{"country": "TW", "month": "2026-05", "revenue": 1200.0, "orders": 1}]


def test_write_report(tmp_path):
    csv_path = tmp_path / "orders.csv"
    csv_path.write_text(
        "order_id,customer_id,country,created_at,amount\n"
        "o-001,c-001,TW,2026-05-01T10:20:00+08:00,1200\n",
        encoding="utf-8",
    )

    output = write_report(csv_path, tmp_path / "report.json")
    payload = json.loads(output.read_text(encoding="utf-8"))

    assert payload["quality"]["rows"] == 1
    assert payload["revenue"][0]["country"] == "TW"


def test_empty_report_has_null_missing_ratio(tmp_path):
    csv_path = tmp_path / "orders.csv"
    csv_path.write_text("order_id,customer_id,country,created_at,amount\n", encoding="utf-8")
    output = write_report(csv_path, tmp_path / "report.json")
    report = json.loads(output.read_text(encoding="utf-8"))
    assert report["quality"]["amount_missing_ratio"] is None
    assert report["revenue"] == []


def test_month_uses_utc_boundary(tmp_path):
    csv_path = tmp_path / "orders.csv"
    csv_path.write_text(
        "order_id,customer_id,country,created_at,amount\n"
        "o-001,c-001,TW,2026-06-01T00:05:00+08:00,20\n", encoding="utf-8"
    )
    report = build_report(load_orders(csv_path))
    assert report["revenue"][0]["month"] == "2026-05"


def test_csv_missing_markers_are_column_contracts(tmp_path: Path) -> None:
    csv_path = tmp_path / "country-sentinels.csv"
    csv_path.write_text(
        "order_id,customer_id,country,created_at,amount\n"
        "0007,c1,NA,2026-06-01T00:00:00Z,20\n"
        "NULL,c2,,2026-06-02T00:00:00Z,5\n"
        "0009,c3,TW,2026-06-03T00:00:00Z,\n",
        encoding="utf-8",
    )
    orders = load_orders(csv_path)
    assert orders["order_id"].tolist() == ["0007", "NULL", "0009"]
    assert orders["country"].isna().tolist() == [False, True, False]
    report = build_report(orders)
    assert report["quality"] == {"rows": 3, "amount_missing_ratio": 0.3333, "countries": ["NA"]}
    assert report["revenue"] == [
        {"country": "NA", "month": "2026-06", "revenue": 20.0, "orders": 1},
        {"country": None, "month": "2026-06", "revenue": 5.0, "orders": 1},
    ]


HEADER = "order_id,customer_id,country,created_at,amount\n"


def test_naive_timestamp_is_rejected_not_assumed_utc(tmp_path):
    # 台北 6 月 1 日 00:05 若被當成 UTC 會歸入 6 月，實際是 UTC 5 月 31 日。
    csv_path = tmp_path / "orders.csv"
    csv_path.write_text(
        HEADER + "o-001,c-001,TW,2026-05-31T23:00:00Z,10\n"
        "o-002,c-001,TW,2026-06-01T00:05:00,20\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match=r"naive at CSV rows \[3\]"):
        load_orders(csv_path)


def test_duplicate_order_id_is_rejected(tmp_path):
    # 同一張訂單匯出兩次時，revenue 會加倍、orders 卻因 nunique 仍是 1。
    csv_path = tmp_path / "orders.csv"
    csv_path.write_text(
        HEADER + "o-001,c-001,TW,2026-05-01T10:00:00+08:00,20\n"
        "o-002,c-002,JP,2026-05-02T10:00:00+09:00,30\n"
        "o-001,c-001,TW,2026-05-01T10:00:00+08:00,20\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match=r"duplicate order_id at CSV rows \[2, 4\]"):
        load_orders(csv_path)


@pytest.mark.parametrize(
    ("row", "column"),
    [("o-001,c-001,TW,,20", "created_at"), (",c-001,TW,2026-05-01T10:00:00Z,20", "order_id")],
)
def test_blank_key_or_time_is_rejected(tmp_path, row, column):
    csv_path = tmp_path / "orders.csv"
    csv_path.write_text(HEADER + row + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match=f"{column} is required; blank at CSV rows \\[2\\]"):
        load_orders(csv_path)


def test_sample_report_matches_readme():
    sample = Path(__file__).resolve().parents[1] / "samples" / "orders.csv"
    report = build_report(load_orders(sample))
    assert report["quality"] == {"rows": 4, "amount_missing_ratio": 0.25, "countries": ["JP", "TW"]}
    assert report["revenue"] == [
        {"country": "JP", "month": "2026-05", "revenue": 860.0, "orders": 1},
        {"country": "TW", "month": "2026-05", "revenue": 1610.0, "orders": 2},
    ]
