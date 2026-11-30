"""前端資料流的後端支援：Server-Sent Events（SSE）格式、事件 ID 續傳與節流（標準函式庫）。

EventSource 以最後收到的事件 ID 重連。本範例只示範篩選後的畫面讀值，不是完整歷史。
"""
import json
from itertools import islice

EVENTS = [(i, {"point": "AHU1_SAT", "value": round(22.0 + i * 0.1, 1)}) for i in range(1, 9)]


def sse(event_id, data, event="reading"):
    return f"id: {event_id}\nevent: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def stream(last_event_id=None, min_delta=0.25):
    """從 last_event_id 之後送出；數值變化小於 min_delta 的略過，降低前端重繪。"""
    last_sent = None
    for eid, data in EVENTS:
        if last_event_id is not None and eid <= last_event_id:
            continue
        if last_sent is not None and abs(data["value"] - last_sent) < min_delta:
            continue
        last_sent = data["value"]
        yield sse(eid, data)
    yield "retry: 5000\n\n"                   # 告訴瀏覽器斷線後 5 秒重連


if __name__ == "__main__":
    print("== 首次連線：模擬收到兩筆事件後斷線")
    with_break = stream()
    first = list(islice(with_break, 2))
    with_break.close()
    print("".join(first), end="")
    # 樣本格式固定：每個 reading frame 第一行都是整數 id。
    # 真實瀏覽器由 EventSource 管理最後收到的 ID，不需要手動解析。
    last_received_id = int(first[-1].splitlines()[0].removeprefix("id: "))
    print(f"== 斷線後重連，Last-Event-ID: {last_received_id}")
    print("".join(stream(last_event_id=last_received_id)), end="")
