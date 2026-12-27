"""Extension build contract: stale and unavailable inputs must fail without writes."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def run(root, *args, env=None):
    return subprocess.run([sys.executable, str(root / "scripts" / "build_extensions.py"), *args],
                          capture_output=True, text=True, cwd=root, timeout=900, env=env)


def test_extension_sections_are_current():
    proc = run(ROOT, "--check")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "checked 84 examples; 168 runs; 92 diagram(s)" in proc.stdout



def test_alarm_example_reports_failure_to_command_line(tmp_path):
    source = ROOT / "extensions" / "python_testing_engineering_tutorial" / "example.py"
    passing = subprocess.run([sys.executable, str(source)], cwd=tmp_path,
                             capture_output=True, text=True, timeout=5)
    assert passing.returncode == 0, passing.stdout + passing.stderr
    original = source.read_text(encoding="utf-8")
    condition = "if v <= self.limit:"
    assert original.count(condition) == 1
    mutant = tmp_path / "mutated_example.py"
    mutant.write_text(original.replace(condition, "if v < self.limit:"), encoding="utf-8")
    failing = subprocess.run([sys.executable, str(mutant)], cwd=tmp_path,
                             capture_output=True, text=True, timeout=5)
    assert failing.returncode == 1, failing.stdout + failing.stderr
    assert "test_exactly_at_limit_is_normal → FAIL" in failing.stdout


def fixture(tmp_path):
    (tmp_path / "scripts").mkdir()
    shutil.copyfile(ROOT / "scripts" / "build_extensions.py", tmp_path / "scripts" / "build_extensions.py")
    kit = tmp_path / "python-313-learning-kit"
    kit.mkdir()
    page = kit / "p.html"
    page.write_text("<html><body><main></main></body></html>")
    folder = tmp_path / "extensions" / "python-313-learning-kit__p"
    folder.mkdir(parents=True)
    meta = folder / "meta.json"
    meta.write_text(json.dumps({"example_title": "Synthetic"}))
    (folder / "example.py").write_text("print('test output')\n")
    return page, kit / "extension-example.py", meta


def test_check_does_not_write_stale_kit(tmp_path):
    page, local, _ = fixture(tmp_path)
    built = run(tmp_path)
    assert built.returncode == 0, built.stderr
    local.write_text("stale copy")
    before = page.read_bytes(), local.read_bytes()
    out = run(tmp_path, "--check")
    assert out.returncode != 0 and "extension-example.py" in out.stdout
    assert before == (page.read_bytes(), local.read_bytes())


def test_required_interpreter_and_package_cannot_be_skipped(tmp_path):
    page, local, meta = fixture(tmp_path)
    before = page.read_bytes()
    meta.write_text(json.dumps({"example_title": "Synthetic", "min_python": [3, 99]}))
    env = dict(os.environ)
    env.pop("EXT_PYTHON_399", None)
    out = run(tmp_path, "--check", env=env)
    assert out.returncode != 0 and "EXT_PYTHON_399" in out.stderr
    meta.write_text(json.dumps({"example_title": "Synthetic", "requires": ["_nonexistent_extension_fixture_"]}))
    out = run(tmp_path, "--check")
    assert out.returncode != 0 and "_nonexistent_extension_fixture_" in out.stderr
    assert page.read_bytes() == before and not local.exists()


def test_retired_extension_is_not_run_or_regenerated(tmp_path):
    page, local, meta = fixture(tmp_path)
    meta.write_text(json.dumps({"publish": False, "min_python": [3, 99]}))
    before = page.read_bytes()
    for args in ((), ("--check", "python-313-learning-kit__p")):
        out = run(tmp_path, *args)
        assert out.returncode == 0, out.stderr
        assert "0 examples" in out.stdout
        assert page.read_bytes() == before and not local.exists()
    page.write_text("<!-- extension:start -->obsolete<!-- extension:end -->")
    blocked = run(tmp_path, "--check")
    assert blocked.returncode != 0 and "retired extension block" in blocked.stderr


def test_publish_flag_must_be_explicit_boolean(tmp_path):
    page, local, meta = fixture(tmp_path)
    meta.write_text(json.dumps({"publish": "false"}))
    before = page.read_bytes()
    out = run(tmp_path, "--check")
    assert out.returncode != 0 and "publish must be a boolean" in out.stderr
    assert page.read_bytes() == before and not local.exists()


GOOD_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 40" role="img" '
    'aria-labelledby="dg-t-title dg-t-desc"><title id="dg-t-title">T</title><desc id="dg-t-desc">D</desc>'
    '<rect x="1" y="1" width="98" height="38" fill="none" stroke="currentColor"/></svg>'
)


def with_diagram(tmp_path, svg):
    page, _, meta = fixture(tmp_path)
    (meta.parent / "diagram-a.svg").write_text(svg, encoding="utf-8")
    meta.write_text(json.dumps({"example_title": "Synthetic", "diagrams": [
        {"kind": "flow", "title": "Flow", "file": "diagram-a.svg", "caption": "cap"}]}))
    return page


def test_diagram_is_inlined_between_markers(tmp_path):
    page = with_diagram(tmp_path, GOOD_SVG)
    built = run(tmp_path)
    assert built.returncode == 0, built.stderr
    assert "1 diagram(s)" in built.stdout
    html = page.read_text(encoding="utf-8")
    start, end = html.index("<!-- diagram:start -->"), html.index("<!-- diagram:end -->")
    assert start < html.index('<svg xmlns="http://www.w3.org/2000/svg"') < end
    assert 'data-kind="flow"' in html and "<figcaption>" in html
    assert run(tmp_path, "--check").returncode == 0


def test_unsafe_or_inaccessible_svg_fails_without_writes(tmp_path):
    bad_variants = [
        GOOD_SVG.replace('<desc id="dg-t-desc">D</desc>', "").replace(" dg-t-desc", ""),
        GOOD_SVG.replace("<rect", '<script>alert(1)</script><rect'),
        GOOD_SVG.replace('viewBox="0 0 100 40"', 'viewBox="0 0 100 40" width="100"'),
        GOOD_SVG.replace("<rect", '<image href="https://example.com/x.png"/><rect'),
        GOOD_SVG.replace('id="dg-t-title"', 'id="title"').replace("dg-t-title ", "title "),
    ]
    for n, svg in enumerate(bad_variants):
        root = tmp_path / str(n)
        root.mkdir()
        page = with_diagram(root, svg)
        before = page.read_bytes()
        out = run(root)
        assert out.returncode != 0, (n, out.stdout)
        assert page.read_bytes() == before


def test_interactive_lab_extensions_remain_retired():
    # Scope the retirement to the eight lab-card destinations on the homepage.
    names = (
        "python_3_15_syntax_parallel_lab",
        "python_3_15_beautifulsoup_re",
        "python_3_15_oop_interactive_lab",
        "python_3_15_pandas_getting_started",
        "cpython",
        "python_3_15_worker",
        "fastapi_api",
        "python_3_15_Memory",
    )
    for name in names:
        meta = json.loads((ROOT / "extensions" / name / "meta.json").read_text())
        page = (ROOT / f"{name}.html").read_text()
        assert meta["publish"] is False, name
        assert 'id="extension"' not in page, name
        assert "<!-- extension:start -->" not in page, name
        assert "<!-- extension:end -->" not in page, name


def test_modbus_budget_uses_three_links_and_no_trailing_ifg():
    from math import isclose
    from runpy import run_path
    from xml.etree import ElementTree

    folder = ROOT / "extensions" / "python_industrial_ethernet_speed_tutorial"
    budget = run_path(str(folder / "example.py"))
    assert budget["frame_bytes"](5) == 70
    assert budget["frame_bytes"](22) == 87
    assert budget["serialization_us"](70, 100) == 6.24
    for speed, expected in [(100, (41.52, 20, 4061.52)), (1000, (4.152, 4, 4008.152))]:
        assert all(isclose(a, b) for a, b in zip(budget["transaction_us"](10, speed), expected))
    svg = ElementTree.parse(folder / "diagram-modbus-sequence.svg")
    ns = {"s": "http://www.w3.org/2000/svg"}
    lines = svg.findall(".//s:g[@marker-end]/s:line", ns)
    assert [(n.get("x1"), n.get("x2")) for n in lines] == [
        ("95", "290"), ("290", "480"), ("480", "665"),
        ("665", "480"), ("480", "290"), ("290", "95"),
    ]


def test_flowmeter_conversion_rejects_invalid_signal_and_span():
    import runpy

    m = runpy.run_path(str(ROOT / "extensions/python_flowmeter_calculation_tutorial/example.py"))
    for name in ("ma_to_flow_linear", "ma_to_flow_dp"):
        convert = m[name]
        for ma in (float("nan"), float("inf"), -float("inf")):
            try:
                convert(ma, 100)
            except ValueError:
                pass
            else:
                raise AssertionError(f"{name}: accepted invalid current {ma}")
        for span in (float("nan"), float("inf"), -float("inf"), 0, -100):
            try:
                convert(12, span)
            except ValueError:
                pass
            else:
                raise AssertionError(f"{name}: accepted invalid span {span}")
    assert m["ma_to_flow_linear"](4, 100) == 0
    assert m["ma_to_flow_linear"](8, 100) == 25
    assert m["ma_to_flow_dp"](4.04, 100) == 0
    assert m["ma_to_flow_dp"](8, 100) == 50


def test_chiller_cube_law_diagram_does_not_imply_a_power_limit():
    from xml.etree import ElementTree

    source = ROOT / "extensions/python_chiller_efficiency_tutorial"
    figure = ElementTree.parse(source / "diagram-boundary-architecture.svg")
    ns = {"svg": "http://www.w3.org/2000/svg"}
    labels = [node.text or "" for node in figure.findall(".//svg:text", ns)]
    pump_label = next(label for label in labels if "流量 70.7 L/s" in label)
    assert "冰水泵約 71.8 kW" in pump_label
    assert "≤" not in pump_label and "上限" not in pump_label


def test_retry_after_http_date_formats_and_century_boundary():
    from datetime import datetime, timezone
    from email.utils import format_datetime
    from runpy import run_path

    retry = run_path(str(ROOT / "extensions/python_restful_api_tutorial/example.py"))["retry_after_seconds"]
    now = datetime(2026, 12, 27, 7, 0, tzinfo=timezone.utc)
    later = now.replace(second=37)
    far = now.replace(year=2069)
    limit = now.replace(year=2076)
    rfc850 = "%A, %d-%b-%y %H:%M:%S GMT"
    assert retry(format_datetime(later, usegmt=True), now, 2) == 37
    assert retry(later.strftime(rfc850), now, 2) == 37
    assert retry("Sun Dec 27 07:00:37 2026", now, 2) == 37
    assert retry("Sun Nov  6 08:49:37 1994", now, 2) == 0
    assert retry(far.strftime(rfc850), now, 2) == (far - now).total_seconds()
    assert retry(limit.strftime(rfc850), now, 2) == (limit - now).total_seconds()
    assert retry(limit.replace(second=1).strftime(rfc850), now, 2) == 0
    assert retry("Sun, 27 Dec 2026 07:00:37", now, 2) == 2
    for value, expected in [(None, 2), ("0", 0), ("120", 120), ("2.5", 2), ("１２", 2)]:
        assert retry(value, now, 2) == expected


def test_retry_after_legacy_date_over_budget_does_not_retry():
    from datetime import datetime, timezone
    from email.message import Message
    from io import BytesIO
    from runpy import run_path
    from unittest.mock import patch
    from urllib.error import HTTPError
    import urllib.request

    request = run_path(str(ROOT / "extensions/python_restful_api_tutorial/example.py"))["request"]
    now = datetime(2026, 12, 27, 7, 0, tzinfo=timezone.utc)

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return now

    for value in ("Sun Dec 27 07:00:37 2026", "Friday, 27-Dec-69 07:00:00 GMT"):
        for status in (429, 503):
            headers = Message()
            headers["Retry-After"] = value
            waits = []
            with patch.dict(request.__globals__, {"datetime": Clock}), \
                    patch.object(urllib.request, "build_opener") as build:
                opener = build.return_value
                opener.open.side_effect = [
                    HTTPError("http://example.test", status, "synthetic", headers, BytesIO(b"{}")),
                    BytesIO(b'{"ok": true}'),
                ]
                try:
                    request("GET", "http://example.test", waits=waits, max_wait=30)
                except HTTPError as exc:
                    assert exc.code == status
                else:
                    raise AssertionError("retried before Retry-After")
                assert opener.open.call_count == 1
                assert waits == []


def test_deployment_join_timeout_reports_live_worker(tmp_path):
    if os.name == "nt":
        import pytest
        pytest.skip("the example uses POSIX SIGTERM")
    source = ROOT / "extensions/python_deployment_runtime_tutorial/example.py"
    text = source.read_text(encoding="utf-8")
    # In this isolated child, hold the worker at a synthetic safe point
    # until the main thread has reported the join timeout. No real work is stopped.
    assert text.count("time.sleep(0.01)") == 1
    assert text.count("t.join(timeout=5)") == 1
    fixture = text.replace("stop = threading.Event()", "stop = threading.Event()\nfixture_release = threading.Event()")
    fixture = fixture.replace("time.sleep(0.01)", "fixture_release.wait()")
    fixture = fixture.replace("t.join(timeout=5)", "t.join(timeout=0.01)")
    fixture = fixture.replace('if __name__ == "__main__":',
                              '    print("WORKER_FINISHED", flush=True)\n\nif __name__ == "__main__":')
    # The original main block ends with the status print.
    fixture = fixture.rstrip() + "\n        fixture_release.set()\n"
    script = tmp_path / "timeout_fixture.py"
    script.write_text(fixture, encoding="utf-8")
    out = subprocess.run([sys.executable, "-u", str(script)],
                         capture_output=True, text=True, timeout=8)
    assert out.returncode == 0, out.stderr
    lines = out.stdout.splitlines()
    status = next(i for i, line in enumerate(lines) if line.startswith("結束狀態："))
    assert "worker 仍在執行" in lines[status]
    assert "未強制終止" in lines[status]
    assert status < lines.index("WORKER_FINISHED")
