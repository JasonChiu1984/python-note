from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "python_equipment_utilization_tutorial.html"
SVG = ROOT / "extensions/python_equipment_utilization_tutorial/diagram-feedback-state.svg"


def test_unknown_transition_labels_leave_room_for_fallback_font():
    svg = SVG.read_text(encoding="utf-8").strip()
    elements = ET.fromstring(svg).findall(".//{http://www.w3.org/2000/svg}text")
    for x in ("20", "640"):
        labels = {t.text: float(t.attrib["y"]) for t in elements if t.get("x") == x}
        assert labels["TTL 內無新回授"] - labels["收到 None，或"] >= 22
    assert svg in PAGE.read_text(encoding="utf-8")
