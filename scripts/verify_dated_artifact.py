from __future__ import annotations

import argparse
from datetime import datetime
import hashlib
from pathlib import Path
import re


ARTIFACTS = {
    "review": (
        r"Python教程資深工程審查報告\.md", "REVIEW_REPORT_COMPLETE",
        ("Overview", "Architecture", "Setup", "Configuration", "Example",
         "Verification", "Troubleshooting", "Best Practices", "官方來源與時效邊界", "步驟門檻與完整性標記"),
    ),
    "update": (
        r"Python教程v[0-9]+\.[0-9]+\.[0-9]+更新紀錄\.md", "UPDATE_RECORD_COMPLETE",
        ("結論", "實際變更", "驗證結果", "歷史審查缺件", "未完成項目", "步驟交接"),
    ),
}


def verify(path: Path, kind: str) -> str:
    name_pattern, marker, required = ARTIFACTS[kind]
    match = re.match(r"^(\d{4}-\d{2}-\d{2})_(\d{6})_(.+\.md)$", path.name)
    if not match or not re.fullmatch(name_pattern, match[3]) or path.parent.name != match[1]:
        raise ValueError("filename and date folder must identify the artifact")
    instant = datetime.strptime(f"{match[1]} {match[2]}", "%Y-%m-%d %H%M%S")
    timestamp = instant.strftime("%Y-%m-%d %H:%M:%S CST (UTC+0800)")
    source = path.read_bytes()
    text = source.decode("utf-8")
    lines = text.splitlines()
    eof = f"<!-- {marker} -->"
    if not lines or lines[-1] != eof or lines.count(eof) != 1 or not text.endswith("\n"):
        raise ValueError("missing or invalid EOF marker")
    headings = [line for line in lines if line.startswith("## ")]
    prefixes = [f"## {number}、{title}" for number, title in zip("一二三四五六七八九十", required)]
    if len(headings) != len(prefixes) or any(
        title != prefix and not title.startswith(f"{prefix}：") for title, prefix in zip(headings, prefixes)
    ):
        raise ValueError("required sections are missing, duplicated, or out of order")
    if not any(line.startswith("# ") for line in lines[:1]) or any(line.rstrip() != line for line in lines):
        raise ValueError("missing title or trailing whitespace")
    if sum(line.endswith(timestamp) for line in lines) != 1:
        raise ValueError("timestamp must appear once and match the filename")
    siblings = [
        file for file in path.parent.glob("*.md")
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}_\d{6}_" + name_pattern, file.name)
    ]
    if siblings != [path]:
        raise ValueError("expected exactly one matching dated artifact")
    if any(path.parent.glob("*.tmp")):
        raise ValueError("temporary artifact remains")
    return hashlib.sha256(source).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify a dated tutorial review or update record.")
    parser.add_argument("kind", choices=ARTIFACTS)
    parser.add_argument("path", type=Path)
    args = parser.parse_args()
    try:
        digest = verify(args.path, args.kind)
    except (OSError, ValueError) as error:
        parser.exit(1, f"artifact verification failed: {error}\n")
    print(f"{digest}  {args.path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
