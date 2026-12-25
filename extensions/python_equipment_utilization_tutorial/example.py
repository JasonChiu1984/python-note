"""由狀態事件紀錄計算稼動率與 OEE，並把「未知」時段獨立列出（標準函式庫）。"""
from datetime import datetime, timedelta
import math

PLANNED = (datetime(2026, 11, 20, 8, 0), datetime(2026, 11, 20, 16, 0))   # 計畫生產 8 小時
EVENTS = [                     # (開始時間, 狀態)；狀態持續到下一筆事件
    ("08:00", "run"), ("09:40", "stop_changeover"), ("10:10", "run"),
    ("12:00", "unknown"),      # 閘道器斷線，無回授
    ("12:20", "run"), ("14:05", "stop_fault"), ("14:50", "run"),
]
# 已解碼狀態：運轉、換線停機、故障停機、待料停機（練習）、未知。
STATES = ("run", "stop_changeover", "stop_fault", "stop_material", "unknown")
IDEAL_CYCLE_S = 30            # 理想節拍：每件 30 秒
GOOD, TOTAL = 690, 720        # 由獨立計數器確認涵蓋整個計畫窗的良品與總產出


def durations(planned=None, events=None, *, prior_valid=False):
    """單日半開計畫窗 [start, end)；未核實窗前狀態時由 unknown 開始。"""
    start, end = PLANNED if planned is None else planned
    events = EVENTS if events is None else events
    if start.tzinfo is not None or end.tzinfo is not None:
        raise ValueError("本例使用同日、無時區的本地時間")
    if end <= start or start.date() != end.date():
        raise ValueError("本例使用同日且長度為正的計畫窗")
    acc: dict[str, timedelta] = {}
    cursor, state, previous = start, "unknown", None
    for t, next_state in events:
        at = datetime.combine(start.date(), datetime.strptime(t, "%H:%M").time())
        if previous is not None and at <= previous:
            raise ValueError("事件時間須嚴格遞增，不接受重複或倒序")
        previous = at
        if not isinstance(next_state, str) or next_state not in STATES:
            raise ValueError(f"事件 {t} 的狀態未解碼或不支援：{next_state!r}")
        if at < start:
            if prior_valid:  # 呼叫者已核實最後一筆窗前狀態持續至窗首
                state = next_state
            continue
        if at >= end:
            continue  # 右界事件不屬於本窗；仍檢查整份事件紀錄順序與狀態
        if at > cursor:
            acc[state] = acc.get(state, timedelta()) + (at - cursor)
        cursor, state = at, next_state
    acc[state] = acc.get(state, timedelta()) + (end - cursor)
    return acc


def full_window_oee(planned_seconds, good, ideal_cycle_s, *, counts_cover_window):
    """只用同一計畫窗內、覆蓋已核實的良品數；無法核實則不報。"""
    if not all(math.isfinite(v) for v in (planned_seconds, good, ideal_cycle_s)):
        raise ValueError("計畫秒數、良品數與理想節拍必須是有限數值")
    if planned_seconds <= 0 or ideal_cycle_s <= 0 or good < 0:
        raise ValueError("計畫秒數與理想節拍須為正，良品數不得為負")
    if not counts_cover_window:
        return None
    ratio = good * ideal_cycle_s / planned_seconds
    if not math.isfinite(ratio):
        raise ValueError("OEE 計算結果不是有限數值")
    return ratio


if __name__ == "__main__":
    acc = durations()
    planned = PLANNED[1] - PLANNED[0]
    for state, d in sorted(acc.items()):
        print(f"{state:<17} {d}")
    unknown = acc.get("unknown", timedelta())
    run = acc.get("run", timedelta())
    known = planned - unknown
    print(f"未知時段 {unknown}；狀態涵蓋率 {known / planned:.1%}")
    if known:
        print(f"已知時段的運轉占比 = {run} ÷ {known} = {run / known:.1%}")
    else:
        print("已知時段的運轉占比：無法計算")
    print(f"全窗可用率範圍：{run / planned:.1%}～{(run + unknown) / planned:.1%}")
    print(f"全窗品質 Q = {GOOD} ÷ {TOTAL} = {GOOD / TOTAL:.1%}")
    oee = full_window_oee(planned.total_seconds(), GOOD, IDEAL_CYCLE_S,
                          counts_cover_window=True)  # 本合成案例的前提，不是由回授推得
    print(f"全窗 OEE = {GOOD} × {IDEAL_CYCLE_S}s ÷ {planned.total_seconds():.0f}s = {oee:.1%}")
    print("有未知運轉時間，不混用全窗件數與已知運轉時間估算效能 P。")
