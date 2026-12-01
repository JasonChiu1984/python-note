from __future__ import annotations

import json

import numpy as np
import pytest

from numpy_feature_pipeline.pipeline import build_feature_matrix, write_feature_outputs


def test_build_feature_matrix_shape_and_dtype(tmp_path):
    csv_path = tmp_path / "features.csv"
    csv_path.write_text("temperature,humidity,pressure\n21.5,63.0,1012.2\n", encoding="utf-8")

    matrix = build_feature_matrix(csv_path)

    assert matrix.shape == (1, 3)
    assert matrix.dtype == np.float32


def test_invalid_numeric_value_fails_fast(tmp_path):
    csv_path = tmp_path / "features.csv"
    csv_path.write_text("temperature,humidity,pressure\nbad,63.0,1012.2\n", encoding="utf-8")

    with pytest.raises(ValueError, match="invalid numeric value"):
        build_feature_matrix(csv_path)


def test_write_feature_outputs(tmp_path):
    csv_path = tmp_path / "features.csv"
    csv_path.write_text(
        "temperature,humidity,pressure\n21.5,63.0,1012.2\n22.1,61.5,1011.8\n",
        encoding="utf-8",
    )

    result = write_feature_outputs(csv_path, tmp_path / "out")
    stats = json.loads(result.stats_path.read_text(encoding="utf-8"))

    assert result.matrix_path.exists()
    assert stats["shape"] == [2, 3]
    assert stats["columns"] == ["temperature", "humidity", "pressure"]


@pytest.mark.parametrize("text", ["nan", "inf", "-inf"])
def test_non_finite_text_reports_row(tmp_path, text):
    csv_path = tmp_path / "features.csv"
    csv_path.write_text(
        f"temperature,humidity,pressure\n21.5,63.0,1012.2\n22.1,{text},1011.8\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="non-finite value at row 3"):
        build_feature_matrix(csv_path)


def test_header_only_csv_is_rejected(tmp_path):
    csv_path = tmp_path / "features.csv"
    csv_path.write_text("temperature,humidity,pressure\n", encoding="utf-8")

    with pytest.raises(ValueError, match="no data rows"):
        build_feature_matrix(csv_path)


def test_stats_json_has_no_float32_noise(tmp_path):
    csv_path = tmp_path / "features.csv"
    csv_path.write_text(
        "temperature,humidity,pressure\n"
        "21.5,63.0,1012.2\n22.1,61.5,1011.8\n20.8,64.2,1013.1\n23.0,60.1,1010.9\n",
        encoding="utf-8",
    )

    result = write_feature_outputs(csv_path, tmp_path / "out")
    stats = json.loads(result.stats_path.read_text(encoding="utf-8"))

    assert stats["dtype"] == "float32"
    assert stats["mean"] == [21.85, 62.2, 1012.0]
    assert stats["std"] == [0.8078, 1.5443, 0.7906]
