"""Offline regressions for the three corrected tutorial examples."""
import math
import runpy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / 'extensions'


def load(lesson):
    return runpy.run_path(str(ROOT / lesson / 'example.py'))


def test_residual_streak_does_not_bridge_missing_days():
    f = load('python_regression_analysis_tutorial')['first_alarm']
    assert f([(26, 1), (27, 1), (28, 1)], .3) == 28
    assert f([(26, 1), (28, 1), (29, 1)], .3) is None
    assert f([(26, 1), (28, 1), (29, 1), (30, 1)], .3) == 30
    for invalid in (None, float('inf'), float('nan'), .3):
        assert f([(26, 1), (27, invalid), (28, 1), (29, 1)], .3) is None


def test_cdd_report_exposes_extrapolation_and_period(capsys):
    lesson = 'python_iso50001_energy_reporting_tutorial'
    p = ROOT / lesson / 'example.py'
    m = runpy.run_path(str(p), run_name='__main__')
    out = capsys.readouterr().out
    assert [int(line.split()[0]) for line in out.splitlines()
            if line.endswith('｜CDD 外推')] == [7, 8]
    for token in ('158,438', '64,355', '222,793', '28.9%', '上線前模型差 1,086', '上線後 221,707'):
        assert token in out
    slope, intercept, *_ = m['fit']()
    deltas = [intercept + slope*x-y for x,y in zip(m['REPORT_CDD'], m['REPORT_KWH'], strict=True)]
    assert math.isclose(math.fsum(deltas[:6] + deltas[8:]) +
                        math.fsum(deltas[6:8]), math.fsum(deltas), abs_tol=1e-8)


def test_empty_cooling_does_not_invent_or_rank_efficiency():
    import pytest
    np = pytest.importorskip('numpy')
    m = load('python_numpy_engineering_tutorial')
    kw = np.array([[150, 0, 150], [120, np.inf, 100]], dtype=float)
    rt = np.array([[200, 0, 0], [200, 0, -1]], dtype=float)
    valid = m['valid_samples'](kw, rt, np.full_like(rt, 4))
    with np.errstate(divide='raise', invalid='raise'):
        np.testing.assert_allclose(m['weighted_efficiency'](kw, rt, valid, axis=0), [.675, np.nan, np.nan])
        assert np.isnan(m['weighted_efficiency'](kw, rt, np.zeros_like(valid)))
