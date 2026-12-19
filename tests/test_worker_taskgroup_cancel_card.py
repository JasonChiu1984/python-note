"""Check the Python 3.15 worker lab's copyable TaskGroup example."""
import ast
import re
import subprocess
import sys
import unittest
from pathlib import Path


class WorkerTaskGroupCardTest(unittest.TestCase):
    def setUp(self):
        page = Path(__file__).resolve().parents[1] / "python_3_15_worker.html"
        entry = page.read_text(encoding="utf-8").split(
            "id: 'test_taskgroup_cancel_zero_orphans',", 1
        )[1]
        match = re.search(r"\bcode: `([^`]+)`", entry)
        self.assertIsNotNone(match)
        self.code = match[1]

    def test_card_is_standalone_python(self):
        tree = ast.parse(self.code)
        self.assertIn("asyncio", [name.name for node in tree.body
                                if isinstance(node, ast.Import) for name in node.names])
        self.assertIn("asyncio.run(main())", self.code)
        self.assertNotIn("run_worker(", self.code)

    @unittest.skipIf(sys.version_info < (3, 15), "requires TaskGroup.cancel()")
    def test_four_workers_cancel_and_clean_up(self):
        subprocess.run([sys.executable, "-I", "-c", self.code],
                       check=True, timeout=10, capture_output=True)
