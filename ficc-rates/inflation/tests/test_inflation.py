"""Unit tests for the inflation module: run `pytest ficc-rates/inflation` from the repo root."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import inflation as inf  # noqa: E402


@pytest.fixture(scope="module")
def hicp() -> pd.Series:
    return inf.load_demo_hicp()


@pytest.fixture(scope="module")
def curve(hicp: pd.Series) -> inf.InflationCurve:
    return inf.InflationCurve(base_month=hicp.index[-1], base_index=float(hicp.iloc[-1]),
                              zc=inf.ZCIS_DEFAULT, seasonality=inf.monthly_seasonality(hicp))


def test_discount_factors_strictly_decreasing():
    t = np.arange(0.5, 30.01, 0.5)
    df = inf.nominal_discount_factors(t)
    assert np.all(df > 0) and np.all(df < 1)
    assert np.all(np.diff(df) < 0)


def test_breakeven_zero_when_nominal_equals_real():
    n = np.array([-0.005, 0.0, 0.02, 0.035])
    assert np.allclose(inf.breakeven_from_bonds(n, n), 0.0, atol=1e-15)


def test_breakeven_matches_fisher_identity():
    n, r = 0.03, 0.01
    pi = inf.breakeven_from_bonds(n, r)
    assert (1 + r) * (1 + pi) == pytest.approx(1 + n)


def test_seasonality_sums_to_zero(hicp: pd.Series):
    s = inf.monthly_seasonality(hicp)
    assert len(s) == 12
    assert s.sum() == pytest.approx(0.0, abs=1e-12)
    assert s.abs().max() > 1e-4                    # HICPxT does have a seasonal pattern


def test_seasonality_vanishes_after_whole_years(curve: inf.InflationCurve):
    assert np.allclose(curve.seasonal_offset(np.array([0, 12, 24, 120])), 0.0, atol=1e-12)


def test_pillars_reprice_exactly(curve: inf.InflationCurve):
    for t, q in inf.ZCIS_DEFAULT.items():
        assert inf.zc_fair_rate(curve, t) == pytest.approx(q / 100, abs=1e-12)


@pytest.mark.parametrize("maturity", [1, 2.5, 5, 10, 30])
def test_zc_swap_zero_value_at_fair_rate(curve: inf.InflationCurve, maturity: float):
    df = float(inf.nominal_discount_factors(np.array([maturity]))[0])
    k = inf.zc_fair_rate(curve, maturity)
    assert inf.zc_swap_value(curve, df, maturity, k, 10e6) == pytest.approx(0.0, abs=1e-6)
    # receiving inflation against a lower fixed rate is worth something
    assert inf.zc_swap_value(curve, df, maturity, k - 0.001, 10e6) > 0


def test_yoy_swap_zero_value_at_fair_rate(curve: inf.InflationCurve):
    dfs = inf.nominal_discount_factors(np.arange(1, 11))
    k = inf.yoy_fair_rate(curve, dfs)
    assert inf.yoy_swap_value(curve, dfs, k, 10e6) == pytest.approx(0.0, abs=1e-6)


def test_cpi_surprise_scales_linearly(curve: inf.InflationCurve):
    a = inf.cpi_surprise_pnl(curve, 0.9, 5, 10e6, surprise_bp=10)
    b = inf.cpi_surprise_pnl(curve, 0.9, 5, 10e6, surprise_bp=-20)
    assert a > 0 and b == pytest.approx(-2 * a)
    assert inf.cpi_surprise_pnl(curve, 0.9, 5, 10e6, 10, persistence=0.0) == 0.0


def test_parse_eurostat_json():
    payload = {"dimension": {"time": {"category": {"index": {"2025-01": 0, "2025-02": 1}}}},
               "value": {"0": 100.0, "1": 100.5}}
    s = inf.parse_eurostat_json(payload)
    assert list(s.index.astype(str)) == ["2025-01", "2025-02"] and s.iloc[1] == 100.5
