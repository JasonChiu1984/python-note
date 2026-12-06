"""Local, synthetic FastAPI connection lab. Run with:

    python -m uvicorn python_frontend_dataflow_connection_lab:app --host 127.0.0.1 --port 8000

This lab requires fastapi and uvicorn; WebSocket needs a supported ASGI backend
such as websockets (installed with uvicorn[standard]). No production auth or replay.
"""
import asyncio
import json

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, StreamingResponse

app = FastAPI()

DEMO_PAGE = """<!doctype html>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>資料流連接實驗</title>
<style>pre { white-space: pre-wrap; overflow-wrap: anywhere; }</style>
<h1>離線合成資料：Fetch、SSE、WebSocket</h1>
<button id="fetch">讀快照</button>
<button id="sse">啟動 SSE</button>
<button id="ws">啟動 WebSocket</button>
<button id="stop">停止讀取</button>
<pre id="output" aria-live="polite"></pre>
<script>
const byId = id => document.getElementById(id);
let request, stream, socket;
function show(record) { byId("output").textContent = JSON.stringify(record, null, 2); }
function stop() {
  // 先撤銷所有權，再取消：先前連線晚到的事件不能更新畫面。
  const pending = request, source = stream, conn = socket;
  request = stream = socket = undefined;
  pending?.abort();
  source?.close();
  conn?.close();
}
byId("stop").onclick = stop;
byId("fetch").onclick = async () => {
  stop();
  const ctl = new AbortController();
  request = ctl;
  const timer = setTimeout(() => ctl.abort(), 2000);
  try {
    const res = await fetch("/api/snapshot", {signal: ctl.signal});
    if (!res.ok) throw new Error("HTTP " + res.status);
    const record = await res.json();
    if (request === ctl) show(record);
  } catch (e) {
    if (request === ctl) show({error: e.name, message: e.message});
  } finally {
    clearTimeout(timer);
    if (request === ctl) request = undefined;
  }
};
byId("sse").onclick = () => {
  stop();
  const source = new EventSource("/api/events");
  stream = source;
  source.addEventListener("reading", e => {
    if (stream !== source) return;
    show(JSON.parse(e.data));
    if (e.lastEventId === "3") {
      stream = undefined;
      source.close();
    }
  });
  source.onerror = () => {
    if (stream !== source) return;
    show({error: "SSE disconnected"});
    stop();
  };
};
byId("ws").onclick = () => {
  stop();
  const url = new URL("/api/ws", location.href);
  url.protocol = location.protocol === "https:" ? "wss:" : "ws:";
  const conn = new WebSocket(url);
  socket = conn;
  conn.onopen = () => { if (socket === conn) conn.send("snapshot"); };
  conn.onmessage = e => {
    if (socket !== conn) return;
    show(JSON.parse(e.data));
    socket = undefined;
    conn.close();
  };
  conn.onerror = () => {
    if (socket === conn) show({error:"WebSocket error"});
  };
  conn.onclose = () => {
    if (socket === conn) socket = undefined;
  };
};
addEventListener("pagehide", stop);
</script>"""


def envelope(seq, transport):
    return {"schema_version": 1, "seq": seq, "transport": transport,
            "sensor_id": "T10", "value_c": 24.0 + seq / 10, "quality": "good"}


@app.get("/", response_class=HTMLResponse)
def page():
    return DEMO_PAGE


@app.get("/api/snapshot")
def snapshot():
    return envelope(0, "fetch")


@app.get("/api/events")
async def events():
    async def generate():
        for seq in range(1, 4):
            payload = json.dumps(envelope(seq, "sse"), ensure_ascii=False)
            yield f"id: {seq}\nevent: reading\ndata: {payload}\n\n"
            await asyncio.sleep(0.15)

    return StreamingResponse(generate(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache"})


@app.websocket("/api/ws")
async def socket(ws: WebSocket):
    # Fixed allowlist for this loopback demonstration. Not an auth mechanism.
    if ws.headers.get("origin") not in ("http://127.0.0.1:8000", "http://localhost:8000"):
        await ws.close(code=1008)
        return
    await ws.accept()
    try:
        command = await asyncio.wait_for(ws.receive_text(), timeout=3)
        if command != "snapshot":
            await ws.close(code=1008)
            return
        await ws.send_json(envelope(1, "websocket"))
        await ws.close()
    except asyncio.TimeoutError:
        await ws.close(code=1008)
    except WebSocketDisconnect:
        pass
