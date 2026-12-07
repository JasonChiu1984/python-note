"""Keep the published pump example's savings distinct from its input power."""
import json
from pathlib import Path
import runpy

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "extensions/python_water_pump_calculation_tutorial"


def test_open_loop_case_matches_model_and_is_not_claimed_as_field_data():
    lab = runpy.run_path(str(FOLDER / "example.py"))
    static = 8.0
    k = (30.0 - static) / 150.0**2
    q0, h0 = lab["operating_point"](1.0, static, k)
    n = lab["speed_for_flow"](0.60 * q0, static, k)
    q, h = lab["operating_point"](n, static, k)
    p0 = lab["electric_kw"](q0, h0)
    model = lab["electric_kw"](q, h) / p0
    cube = 0.60**3
    case = json.loads((FOLDER / "meta.json").read_text(encoding="utf-8"))["case"]
    published = (ROOT / "python_water_pump_calculation_tutorial.html").read_text(encoding="utf-8")
    terms = [f"{cube:.1%}", f"{model:.1%}", f"{1-cube:.1%}", f"{1-model:.1%}",
             f"{(model-cube)*100:.1f} 個百分點", "並非現場實測"]
    for text in terms:
        assert text in " ".join(case["paragraphs"])
        assert text in published
