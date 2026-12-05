from pathlib import Path
import subprocess
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]


class CourseExampleTests(unittest.TestCase):
    def test_checked_in_code_listings_are_current(self) -> None:
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts/build_course_examples.py"), "--check"],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_pandas_input_contract_is_not_generated(self) -> None:
        html = (ROOT / "python_pandas_engineering_tutorial.html").read_text(encoding="utf-8")
        marker = html.index("<!-- example-source: pandas_etl_report -->")
        self.assertLess(html.index("此專案一筆資料代表一張訂單"), marker)
        self.assertLess(html.index("同名欄位直接拒絕"), marker)

    def test_cython_demo_precedes_boundary_check(self) -> None:
        html = (ROOT / "python_packaging_release_engineering_tutorial.html").read_text(encoding="utf-8")
        listing = html.split("<!-- example-source: cython_so_example -->", 1)[1].split(
            "<!-- /example-source -->", 1,
        )[0]
        self.assertLess(listing.index("<code>demo.py</code>"), listing.index("<code>check_boundaries.py</code>"))
