"""Regression checks for the downloadable CLI and tutorial navigation."""
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "python_cli_engineering_deep_dive_lab.py"


def run_cli(directory, *args):
    return subprocess.run(
        [sys.executable, "-E", "-X", "utf8", str(CLI), *args],
        cwd=directory, capture_output=True, encoding="utf-8",
        env={key: value for key, value in os.environ.items()
             if not key.upper().startswith("CLI_DEMO_")},
        timeout=10,
    )


@pytest.mark.parametrize(
    ("args", "settings", "report"),
    [
        (("plan", "--config", "settings.json", "--limit", "40"),
         '{"site":"demo","limit":20,"limit":400}', '{"saved":true}'),
        (("apply", "--config", "settings.json", "--out", "report.json"),
         '{"site":"demo","limit":20,"limit":400}', '{"saved":true}'),
        (("report", "report.json"),
         '{}', r'{"schema_version":1,"site":"demo","limit":20,"li\u006dit":400}'),
        (("report", "report.json"),
         '{}', '{"schema_version":1,"site":"demo","limit":20,"extra":{"x":1,"x":2}}'),
    ],
)
def test_duplicate_keys_fail_before_success_or_write(tmp_path, args, settings, report):
    (tmp_path / "settings.json").write_text(settings, encoding="utf-8")
    target = tmp_path / "report.json"
    target.write_text(report, encoding="utf-8")
    before = target.read_bytes()

    result = run_cli(tmp_path, *args)
    assert result.returncode == 2
    assert result.stdout == ""
    assert "重複欄位" in result.stderr
    assert target.read_bytes() == before
    assert not list(tmp_path.glob(".cli-report-*.tmp"))


@pytest.mark.parametrize("constant", ["NaN", "Infinity", "-Infinity"])
@pytest.mark.parametrize("command", ["plan", "apply", "report"])
def test_non_json_constants_fail_before_success_or_write(tmp_path, command, constant):
    settings = tmp_path / "settings.json"
    settings.write_text('{"site":"demo","limit":' + constant + '}', encoding="utf-8")
    target = tmp_path / "report.json"
    target.write_text(
        '{"schema_version":1,"site":"demo","limit":20,"extra":[' + constant + ']}',
        encoding="utf-8",
    )
    before = target.read_bytes()
    args = ("--config", "settings.json", "--limit", "40")
    if command == "apply":
        args += ("--out", "report.json")
    elif command == "report":
        args = ("report.json",)
    result = run_cli(tmp_path, command, *args)
    assert result.returncode == 2
    assert result.stdout == ""
    assert "JSON 不接受 NaN 或 Infinity" in result.stderr
    assert target.read_bytes() == before
    assert not list(tmp_path.glob(".cli-report-*.tmp"))


def test_report_can_ignore_valid_additional_json(tmp_path):
    target = tmp_path / "report.json"
    target.write_text(
        '{"schema_version":1,"site":"demo","limit":20,"extra":["NaN",null,true,4.2]}',
        encoding="utf-8",
    )
    result = run_cli(tmp_path, "report", "report.json")
    assert result.returncode == 0
    assert result.stderr == ""
    assert json.loads(result.stdout) == {"schema_version": 1, "site": "demo", "limit": 20}


def test_valid_settings_keep_precedence_and_dry_run(tmp_path):
    (tmp_path / "settings.json").write_text(
        '{"site":"lab01","limit":20}', encoding="utf-8",
    )
    result = run_cli(
        tmp_path, "apply", "--config", "settings.json", "--limit", "40",
        "--out", "report.json", "--dry-run",
    )
    assert result.returncode == 0
    assert result.stderr == ""
    assert json.loads(result.stdout) == {
        "schema_version": 1, "site": "lab01", "limit": 40,
        "source": {"site": "file", "limit": "cli"}, "mode": "dry-run",
    }
    assert not (tmp_path / "report.json").exists()


def test_chapter_menu_follows_document_order():
    class Contents(HTMLParser):
        def __init__(self):
            super().__init__()
            self.in_nav = False
            self.anchors = []
            self.sections = []

        def handle_starttag(self, tag, attrs):
            attrs = dict(attrs)
            if tag == "nav":
                self.in_nav = attrs.get("aria-label") == "章節導覽"
            if tag == "a" and self.in_nav and attrs.get("href", "").startswith("#"):
                self.anchors.append(attrs["href"])
            if tag == "section" and attrs.get("id") not in (None, "top"):
                self.sections.append("#" + attrs["id"])

        def handle_endtag(self, tag):
            if tag == "nav":
                self.in_nav = False

    doc = Contents()
    doc.feed((ROOT / "python_cli_automation_engineering_tutorial.html").read_text(encoding="utf-8"))
    assert len(doc.sections) == len(set(doc.sections)) == 11
    assert doc.anchors == doc.sections
