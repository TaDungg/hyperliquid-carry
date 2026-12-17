import numpy as np
import pandas as pd
import pytest

from carry.funding import (BASE, annualize, autocorr, formula_8h, p_stay, per_8h, regimes,
                           regress, run_lengths, split_gap, transition, zones)


def test_annualize_same_base_both_exchanges():
    assert annualize(0.0001, 8) == pytest.approx(0.1095)        # Binance 0.01%/8h
    assert annualize(0.0000125, 1) == pytest.approx(0.1095)     # Hyperliquid 0.00125%/h
    assert BASE == pytest.approx(0.1095)


def test_autocorr_aligns_by_time():
    idx = pd.date_range("2024-01-01", periods=200, freq="8h")
    s = pd.Series(np.random.default_rng(0).normal(size=200), index=idx)
    ac = autocorr(s, lags=(1, 8))
    assert np.isnan(ac[1])                       # không có cặp nào cách 1 giờ
    assert ac[8] == pytest.approx(s.autocorr(1))  # cách 8 giờ = cách 1 dòng


def test_regimes_runs_and_transition():
    d = pd.Series([-0.05, 0.10, 0.30, 0.40, np.nan, 0.50, 0.10],
                  index=pd.date_range("2024-01-01", periods=7, freq="D"))
    reg = regimes(d)
    assert reg.tolist()[:4] == ["neg", "normal", "high", "high"]
    assert run_lengths(reg, "high").tolist() == [2, 1]        # ngày NaN cắt đợt
    t = transition(reg)
    assert t.loc["high", "high"] == pytest.approx(0.5)        # high->high, high->NaN bỏ, high->normal


def test_p_stay_looks_forward_in_time():
    idx = pd.date_range("2024-01-01", periods=4, freq="24h")
    s = pd.Series([0.5, 0.5, 0.0, 0.5], index=idx)
    # 3 lần cao có giá trị 24h sau: 0.5->0.5 (còn), 0.5->0.0 (hết); lần cuối không có 24h sau
    assert p_stay(s, threshold=0.2, lag_h=24) == pytest.approx(0.5)


def test_formula_8h_pins_to_interest_inside_band():
    p = pd.Series([0.0, 0.0004, 0.0010, -0.0010])
    assert formula_8h(p).tolist() == pytest.approx([0.0001, 0.0001, 0.0005, -0.0005])
    assert formula_8h(p, clamp=0.0).tolist() == pytest.approx(p.tolist())     # clamp 0 -> F = P


def test_per_8h_weights_and_sums():
    idx = pd.date_range("2024-01-01 01:00", periods=8, freq="h", tz="UTC")
    table = pd.DataFrame({"bn_funding": [float("nan")] * 7 + [0.0001],
                          "bn_premium": [0.0] * 7 + [36.0],
                          "hl_funding": [1.0] * 8, "hl_premium": range(8)}, index=idx)
    row = per_8h(table).iloc[0]
    assert row["bn_premium"] == pytest.approx(8.0)       # 36 * 8 / 36: giờ cuối trọng số 8
    assert row["hl_funding"] == pytest.approx(8.0)
    assert row["hl_premium"] == pytest.approx(3.5)


def test_zones_edges_and_nan():
    z = zones(pd.Series([-0.0005, 0.0, 0.0005, 0.0007, np.nan]))
    assert z[:4].tolist() == ["below", "inside", "inside", "above"]
    assert pd.isna(z[4])


def test_regress_known_line():
    x = pd.Series([0.0, 1.0, 2.0, np.nan])
    out = regress(x, 2 * x + 1)
    assert out["n"] == 3
    assert [out["slope"], out["intercept"], out["r2"]] == pytest.approx([2.0, 1.0, 1.0])


def test_split_gap_parts_add_up():
    rates = pd.DataFrame({"bn_premium": [0.0, 0.0010], "bn_funding": [0.0001, 0.0006],
                          "hl_premium": [0.0010, 0.0010], "hl_funding": [0.0005, 0.0007]})
    parts = split_gap(rates)
    assert parts["premium"].tolist() == pytest.approx([0.0004, 0.0])
    assert parts["rule"].tolist() == pytest.approx([0.0, 0.0002])
    assert parts["error"].tolist() == pytest.approx([0.0, -0.0001])
    assert parts[["premium", "rule", "error"]].sum(axis=1).tolist() == pytest.approx(parts["gap"].tolist())
