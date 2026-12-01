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


@pytest.mark.parametrize("layout", ["blank", "quoted_multiline"])
def test_duplicate_uses_parsed_records_and_emits_no_output(tmp_path, layout):
    csv_path = tmp_path / "orders.csv"
    sample = "A,c1,NA,2026-02-01T00:00:00Z,1\n"
    sample = sample + "\n" if layout == "blank" else sample.replace("c1", '"c1\ncontinued"')
    csv_path.write_text(
        "order_id,customer_id,country,created_at,amount\n"
        + sample
        + "A,c2,NA,2026-02-01T01:00:00+00:00,2\n",
        encoding="utf-8",
    )
    out = tmp_path / "out" / "report.json"
    with pytest.raises(ValueError, match=r"duplicate order_id at data records \[1, 2\]"):
        write_report(csv_path, out)
    assert not out.parent.exists()


@pytest.mark.parametrize(
    ("order_id", "timestamp", "message"),
    [
        ("A", "2026-02-01T00:00:00", r"at data records \[1\]"),
        ("A", "", r"at data records \[1\]"),
        ("A", "2026-02-01T00:00:00+99:00", r"."),
        ("   ", "2026-02-01T00:00:00Z", r"blank order_id at data records \[1\]"),
    ],
)
def test_rejects_missing_offset_or_blank_key(tmp_path, order_id, timestamp, message):
    csv_path = tmp_path / "orders.csv"
    csv_path.write_text(
        "order_id,customer_id,country,created_at,amount\n"
        f'"{order_id}",c1,NA,{timestamp},1\n',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match=message):
        load_orders(csv_path)


def test_preserves_nonblank_key_text_and_parses_mixed_offsets(tmp_path):
    csv_path = tmp_path / "orders.csv"
    csv_path.write_text(
        "order_id,customer_id,country,created_at,amount\n"
        '" A ",c1,NA," 2026-06-01T00:05:00+08:00 ",1\n'
        "A,c1,NA,2026-05-31T16:05:00Z,2\n",
        encoding="utf-8",
    )
    orders = load_orders(csv_path)
    assert orders["order_id"].tolist() == [" A ", "A"]
    assert orders["created_at"].iloc[0] == orders["created_at"].iloc[1]
    assert build_report(orders)["revenue"] == [
        {"country": "NA", "month": "2026-05", "revenue": 3.0, "orders": 2}
    ]


@pytest.mark.parametrize("name,value", [("amount", "40"), ("extra", "second")])
def test_rejects_duplicate_raw_headers_before_output(tmp_path, name, value):
    csv_path = tmp_path / "orders.csv"
    first = ",extra" if name == "extra" else ""
    row_first = ",first" if name == "extra" else ""
    csv_path.write_text(
        'order_id,customer_id,country,created_at,amount' + first + f',"{name}"\n'
        + 'o1,c1,TW,2026-05-01T00:00:00Z,20' + row_first + f',{value}\n',
        encoding="utf-8",
    )
    out = tmp_path / "export" / "report.json"
    with pytest.raises(ValueError, match=f"duplicate CSV header names:.*{name}"):
        write_report(csv_path, out)
    assert not out.parent.exists()


def test_preserves_unique_extra_headers_with_bom_and_quoted_newlines(tmp_path):
    csv_path = tmp_path / "orders.csv"
    csv_path.write_text(
        '\n  \norder_id,customer_id,country,created_at,amount,"memo, extra"\n'
        'o1,c1,TW,2026-05-01T00:00:00Z,20,"first\nsecond"\n',
        encoding="utf-8-sig",
    )
    orders = load_orders(csv_path)
    assert orders["memo, extra"].tolist() == ["first\nsecond"]
    assert build_report(orders)["revenue"] == [
        {"country": "TW", "month": "2026-05", "revenue": 20.0, "orders": 1},
    ]


@pytest.mark.parametrize(
    ("data", "count"),
    [
        ("batch-07,o-001,c-001,TW,2026-05-01T00:00:00Z,20", 6),
        ("o-001,c-001,TW,2026-05-01T00:00:00Z", 4),
        ('"   "', 1),
    ],
)
def test_rejects_wrong_record_width_before_output(tmp_path, data, count):
    csv_path = tmp_path / "orders.csv"
    csv_path.write_text(
        "order_id,customer_id,country,created_at,amount\n" + data + "\n",
        encoding="utf-8",
    )
    out = tmp_path / "export" / "report.json"
    with pytest.raises(ValueError, match=f"CSV data record 1: expected 5 fields, got {count}"):
        write_report(csv_path, out)
    assert not out.parent.exists()


def test_width_diagnostic_counts_logical_records(tmp_path):
    csv_path = tmp_path / "orders.csv"
    csv_path.write_bytes(
        (
            "order_id,customer_id,country,created_at,amount\r\n"
            'o1,"c1\r\n\r\nsecond",TW,2026-05-01T00:00:00Z,20\r\n'
            " \t\r\n"
            "o2,c2,TW,2026-05-01T00:00:00Z\r\n"
        ).encode("utf-8-sig")
    )
    with pytest.raises(ValueError, match="CSV data record 2: expected 5 fields, got 4"):
        load_orders(csv_path)


def test_width_allows_declared_extra_and_explicit_empty_amount(tmp_path):
    csv_path = tmp_path / "orders.csv"
    csv_path.write_text(
        "\n \t\nbatch_id,order_id,customer_id,country,created_at,amount\n"
        "batch-07,o-001,c-001,TW,2026-05-01T00:00:00Z,20\n"
        " \t\n"
        "batch-08,o-002,c-001,TW,2026-05-01T00:00:00Z,\n",
        encoding="utf-8-sig",
    )
    orders = load_orders(csv_path)
    assert orders.index.tolist() == [0, 1]
    assert orders["batch_id"].tolist() == ["batch-07", "batch-08"]
    report = build_report(orders)
    assert report["quality"]["amount_missing_ratio"] == 0.5
    assert report["revenue"] == [
        {"country": "TW", "month": "2026-05", "revenue": 20.0, "orders": 1},
    ]
