import ast
from pathlib import Path
import shutil
import subprocess

import pytest


def test_only_the_current_connection_can_update_the_demo():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is needed for the browser-script unit test")
    p = Path(__file__).resolve().parents[1] / "python_frontend_dataflow_connection_lab.py"
    tree = ast.parse(p.read_text(encoding="utf-8"))
    [page] = [ast.literal_eval(t.value) for t in tree.body if isinstance(t, ast.Assign)
              and any(isinstance(n, ast.Name) and n.id == "DEMO_PAGE" for n in t.targets)]
    script = page.split("<script>", 1)[1].split("</script>", 1)[0]
    harness = r"""
const assert = require('node:assert/strict');
const vm = require('node:vm');
const ids = Object.fromEntries(['fetch','sse','ws','stop','output'].map(k => [k, {}]));
const reads=[], events=[], sockets=[];
class Source {
  constructor() { events.push(this); }
  addEventListener(_, receive) { this.receive = receive; }
  close() { this.closed = true; }
}
class Socket {
  constructor() { sockets.push(this); }
  send(command) { this.command = command; }
  close() { this.closed = true; }
}
vm.runInNewContext(require('node:fs').readFileSync(0,'utf8'),{
  document:{getElementById:k => ids[k]}, location:new URL('http://127.0.0.1:8000/'),
  EventSource:Source, WebSocket:Socket, URL, AbortController, setTimeout, clearTimeout,
  addEventListener:()=>{}, fetch:(_, opts) => new Promise(resolve => reads.push({resolve,signal:opts.signal}))
});
const result = transport => ({ok:true,json:async()=>({transport})});
const out = () => JSON.parse(ids.output.textContent);
(async()=>{
  const first=ids.fetch.onclick();
  const second=ids.fetch.onclick();
  reads[1].resolve(result('new fetch')); await second;
  reads[0].resolve(result('old fetch')); await first;
  assert.equal(out().transport,'new fetch');
  assert(reads[0].signal.aborted);

  const late=ids.fetch.onclick();
  ids.sse.onclick();
  events[0].receive({data:'{"transport":"sse"}',lastEventId:'3'});
  reads[2].resolve(result('late fetch')); await late;
  assert.equal(out().transport,'sse');
  assert(events[0].closed);

  ids.ws.onclick(); ids.sse.onclick();
  sockets[0].onerror?.();
  assert(!out().error);
  events[1].receive({data:'{"transport":"current sse"}',lastEventId:'1'});
  events[0].onerror?.();
  assert.equal(out().transport,'current sse');
  assert(!events[1].closed);

  const stopped=ids.fetch.onclick();
  assert(events[1].closed);
  ids.stop.onclick();
  reads[3].resolve(result('stopped')); await stopped;
  assert(reads[3].signal.aborted);
  assert.equal(out().transport,'current sse');

  ids.ws.onclick();
  sockets[1].onopen();
  assert.equal(sockets[1].command,'snapshot');
  sockets[1].onmessage({data:'{"transport":"websocket"}'});
  assert.equal(out().transport,'websocket');
  assert(sockets[1].closed);
})().catch(e=>{console.error(e);process.exitCode=1});
"""
    result = subprocess.run([node, "-e", harness], text=True, input=script,
                            capture_output=True, timeout=10)
    assert result.returncode == 0, result.stderr
