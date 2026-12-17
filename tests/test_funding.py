import numpy as np
import pandas as pd
import pytest

from carry.funding import BASE, annualize, autocorr, p_stay, regimes, run_lengths, transition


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
