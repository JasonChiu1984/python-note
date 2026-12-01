"""Offline teaching calculation, Taiwan 2025 AQI breakpoints. Not official station output."""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import json
from pathlib import Path
import unittest

RULE = "Taiwan MOENV thresholds effective 2025-01-01; offline teaching estimate"
INDEX = ((0, 50), (51, 100), (101, 150), (151, 200), (201, 300), (301, 400), (401, 500))
THRESHOLDS = {
    "pm25": "0:12.4 12.5:30.4 30.5:50.4 50.5:125.4 125.5:225.4 225.5:325.4 325.5:500.4",
    "pm10": "0:30 31:75 76:190 191:354 355:424 425:504 505:604",
    "o3_8h": "0:0.054 0.055:0.070 0.071:0.085 0.086:0.105 0.106:0.200 - -",
    "o3_1h": "- - 0.101:0.134 0.135:0.204 0.205:0.404 0.405:0.504 0.505:0.604",
    "co": "0:4.4 4.5:9.4 9.5:12.4 12.5:15.4 15.5:30.4 30.5:40.4 40.5:50.4",
    "no2": "0:21 22:100 101:360 361:649 650:1249 1250:1649 1650:2049",
    "so2_1h": "0:8 9:65 66:160 161:304 - - -",
    "so2_24h": "- - - - 305:604 605:804 805:1004",
}
QUANTA = {"pm25": "0.1", "pm10": "1", "o3_8h": "0.001", "o3_1h": "0.001",
          "co": "0.1", "no2": "1", "so2_1h": "1", "so2_24h": "1"}
COLUMNS = ("hour_start", "pm25_ugm3", "pm10_ugm3", "o3_ppb", "co_ppm", "so2_ppb", "no2_ppb")
CATEGORIES = ("良好", "普通", "對敏感族群不健康", "對所有族群不健康", "非常不健康", "危害")


def hour(text: str) -> datetime:
    value = datetime.fromisoformat(text)
    if value.utcoffset() is None or value.minute or value.second or value.microsecond:
        raise ValueError("timestamp needs an explicit offset and an hour boundary")
    return value.astimezone(timezone.utc)


def concentration(text: str) -> Decimal | None:
    if not text.strip():
        return None
    try:
        value = Decimal(text)
    except InvalidOperation as exc:
        raise ValueError("invalid concentration") from exc
    if not value.is_finite() or value < 0 or value > 1_000_000:
        raise ValueError("concentration must be finite, non-negative and within lab input limits")
    return value


def read_hours(path: Path) -> dict[datetime, dict[str, Decimal | None]]:
    rows: dict[datetime, dict[str, Decimal | None]] = {}
    with path.open(encoding="utf-8-sig", newline="") as src:
        reader = csv.DictReader(src)
        if reader.fieldnames != list(COLUMNS):
            raise ValueError("wrong CSV header or column order")
        for number, line in enumerate(reader, 1):
            if None in line or None in line.values():
                raise ValueError(f"wrong field count at data record {number}")
            stamp = hour(line["hour_start"])
            if stamp in rows:
                raise ValueError(f"duplicate hour at data record {number}")
            try:
                rows[stamp] = {key: concentration(line[key]) for key in COLUMNS[1:]}
            except ValueError as exc:
                raise ValueError(f"invalid concentration at data record {number}") from exc
    return rows


def window(rows, field: str, end: datetime, length: int, minimum: int):
    """Use [end-length hours, end), not the most recent N surviving rows."""
    slots = [rows.get(end - timedelta(hours=i), {}).get(field) for i in range(1, length + 1)]
    valid = [v for v in slots if v is not None]
    return len(valid), (sum(valid) / len(valid) if len(valid) >= minimum else None)


def subindex(key: str, value: Decimal | None) -> dict:
    if value is None:
        return {"concentration": None, "status": "insufficient_hours", "index": None}
    c = value.quantize(Decimal(QUANTA[key]), rounding=ROUND_HALF_UP)
    result = {"concentration": str(c), "status": "outside_defined_band", "index": None}
    for band, interval in zip(INDEX, THRESHOLDS[key].split(), strict=True):
        if interval == "-":
            continue
        low, high = map(Decimal, interval.split(":"))
        if low <= c <= high:
            i0, i1 = band
            estimate = Decimal(i0) + (c - low) * (i1 - i0) / (high - low)
            return {**result, "status": "ok", "index": int(estimate.quantize(Decimal(1), rounding=ROUND_HALF_UP))}
    return result


def report(rows, end: datetime) -> dict:
    entries = {}
    for key, col in (("pm25", "pm25_ugm3"), ("pm10", "pm10_ugm3")):
        n12, a12 = window(rows, col, end, 12, 6)
        n4, a4 = window(rows, col, end, 4, 2)
        value = (a12 + a4) / 2 if a12 is not None and a4 is not None else None
        entries[key] = {**subindex(key, value), "valid_hours": {"12h": n12, "4h": n4}}
    # Conservative teaching policy for gas averages: require all hour slots.
    for key, col, duration in (
        ("o3_8h", "o3_ppb", 8), ("o3_1h", "o3_ppb", 1), ("co", "co_ppm", 8),
        ("so2_1h", "so2_ppb", 1), ("so2_24h", "so2_ppb", 24), ("no2", "no2_ppb", 1),
    ):
        n, value = window(rows, col, end, duration, duration)
        if value is not None and col == "o3_ppb":
            value /= 1000
        entries[key] = {**subindex(key, value), "valid_hours": {f"{duration}h": n}}

    picked = {}
    for pollutant, candidates in (
        ("PM2.5", ("pm25",)), ("PM10", ("pm10",)), ("CO", ("co",)), ("NO2", ("no2",)),
        ("O3", ("o3_8h", "o3_1h")), ("SO2", ("so2_1h", "so2_24h")),
    ):
        values = [entries[key]["index"] for key in candidates if entries[key]["index"] is not None]
        if values:
            picked[pollutant] = max(values)
    peak = max(picked.values(), default=None)
    # Conservative display: absent statistics or above-table inputs prevent a complete estimate.
    uncovered = [k for k, e in entries.items() if e["concentration"] is None]
    for k, e in entries.items():
        upper = next(x.split(":")[1] for x in reversed(THRESHOLDS[k].split()) if x != "-")
        if e["concentration"] is not None and Decimal(e["concentration"]) > Decimal(upper):
            # The ozone/SO2 branch may cover beyond the other branch's limit.
            partner = {"o3_8h": "o3_1h", "so2_1h": "so2_24h"}.get(k)
            partner_min = {"o3_8h": 301, "so2_1h": 201}.get(k, 501)
            if not partner or (entries[partner]["index"] or 0) < partner_min:
                uncovered.append(k)
    complete = not uncovered and len(picked) == 6
    category = next((name for limit, name in zip((50,100,150,200,300,500), CATEGORIES, strict=True)
                     if peak is not None and peak <= limit), None)
    return {"scope": RULE, "as_of_utc": end.isoformat(), "complete": complete,
            "uncovered_statistics": uncovered, "estimated_aqi": peak if complete else None,
            "category": category if complete else None, "available_subindex_max": peak,
            "available_max_pollutants": sorted(k for k, v in picked.items() if v == peak),
            "pollutants": picked, "statistics": entries}


class LabTests(unittest.TestCase):
    def test_new_pm25_boundaries(self):
        for v, i in (("12.4",50),("12.5",51),("30.4",100),("30.5",101),("50.4",150),("50.5",151),("500.4",500)):
            self.assertEqual(subindex("pm25", Decimal(v))["index"], i)

    def test_high_bands_are_not_extrapolated(self):
        self.assertIsNone(subindex("o3_8h", Decimal("0.201"))["index"])
        self.assertEqual(subindex("o3_1h", Decimal("0.405"))["index"], 301)
        self.assertIsNone(subindex("so2_1h", Decimal(305))["index"])
        self.assertEqual(subindex("so2_24h", Decimal(305))["index"], 201)
        self.assertIsNone(subindex("pm25", Decimal("501"))["index"])

    def test_half_up(self):
        self.assertEqual(subindex("pm25", Decimal("12.45"))["index"], 51)

    def test_demo(self):
        rows = read_hours(Path(__file__).with_name("python_taiwan_aqi_hourly_sample.csv"))
        result = report(rows, hour("2026-12-01T10:00:00+08:00"))
        self.assertTrue(result["complete"])
        self.assertEqual(result["estimated_aqi"], 118)
        self.assertEqual(result["statistics"]["pm25"]["concentration"], "37.3")

    def test_insufficient_recent_pm_is_not_zero(self):
        rows = read_hours(Path(__file__).with_name("python_taiwan_aqi_hourly_sample.csv"))
        end = hour("2026-12-01T10:00:00+08:00")
        for i in (1, 2, 3):
            rows[end-timedelta(hours=i)]["pm25_ugm3"] = None
        result = report(rows, end)
        self.assertFalse(result["complete"])
        self.assertIsNone(result["estimated_aqi"])
        self.assertIsNone(result["category"])
        self.assertEqual(result["statistics"]["pm25"]["valid_hours"], {"12h": 9, "4h": 1})

    def test_no_future_slot(self):
        end = hour("2026-12-01T10:00:00+08:00")
        self.assertEqual(window({end: {"test": Decimal(9)}}, "test", end, 1, 1), (0, None))

    def test_timestamp_and_missing_policy(self):
        for bad in ("2026-12-01T10:00:00", "2026-12-01T10:15:00+08:00"):
            with self.assertRaises(ValueError):
                hour(bad)
        for bad in ("NaN","Infinity","-1"):
            with self.assertRaises(ValueError):
                concentration(bad)
        self.assertIsNone(concentration(""))
        self.assertEqual(concentration("0"), 0)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", nargs="?", type=Path, default=Path(__file__).with_name("python_taiwan_aqi_hourly_sample.csv"))
    parser.add_argument("--as-of", default="2026-12-01T10:00:00+08:00")
    parser.add_argument("--test", action="store_true")
    args = parser.parse_args()
    if args.test:
        return 0 if unittest.main(argv=[__file__], exit=False).result.wasSuccessful() else 1
    print(json.dumps(report(read_hours(args.csv), hour(args.as_of)), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
