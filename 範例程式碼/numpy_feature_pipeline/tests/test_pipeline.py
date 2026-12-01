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


def test_finite_float32_inputs_produce_finite_standard_json(tmp_path):
    csv_path = tmp_path / "extremes.csv"
    csv_path.write_text(
        "temperature,humidity,pressure\n3e38,-1e20,1012\n3e38,1e20,1012\n",
        encoding="utf-8",
    )

    def reject_constant(token):
        raise ValueError(f"non-JSON number: {token}")

    result = write_feature_outputs(csv_path, tmp_path / "out")
    stats = json.loads(result.stats_path.read_text(encoding="utf-8"), parse_constant=reject_constant)
    matrix = np.load(result.matrix_path, allow_pickle=False)
    assert matrix.dtype == np.float32
    np.testing.assert_allclose(stats["mean"], [float(matrix[0, 0]), 0, 1012], rtol=1e-12)
    np.testing.assert_allclose(stats["std"], [0, float(matrix[1, 1]), 0], rtol=1e-12)


def test_nonfinite_summary_fails_before_writing_outputs(tmp_path, monkeypatch):
    csv_path = tmp_path / "features.csv"
    csv_path.write_text("temperature,humidity,pressure\n21,63,1012\n", encoding="utf-8")
    monkeypatch.setattr("numpy_feature_pipeline.pipeline.summarize_matrix", lambda _: {"mean": [float("inf")]})
    destination = tmp_path / "out"
    with pytest.raises(ValueError):
        write_feature_outputs(csv_path, destination)
    assert not destination.exists()


@pytest.mark.parametrize(
    ("contents", "message"),
    [
        ("temperature,temperature,humidity,pressure\n21,35,50,1000\n", "duplicate CSV headers"),
        ("temperature,humidity,pressure\n21,50,1000,extra\n", "field count.*data record 1"),
        ("temperature,humidity,pressure,batch\n21,50,1000\n", "field count.*data record 1"),
        (
            'temperature,humidity,pressure,batch\n21,50,1000,"line 1\nline 2"\n\n22,51,1001,b,extra\n',
            "field count.*data record 2",
        ),
    ],
)
def test_rejects_ambiguous_or_ragged_csv_without_creating_outputs(tmp_path, contents, message):
    csv_path = tmp_path / "features.csv"
    csv_path.write_text(contents, encoding="utf-8")
    destination = tmp_path / "out"
    with pytest.raises(ValueError, match=message):
        write_feature_outputs(csv_path, destination)
    assert not destination.exists()


def test_declared_metadata_and_header_order_do_not_change_feature_order(tmp_path):
    csv_path = tmp_path / "features.csv"
    csv_path.write_text(
        'batch,pressure,temperature,humidity\n"batch,a",1000,21,50\n\n,1001,22,51\n',
        encoding="utf-8",
    )
    matrix = build_feature_matrix(csv_path)
    assert matrix.dtype == np.float32
    np.testing.assert_array_equal(matrix, [[21, 50, 1000], [22, 51, 1001]])
