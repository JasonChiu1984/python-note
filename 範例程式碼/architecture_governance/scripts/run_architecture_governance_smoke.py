from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path
import sys

from architecture_governance.policy import GovernanceError, render_report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the architecture governance gate.")
    parser.add_argument(
        "--as-of",
        type=date.fromisoformat,
        default=None,
        help="Date used for sunset checks (YYYY-MM-DD); defaults to today.",
    )
    options = parser.parse_args(argv)
    base_dir = Path(__file__).resolve().parents[1]
    report_path = base_dir / "architecture_governance_report.json"
    try:
        render_report(base_dir, report_path, as_of=options.as_of)
    except GovernanceError as exc:
        print(f"architecture governance failed: {exc}", file=sys.stderr)
        return 1
    print("architecture governance smoke passed: adr + ownership + import rules + deprecation + report")
    print(report_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
