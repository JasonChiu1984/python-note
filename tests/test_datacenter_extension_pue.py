"""Keep the teaching diagram, downloadable example and rendered output aligned."""
from html import escape
from pathlib import Path
import subprocess
import sys
import unittest
from xml.etree import ElementTree


ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "python_datacenter_efficiency_tutorial.html"
EXT = ROOT / "extensions" / PAGE.stem


class TestDatacenterExtensionPUE(unittest.TestCase):
    def test_svg_caption_and_sample_use_the_same_pue_terms(self):
        page = PAGE.read_text(encoding="utf-8")
        section = page.split('id="extension">', 1)[1].split("<!-- extension:end -->", 1)[0]
        svg = (EXT / "diagram-pue-compare-flow.svg").read_text(encoding="utf-8")
        labels = " ".join(ElementTree.fromstring(svg).itertext())
        example = EXT / "example.py"
        out = subprocess.check_output([sys.executable, "-I", str(example)],
                                      encoding="utf-8", timeout=10).rstrip()
        self.assertIn(svg.strip(), section)
        self.assertIn("同窗能量完整才報", labels)
        self.assertIn("指定期間 iPUE", labels)
        self.assertIn("瞬時功率比，非 PUE", labels)
        self.assertIn("瞬時功率比 1.60（非 PUE）", section)
        self.assertIn('href="extensions/python_datacenter_efficiency_tutorial/example.py"', section)
        self.assertIn(escape(example.read_text(encoding="utf-8")), section)
        self.assertIn("<pre><code>" + escape(out) + "</code></pre>", section)
        self.assertIn("瞬時功率比 = 1.60（非 PUE）", out)
        self.assertIn("算術平均 1.4099，年度 PUE 1.4111", out)
        for text in (section, labels, out):
            self.assertNotIn("瞬時 PUE", text)
            self.assertNotIn("各月 PUE", text)
