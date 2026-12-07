from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
DIAGRAM = (
    ROOT
    / "extensions/python_water_pump_calculation_tutorial/diagram-speed-search-flow.svg"
)


def test_speed_search_diagram_states_flow_and_watt_to_kw_conversions():
    svg = ET.parse(DIAGRAM).getroot()
    labels = [t.text for t in svg.findall(".//{http://www.w3.org/2000/svg}text")]
    equation = next(t for t in labels if t and t.startswith("n ＝ hi；"))
    assert "Pₑ [kW]" in equation
    assert "(Q ÷ 3600)" in equation  # m³/h to m³/s
    assert "(1000·η)" in equation  # W to kW, and combined efficiency
    assert any(t and t.startswith("Q 用 m³/h；") for t in labels)
    page = (ROOT / "python_water_pump_calculation_tutorial.html").read_text(
        encoding="utf-8"
    )
    assert DIAGRAM.read_text(encoding="utf-8").strip() in page
