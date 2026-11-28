from pathlib import Path
import runpy

import pytest

EXAMPLE = Path(__file__).resolve().parents[1] / "extensions/python_docker_cli_reference/example.py"


@pytest.mark.parametrize("check", [None, {}, {"Test": []}, {"Test": ["NONE"]}])
def test_no_active_probe_is_reported(check):
    fixture = runpy.run_path(str(EXAMPLE))
    fixture["INSPECT"][0]["Config"]["Healthcheck"] = check
    assert "沒有 HEALTHCHECK" in dict(fixture["findings"]())["bms-gateway"]


@pytest.mark.parametrize("test", [["CMD", "python", "-m", "health"], ["CMD-SHELL", "true"]])
def test_valid_probe_configuration_is_not_missing(test):
    fixture = runpy.run_path(str(EXAMPLE))
    fixture["INSPECT"][0]["Config"]["Healthcheck"] = {"Test": test}
    assert "沒有 HEALTHCHECK" not in dict(fixture["findings"]())["bms-gateway"]
