"""Exercise the tutorial's queue-shrink regression without a browser dependency."""

from pathlib import Path
import shutil
import subprocess

import pytest


def test_queue_capacity_shrink_has_bounded_gauge_and_preserves_backlog():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is required to exercise the browser JavaScript")
    page = Path(__file__).resolve().parents[1] / "python_async_concurrency_engineering_tutorial.html"
    html = page.read_text(encoding="utf-8")
    marker = 'const rateEl = document.getElementById("labRate");'
    assert html.count(marker) == 1
    start = html.rindex("(() => {", 0, html.index(marker))
    script = html[start:html.index("</script>", start)]
    harness = r"""
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const elements = new Map();
const document = {
  getElementById(id) {
    if (!elements.has(id)) elements.set(id, {
      value: '', textContent: '', innerHTML: '', events: {},
      style: {setProperty() {}},
      addEventListener(name, listener) { this.events[name] = listener; },
    });
    return elements.get(id);
  },
  querySelectorAll() { return []; },
};
const el = id => document.getElementById(id);
Object.entries({labRate:60, labWorkers:1, labQueue:40, labIo:500,
                labTimeout:600, labSlow:0}).forEach(([id, value]) => el(id).value = String(value));
vm.runInNewContext(fs.readFileSync(0, 'utf8'), {document}, {timeout:1000});
const click = id => el(id).events.click();
const svg = () => el('asyncLabSvg').innerHTML;
const diag = () => el('asyncLabDiagnosis').textContent;
const bar = () => Array.from(svg().matchAll(/<rect x="236" y="96" width="(\d+)"/g), m => Number(m[1]));
click('asyncResetBtn');
click('asyncStepBtn');
assert.match(svg(), /Bounded Queue \(38 \/ 40\)/);
assert.deepEqual(bar(), [240, 228]);
assert.equal(el('asyncReadableQueue').textContent, '38 / 40');
assert.equal(el('asyncReadableFill').value, 0.95);
el('labQueue').value = '2';
el('labQueue').events.input();
assert.match(svg(), /Bounded Queue \(38 \/ 2\)/);
assert.deepEqual(bar(), [240, 240]);
assert.equal(el('asyncReadableQueue').textContent, '38 / 2');
assert.equal(el('asyncReadableFill').value, 1);
assert.match(diag(), /38 筆，超過新上限 2/);
click('asyncStepBtn');
assert.match(svg(), /Bounded Queue \(36 \/ 2\)/);
assert.match(svg(), /背壓擋下：80</);
assert.equal(el('asyncReadableQueue').textContent, '36 / 2');
assert.match(el('asyncReadableFailures').textContent, /背壓擋下：80/);
assert.match(diag(), /36 筆，超過新上限 2/);
const set = (values) => Object.entries(values).forEach(([id, v]) => {
  el(id).value = String(v);
  el(id).events.input();
});
set({labRate:5, labWorkers:12, labQueue:2, labIo:100, labTimeout:300, labSlow:0});
click('asyncResetBtn');
assert.match(diag(), /每批到達 5 筆.*2 格.*擋下 3 筆/);
el('asyncRunBtn').events.click();
assert.equal(el('asyncReadableSuccess').textContent, '成功：20');
assert.equal(el('asyncReadableFailures').textContent, '逾時：0 ｜ 背壓擋下：30');
set({labQueue:16});
click('asyncResetBtn');
assert.match(diag(), /佇列未超載/);
set({labRate:5, labWorkers:1, labQueue:16, labIo:500, labTimeout:600});
assert.match(diag(), /佇列會累積.*最多處理 2 筆/);
set({labQueue:2, labTimeout:100});
assert.match(diag(), /擋下 3 筆.*都計為逾時/);
set({labRate:60, labWorkers:1, labQueue:40, labIo:500, labTimeout:100, labSlow:40});
click('asyncResetBtn');
for (let i = 0; i < 120; i++) click('asyncRunBtn');
assert.match(svg(), /<text x="780" y="111"[^>]+>逾時：12000<\/text>/);
assert.match(svg(), /<text x="780" y="128"[^>]+>背壓擋下：59970<\/text>/);


"""
    result = subprocess.run(
        [node, "-e", harness], input=script, text=True, capture_output=True, timeout=10,
    )
    assert result.returncode == 0, result.stderr
