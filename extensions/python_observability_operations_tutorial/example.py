"""從結構化日誌計算 SLI：成功率、P95 延遲、錯誤預算消耗（標準函式庫）。"""
import json
from math import isfinite
from statistics import quantiles

LOG = """\
{"ts":"10:00:01","event":"poll","device":"M01","ok":true,"ms":42}
{"ts":"10:00:01","event":"poll","device":"M02","ok":true,"ms":51}
{"ts":"10:00:02","event":"poll","device":"M03","ok":false,"ms":1000,"err":"timeout"}
{"ts":"10:00:06","event":"poll","device":"M01","ok":true,"ms":39}
{"ts":"10:00:06","event":"poll","device":"M02","ok":true,"ms":47}
{"ts":"10:00:07","event":"poll","device":"M03","ok":false,"ms":1000,"err":"timeout"}
{"ts":"10:00:11","event":"poll","device":"M01","ok":true,"ms":44}
{"ts":"10:00:11","event":"poll","device":"M02","ok":true,"ms":180}
{"ts":"10:00:12","event":"poll","device":"M03","ok":true,"ms":61}
{"ts":"10:00:12","event":"config_reload","by":"ops"}
"""
SLO_SUCCESS = 0.99                       # 目標：99% 輪詢成功


def validated_polls(log):
    polls = []
    for line_no, line in enumerate(log.splitlines(), 1):
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            raise ValueError(f"第 {line_no} 行：JSON 無法解析") from None
        if not isinstance(record, dict) or not isinstance(record.get("event"), str):
            raise ValueError(f"第 {line_no} 行：必須是含 event 字串的物件")
        if record["event"] != "poll":
            continue

        def nonempty_text(field):
            value = record.get(field)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"第 {line_no} 行：{field} 必須是非空文字")

        nonempty_text("device")
        if type(record.get("ok")) is not bool:
            raise ValueError(f"第 {line_no} 行：ok 必須是 JSON 布林值")
        if record["ok"]:
            duration = record.get("ms")
            try:
                valid = type(duration) in (int, float) and 0 <= duration and isfinite(duration)
            except OverflowError:
                valid = False
            if not valid:
                raise ValueError(f"第 {line_no} 行：成功輪詢的 ms 必須是非負有限數字")
        else:
            nonempty_text("ts")
            nonempty_text("err")
        polls.append(record)
    return polls


def report(log):
    polls = validated_polls(log)
    ok = sum(r["ok"] for r in polls)
    rate = ok / len(polls) if polls else None
    lat = [r["ms"] for r in polls if r["ok"]]
    if rate is None:
        print(f"輪詢 0 次，成功率無資料（SLO {SLO_SUCCESS:.0%}）")
    else:
        print(f"輪詢 {len(polls)} 次，成功率 {rate:.1%}（SLO {SLO_SUCCESS:.0%}）")

    if len(lat) >= 2:
        p95 = quantiles(lat, n=20, method="inclusive")[-1]
        print(f"成功請求延遲 P95 = {p95:.0f} ms，最大 {max(lat)} ms")
    elif lat:
        print(f"成功請求延遲 P95 無資料（1 筆：{lat[0]} ms）")
    else:
        print("成功請求延遲 P95 無資料（0 筆）")

    if rate is None:
        print("錯誤預算消耗速率無資料")
    else:
        budget = 1 - SLO_SUCCESS
        burn = (1 - rate) / budget
        print(f"錯誤預算消耗速率 {burn:.1f} 倍（> 1 代表照此速度會在期限前耗盡）")
    by_dev = {}
    for r in polls:
        by_dev.setdefault(r["device"], []).append(r["ok"])
    print("各設備成功率：", {d: f"{sum(v) / len(v):.0%}" for d, v in sorted(by_dev.items())})
    errs = [(r["ts"], r["device"], r["err"]) for r in polls if not r["ok"]]
    print("錯誤事件：", errs)


if __name__ == "__main__":
    report(LOG)
