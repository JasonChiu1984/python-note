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


def test_pump_curve_axis_title_has_room_below_ticks_and_above_viewbox_edge():
    page = (ROOT / "python_water_pump_calculation_tutorial.html").read_text(
        encoding="utf-8"
    )
    section = page.split('<section id="curves">', 1)[1].split("</section>", 1)[0]
    plot = ET.fromstring("<svg" + section.split("<svg", 1)[1].split("</svg>", 1)[0] + "</svg>")
    _, y, _, height = map(float, plot.get("viewBox").split())
    labels = plot.findall("./text")
    title = next(label for label in labels if label.text == "Q [m³/h]")
    baseline = float(title.get("y"))
    font_size = float(title.get("font-size"))
    last_tick_baseline = max(float(label.get("y")) for label in labels if label.text.isdecimal())
    assert baseline - last_tick_baseline >= font_size * 1.5
    assert y + height - baseline >= font_size * 0.5
