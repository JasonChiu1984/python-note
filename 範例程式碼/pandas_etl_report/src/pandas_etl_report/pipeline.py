from __future__ import annotations

from collections import Counter
from collections.abc import Iterator
import csv
import json
import re
from pathlib import Path
from typing import Any, TextIO

import pandas as pd

REQUIRED_COLUMNS = {"order_id", "customer_id", "country", "created_at", "amount"}

_EXPLICIT_OFFSET = re.compile(r"(?:Z|[+-][0-9]{2}:?[0-9]{2})$")


def _record_numbers(mask: pd.Series) -> list[int]:
    """Return one-based parsed data-record numbers, not physical line numbers."""
    return [int(position) + 1 for position in mask.to_numpy().nonzero()[0]]


def _nonblank_records(stream: TextIO) -> Iterator[list[str]]:
    """Skip only blank physical records, not quoted values or embedded newlines."""
    last_line = ""

    def lines() -> Iterator[str]:
        nonlocal last_line
        for last_line in stream:
            yield last_line

    reader = csv.reader(lines())
    previous_end = 0
    for row in reader:
        single_line = reader.line_num == previous_end + 1
        previous_end = reader.line_num
        if not single_line or last_line.strip(" \t\r\n"):
            yield row


def load_orders(csv_path: Path) -> pd.DataFrame:
    # Check names and widths before pandas can infer an index or fill short rows.
    with csv_path.open(encoding="utf-8-sig", newline="") as stream:
        records = _nonblank_records(stream)
        header = next(records, [])
        duplicates = sorted(name for name, count in Counter(header).items() if count > 1)
        if duplicates:
            raise ValueError(f"duplicate CSV header names: {duplicates}")
        for number, row in enumerate(records, start=1):
            if len(row) != len(header):
                raise ValueError(
                    f"CSV data record {number}: expected {len(header)} fields, got {len(row)}"
                )
        stream.seek(0)
        orders = pd.read_csv(
            stream,
            keep_default_na=False,
            # 只把契約欄位的空欄當缺值。NA 國別碼與 NULL 識別碼可合法存在。
            na_values={column: [""] for column in REQUIRED_COLUMNS},
            dtype={
                "order_id": "string",
                "customer_id": "string",
                "country": "string",
                "created_at": "string",
                "amount": "float64",
            },
        )
    missing = REQUIRED_COLUMNS - set(orders.columns)
    if missing:
        raise ValueError(f"missing columns: {sorted(missing)}")

    ids = orders["order_id"]
    blank = ids.fillna("").str.strip().eq("")
    if blank.any():
        raise ValueError(f"blank order_id at data records {_record_numbers(blank)}")
    duplicate = ids.duplicated(keep=False)
    if duplicate.any():
        raise ValueError(f"duplicate order_id at data records {_record_numbers(duplicate)}")

    timestamps = orders["created_at"].str.strip()
    no_offset = ~timestamps.str.contains(_EXPLICIT_OFFSET, na=False)
    if no_offset.any():
        raise ValueError(f"created_at needs Z or a UTC offset at data records {_record_numbers(no_offset)}")
    orders["created_at"] = pd.to_datetime(timestamps, utc=True, format="ISO8601", errors="raise")
    return orders


def build_report(orders: pd.DataFrame) -> dict[str, Any]:
    amount_missing_ratio = round(float(orders["amount"].isna().mean()), 4) if len(orders) else None
    clean = orders.loc[orders["amount"].notna()].copy()
    if clean["amount"].isin([float("inf"), float("-inf")]).any():
        raise ValueError("amount must be finite")
    clean["month"] = clean["created_at"].dt.strftime("%Y-%m")

    revenue = (
        clean.groupby(["country", "month"], dropna=False)
        .agg(revenue=("amount", "sum"), orders=("order_id", "nunique"))
        .reset_index()
        .sort_values(["country", "month"])
    )

    return {
        "quality": {
            "rows": int(len(orders)),
            "amount_missing_ratio": amount_missing_ratio,
            "countries": sorted(clean["country"].dropna().unique().tolist()),
        },
        "revenue": revenue.astype(object).where(revenue.notna(), None).to_dict(orient="records"),
    }


def write_report(csv_path: Path, output_path: Path) -> Path:
    report = build_report(load_orders(csv_path))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    return output_path
