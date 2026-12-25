"""OPC UA 整合契約的三個基本功：NodeId 解析、StatusCode 分級、DataValue 時效判斷（標準函式庫）。"""
import re
from datetime import datetime, timedelta, timezone

NODEID = re.compile(r"(?:ns=(?P<ns>\d+)|nsu=(?P<nsu>[^;]+));(?P<kind>[isgb])=(?P<id>.+)")


def parse_nodeid(text):
    """拆出教學用欄位；不驗證識別碼內容或 Namespace URI。"""
    m = NODEID.fullmatch(text)
    if not m:
        if text.startswith(("i=", "s=", "g=", "b=")):          # 省略 ns 代表 namespace 0
            kind, ident = text.split("=", 1)
            return {"ns": 0, "kind": kind, "id": ident}
        raise ValueError(f"無法解析 NodeId：{text}")
    d = m.groupdict()
    return {"ns": int(d["ns"]) if d["ns"] else None, "nsu": d["nsu"], "kind": d["kind"], "id": d["id"]}


def severity(status_code: int):
    """用戶端品質分級：00 Good、01 Uncertain；10 Bad、11 Reserved 均視為 Bad。"""
    if not isinstance(status_code, int) or isinstance(status_code, bool) or not 0 <= status_code <= 0xFFFFFFFF:
        raise ValueError("StatusCode 必須是 32 位元無號整數")
    return ("Good", "Uncertain", "Bad", "Bad")[status_code >> 30]


def freshness(source_ts, server_ts, now, max_age=timedelta(seconds=30)):
    """教學用來源時間門檻，不取代 StatusCode 或連線健康檢查。"""
    if source_ts is None:
        return "無來源時間，無法判斷來源資料時效"
    stamps = (source_ts, now) if server_ts is None else (source_ts, server_ts, now)
    if any(stamp.utcoffset() is None for stamp in stamps):
        return "時戳異常（未標註時區，無法判斷時效）"
    source_ts = source_ts.astimezone(timezone.utc)
    now = now.astimezone(timezone.utc)
    if server_ts is not None:
        server_ts = server_ts.astimezone(timezone.utc)
    if source_ts > now or (server_ts is not None and not source_ts <= server_ts <= now):
        return "時戳異常（時間先後不一致，先核對時鐘，不判定為新鮮）"
    age = now - source_ts
    verdict = "過期" if age > max_age else "新鮮"
    detail = ("伺服器時間未提供" if server_ts is None
              else f"伺服器與來源時戳相差 {(server_ts - source_ts).total_seconds():.0f}s")
    return f"{verdict}（來源時間距今 {age.total_seconds():.0f}s，{detail}）"


if __name__ == "__main__":
    for t in (
        "ns=2;s=AHU01.SAT", "nsu=urn:example:plant;s=AHU01.SAT", "i=2258",
        "g=09087e75-8e5e-499b-954f-f2a9603db28a", "b=QQ==", "ns=3;i=1001", "AHU01.SAT",
    ):
        try:
            print(f"{t:<36} → {parse_nodeid(t)}")
        except ValueError as e:
            print(f"{t:<36} → {e}")
    for code in (0x00000000, 0x40920000, 0x80340000, 0x808A0000):
        print(f"StatusCode 0x{code:08X} → {severity(code)}")
    now = datetime(2026, 11, 28, 10, 0, 0, tzinfo=timezone.utc)
    print(freshness(now - timedelta(seconds=5), now - timedelta(seconds=4), now))
    print(freshness(now - timedelta(minutes=10), now - timedelta(seconds=2), now))
    print(freshness(now - timedelta(seconds=5), None, now))
    print(freshness(now + timedelta(seconds=5), now, now))
