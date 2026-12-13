"""以合成 HVAC 日電量示範一元線性迴歸，僅用 Python 標準函式庫。"""
from dataclasses import dataclass
from datetime import date, timedelta
from math import hypot, isfinite, isclose, nextafter
from sys import float_info
from statistics import mean
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import csv
import json
import unittest


@dataclass(frozen=True)
class Row:
    day: date
    outdoor_c: float
    cooling_kwh: float


def fixture():
    temperatures = [26, 27, 26.5, 29, 28, 27.5, 30, 31, 29.5, 30.5,
                    28.5, 27, 26.5, 32, 31, 30, 29, 28, 27.5, 30,
                    29.5, 31, 32, 29, 27.5, 30, 31.5, 33]
    noise = [-21, 6, -12, 18, 2, -14, 11, 23, -7, 14, -6, -3,
             4, 17, -12, 8, -13, 5, -7, 6, -5, 17, 9, -14, -2, 14, -6, 23]
    start = date(2026, 7, 1)
    return [Row(start + timedelta(days=i), x, 610 + 54 * (x - 26) + noise[i])
            for i, x in enumerate(temperatures)]


def load_csv(path):
    rows = []
    with open(path, encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        required = {"date", "outdoor_c", "cooling_kwh"}
        fields = reader.fieldnames or ()
        if len(set(fields)) != len(fields):
            raise ValueError("CSV 欄名不可重複")
        if not required.issubset(fields):
            raise ValueError("CSV 缺少 date、outdoor_c 或 cooling_kwh")
        for n, row in enumerate(reader, start=2):
            if None in row or any(value is None for value in row.values()):
                raise ValueError(f"第 {n} 筆 CSV 記錄的欄位數與表頭不符")
            try:
                parsed = Row(date.fromisoformat(row["date"]),
                             float(row["outdoor_c"]), float(row["cooling_kwh"]))
                if not all(isfinite(v) for v in (parsed.outdoor_c, parsed.cooling_kwh)):
                    raise ValueError("不可為 NaN 或無窮大")
                if parsed.cooling_kwh < 0:
                    raise ValueError("每日耗電量不可為負")
            except (TypeError, ValueError) as exc:
                raise ValueError(f"第 {n} 列格式有誤：{exc}") from exc
            rows.append(parsed)
    return rows


@dataclass(frozen=True)
class Model:
    x0: float
    y0: float
    slope: float
    xmin: float
    xmax: float
    x_center_offset: float = 0.0
    y_center_offset: float = 0.0

    def predict(self, x):
        dx = (x - self.x0) - self.x_center_offset
        return self.y0 + (self.y_center_offset + self.slope * dx)

    def outside_training(self, x):
        return not self.xmin <= x <= self.xmax


def finite(value, label):
    if not isfinite(value):
        raise ValueError(f"{label}超出浮點數有限範圍；請檢查輸入單位與數值")
    return value


def sum_squares(values, label):
    try:
        return finite(sum(value ** 2 for value in values), label)
    except OverflowError as exc:
        raise ValueError(f"{label}超出浮點數有限範圍；請檢查輸入單位與數值") from exc


def fit(rows):
    if len(rows) < 2:
        raise ValueError("至少需要兩筆訓練資料")
    xs = [r.outdoor_c for r in rows]
    ys = [r.cooling_kwh for r in rows]
    x0, y0 = mean(xs), mean(ys)
    # Keep the mean as anchor + small offset, not a single rounded float.
    dxs = [finite(x - x0, "訓練溫度偏移量") for x in xs]
    dys = [finite(y - y0, "訓練用電偏移量") for y in ys]
    x_shift, y_shift = mean(dxs), mean(dys)
    centered_x = [dx - x_shift for dx in dxs]
    centered_y = [dy - y_shift for dy in dys]
    sxx = sum_squares(centered_x, "訓練溫度平方和")
    if not sxx:
        raise ValueError("訓練溫度無變異，無法估計斜率")
    sxy = finite(sum(dx * dy for dx, dy in zip(centered_x, centered_y)),
                 "訓練共變動總和")
    slope = finite(sxy / sxx, "迴歸斜率")
    return Model(x0, y0, slope, min(xs), max(xs), x_shift, y_shift)


def time_split(rows, test_size):
    ranked = sorted(rows, key=lambda r: r.day)
    if len({r.day for r in ranked}) != len(ranked):
        raise ValueError("每日資料須唯一；請先處理重複日期")
    if not 2 <= test_size <= len(ranked) - 2:
        raise ValueError("訓練與測試區間各至少需要兩筆")
    return ranked[:-test_size], ranked[-test_size:]


def score(observed, estimated):
    if not observed or len(observed) != len(estimated):
        raise ValueError("兩組資料須非空且同長度")
    for value in observed:
        finite(value, "實際值")
    for value in estimated:
        finite(value, "預測值")
    residuals = [finite(actual - pred, "殘差") for actual, pred in zip(observed, estimated)]
    center = mean(observed)
    # Recenter in the smaller residual coordinates: the rounded absolute
    # mean can lose the midpoint of adjacent large floats.
    offsets = [finite(y - center, "測試實際值平方和") for y in observed]
    offset_mean = mean(offsets)
    centered = [offset - offset_mean for offset in offsets]
    sst = sum_squares(centered, "測試實際值平方和")
    if not sst and any(y != observed[0] for y in observed):
        raise ValueError("測試實際值平方和低於浮點數精度；請檢查輸入單位與數值")
    r2 = None
    if sst:
        sse = finite(sum(e * e for e in residuals), "殘差平方和")
        if sst < float_info.min or (sse < float_info.min and any(residuals)):
            # Form the ratio before squaring so tiny residuals are not
            # mistaken for an exact fit. hypot avoids squaring at raw scale.
            norm_ratio = hypot(*residuals) / hypot(*centered)
            ratio = norm_ratio * norm_ratio
        else:
            ratio = sse / sst
        r2 = finite(1 - ratio, "測試 R²")
    return {"mae_kwh_per_day": mean(abs(e) for e in residuals),
            "bias_actual_minus_prediction": mean(residuals),
            "r2": r2}


def evaluate(rows, test_size=8):
    train, test = time_split(rows, test_size)
    m = fit(train)
    actual = [r.cooling_kwh for r in test]
    predicted = [m.predict(r.outdoor_c) for r in test]
    return train, test, m, score(actual, predicted), score(actual, [m.y0] * len(test))


class Checks(unittest.TestCase):
    def test_fit_exact_line(self):
        d = date(2026, 1, 1)
        m = fit([Row(d, x, 100 + 12 * x) for x in (1, 2, 3)])
        self.assertTrue(isclose(m.slope, 12.0))
        self.assertTrue(isclose(m.predict(4), 148.0))
        self.assertTrue(m.outside_training(4))

    def test_fit_preserves_midpoint_between_adjacent_floats(self):
        d = date(2026, 1, 1)
        for x0 in (26.0, 1e16, -1e16):
            with self.subTest(x0=x0):
                x1 = nextafter(x0, float("inf"))
                model = fit([Row(d, x0, 610.0), Row(d, x1, 630.0)])
                self.assertAlmostEqual(model.slope / (20 / (x1 - x0)), 1.0)
                self.assertEqual((model.predict(x0), model.predict(x1)),
                                 (610.0, 630.0))

    def test_fit_preserves_large_target_offset(self):
        d = date(2026, 1, 1)
        target = 1e16
        model = fit([Row(d, 26.0, target), Row(d, 28.0, target + 2.0)])
        self.assertEqual(model.slope, 1)
        self.assertEqual(model.predict(29.0), target + 4.0)

    def test_constant_x_rejected(self):
        d = date(2026, 1, 1)
        with self.assertRaises(ValueError):
            fit([Row(d, 30, 10), Row(d, 30, 20)])

    def test_constant_target_r2_undefined(self):
        self.assertIsNone(score([2.0, 2.0], [2.0, 2.0])["r2"])

    def test_r2_can_be_negative(self):
        self.assertLess(score([2.0, 3.0], [1.0, 1.0])["r2"], 0)

    def test_finite_csv_can_yield_nonfinite_predictions(self):
        d = date(2026, 1, 1)
        rows = [Row(d + timedelta(days=i), x, y)
                for i, (x, y) in enumerate([(25, 0), (26, 1e308), (28, 0), (29, 0)])]
        with self.assertRaisesRegex(ValueError, "預測值超出浮點數有限範圍"):
            evaluate(rows, 2)

    def test_scoring_rejects_overflow_and_does_not_confuse_underflow_with_constant(self):
        with self.assertRaisesRegex(ValueError, "實際值平方和超出浮點數有限範圍"):
            score([0.0, 1e308], [0.0, 0.0])
        with self.assertRaisesRegex(ValueError, "殘差平方和超出浮點數有限範圍"):
            score([0.0, 1.0], [1e308, 1e308])
        with self.assertRaisesRegex(ValueError, "實際值平方和低於浮點數精度"):
            score([0.0, 1e-200], [0.0, 0.0])

    def test_subnormal_squares_do_not_report_a_perfect_fit(self):
        for scale in (1.0, 1e-162):
            with self.subTest(scale=scale):
                actual = [0.0, 4 * scale]
                predicted = [scale, 3 * scale]
                self.assertAlmostEqual(score(actual, predicted)["r2"], 0.75)
                self.assertEqual(score(actual, actual)["r2"], 1.0)

    def test_r2_stable_when_observed_and_predicted_have_a_large_common_offset(self):
        # SSE = 4, SST = 2; the exact R² is -1 for all three origins.
        for base in (0.0, 1e16, -1e16):
            with self.subTest(base=base):
                actual = [base, base + 2.0]
                predicted = [base, base]
                result = score(actual, predicted)
                self.assertEqual(result, {"mae_kwh_per_day": 1.0,
                                          "bias_actual_minus_prediction": 1.0,
                                          "r2": -1.0})
                self.assertEqual(score(actual, actual)["r2"], 1.0)

    def test_holdout_and_baseline(self):
        train, test, m, result, baseline = evaluate(list(reversed(fixture())))
        self.assertLess(train[-1].day, test[0].day)
        self.assertEqual((len(train), len(test)), (20, 8))
        self.assertEqual(sum(m.outside_training(r.outdoor_c) for r in test), 1)
        self.assertLess(result["mae_kwh_per_day"], baseline["mae_kwh_per_day"])

    def load_fixture_csv(self, text):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.csv"
            path.write_text(text, encoding="utf-8")
            return load_csv(path)

    def test_duplicate_csv_header_rejected(self):
        with self.assertRaisesRegex(ValueError, "欄名不可重複"):
            self.load_fixture_csv("date,outdoor_c,outdoor_c,cooling_kwh\n"
                                  "2026-07-01,26,35,610\n")

    def test_inconsistent_csv_record_width_rejected(self):
        normal = "date,outdoor_c,cooling_kwh"
        for header, row in ((normal, "2026-07-01,26,610,extra"),
                            (normal, "2026-07-01,26"),
                            (normal + ",note", "2026-07-01,26,610")):
            with self.subTest(header=header, row=row):
                with self.assertRaisesRegex(ValueError, "第 2 筆 CSV 記錄"):
                    self.load_fixture_csv(f"{header}\n{row}\n")

    def test_reordered_csv_with_bom_and_optional_column(self):
        rows = self.load_fixture_csv(
            '\ufeffcooling_kwh,note,date,outdoor_c\n'
            '610,"檢修,完畢",2026-07-01,26\n'
            '650,,2026-07-02,27\n')
        self.assertEqual(rows, [Row(date(2026, 7, 1), 26, 610),
                                Row(date(2026, 7, 2), 27, 650)])

    def test_duplicate_date_rejected(self):
        rows = fixture()
        with self.assertRaises(ValueError):
            time_split(rows + [rows[0]], 8)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", help="自有 CSV：date,outdoor_c,cooling_kwh")
    parser.add_argument("--test-size", type=int, default=8)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        result = unittest.TextTestRunner(verbosity=2).run(
            unittest.defaultTestLoader.loadTestsFromTestCase(Checks))
        return int(not result.wasSuccessful())
    try:
        train, test, m, metrics, baseline = evaluate(
            load_csv(args.csv) if args.csv else fixture(), args.test_size)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps({
        "source": "CSV" if args.csv else "合成資料，非場域實測",
        "train": [str(train[0].day), str(train[-1].day), len(train)],
        "test": [str(test[0].day), str(test[-1].day), len(test)],
        "x0_c": m.x0, "y0_kwh_per_day": m.y0, "slope_kwh_per_c_per_day": m.slope,
        "x_center_offset_c": m.x_center_offset,
        "y_center_offset_kwh_per_day": m.y_center_offset,
        "training_range_c": [m.xmin, m.xmax],
        "outside_training": [str(r.day) for r in test if m.outside_training(r.outdoor_c)],
        "metrics": metrics, "baseline": baseline,
    }, ensure_ascii=False, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
