"""中級綜合練習：dataclass、生成器、上下文管理器、例外分類與日誌，一起完成「讀點位表 → 驗證 → 摘要」（標準函式庫）。"""
import csv
import io
import logging
import math
from contextlib import contextmanager
from dataclasses import dataclass
from time import perf_counter

logging.basicConfig(format="%(levelname)s %(message)s", level=logging.INFO, stream=__import__("sys").stdout)
log = logging.getLogger("points")

CSV_TEXT = """name,addr,scale,unit
AHU1_SAT,0,0.1,degC
AHU1_RAT,1,0.1,degC
CH1_KW,100,abc,kW
CH1_KW,101,1,kW
AHU1_DMP,70000,1,%
"""


class PointError(ValueError):
    """點位資料錯誤：可以略過該列繼續處理。"""


class SchemaError(ValueError):
    """表頭錯誤：停止匯入，而不是略過全部資料。"""


REQUIRED_FIELDS = ("name", "addr", "scale", "unit")


@dataclass(frozen=True)
class Point:
    name: str
    addr: int
    scale: float
    unit: str


def rows(text):
    reader = csv.DictReader(io.StringIO(text, newline=''), strict=True)
    # 逐列解析；StringIO 仍持有完整字串。csv.Error 必須中止整份匯入。
    fields = reader.fieldnames or []
    if not set(REQUIRED_FIELDS).issubset(fields):
        raise SchemaError("CSV 表頭缺少必要欄位")
    if len(fields) != len(set(fields)) or any(not field.strip() for field in fields):
        raise SchemaError("CSV 表頭有重複或空白欄名")
    yield from reader


def parse(row, line):
    if None in row or any(row[field] is None or not row[field].strip()
                          for field in REQUIRED_FIELDS):
        raise PointError(f"第 {line} 列欄位缺少、空白或多出")
    try:
        p = Point(row["name"], int(row["addr"]), float(row["scale"]), row["unit"])
    except ValueError as e:
        raise PointError(f"第 {line} 列格式錯誤：{e}") from e
    if not 0 <= p.addr <= 65535:
        raise PointError(f"第 {line} 列位址超出範圍：{p.addr}")
    if not math.isfinite(p.scale):
        raise PointError(f"第 {line} 列 scale 必須是有限數值")
    return p


@contextmanager
def timed(label):
    start = perf_counter()
    try:
        yield
    except Exception as e:
        log.error("%s 中止：%s", label, e)
        raise  # 記錄失敗，不把程式或檔案錯誤當成可略過的資料錯誤
    else:
        log.info("%s 完成（耗時已記錄，不印出以保持輸出可重現）", label)
    finally:
        _ = perf_counter() - start


def collect_points(text):
    points, seen = [], set()
    with timed("點位表驗證"):
        for line, row in enumerate(rows(text), start=2):
            try:
                p = parse(row, line)
            except PointError as e:
                log.warning("%s", e)
                continue
            if p.name in seen:
                log.warning("第 %d 列名稱重複：%s", line, p.name)
                continue
            seen.add(p.name)
            points.append(p)
    return points


if __name__ == "__main__":
    points = collect_points(CSV_TEXT)
    by_unit = {}
    for p in points:
        by_unit.setdefault(p.unit, []).append(p.name)
    print(f"有效點位 {len(points)} 個：", by_unit)
