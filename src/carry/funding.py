"""Phân tích funding: quy năm, phân phối, autocorrelation, regime theo ngày.

Mọi số đều là funding QUY NĂM (0.1095 = 10.95%/năm), short perp nhận khi dương.
Hyperliquid chỉ lấy từ HL_HOURLY_FROM (trả mỗi giờ) -> mỗi dòng của một sàn
đều dài bằng nhau (HL 1 giờ, Binance 8 giờ), nên thống kê không cần trọng số.
"""
import numpy as np
import pandas as pd

from carry.clean import HL_HOURLY_FROM

# ---------------------------------------------------------------- cấu hình
HOURS_PER_YEAR = 24 * 365
BASE = 0.0001 / 8 * HOURS_PER_YEAR   # mức nền 0.01%/8h = 10.95%/năm, giống nhau ở hai sàn
HIGH = 2 * BASE                      # "cao" = gấp đôi nền. Chỉ để MÔ TẢ, không phải ngưỡng backtest
LAGS = (1, 8, 24, 168)               # giờ


def annualize(rate, interval_h):
    """Rate của một kỳ dài interval_h giờ -> lợi suất năm."""
    return rate / interval_h * HOURS_PER_YEAR


def funding_series(table, exchange):
    """Funding quy năm tại các giờ trả. exchange: 'hl' hoặc 'bn'."""
    if exchange == "hl":
        t = table.loc[HL_HOURLY_FROM:]
        s = annualize(t["hl_funding"], t["hl_interval_h"])
    elif exchange == "bn":
        s = annualize(table["bn_funding"], table["bn_interval_h"].bfill())   # dòng đầu chưa có khoảng
    else:
        raise ValueError(f"exchange phải là 'hl' hoặc 'bn', nhận {exchange!r}")
    return s.dropna().rename(exchange)


# ---------------------------------------------------------------- phân phối
def describe(s):
    return pd.Series({
        "n": len(s),
        "mean": s.mean(),
        "median": s.median(),
        "std": s.std(),
        "p05": s.quantile(0.05),
        "p95": s.quantile(0.95),
        "pct_neg": (s < 0).mean(),
        "pct_base": np.isclose(s, BASE).mean(),     # đúng bằng mức nền
        "pct_high": (s > HIGH).mean(),
    })


def yearly(s):
    return s.groupby(s.index.year).apply(describe).unstack()


# ---------------------------------------------------------------- tính dai dẳng
def autocorr(s, lags=LAGS):
    """Tương quan giữa funding lúc t và lúc t - lag giờ, ghép theo THỜI GIAN chứ không theo dòng.

    Binance trả mỗi 8 giờ -> lag 1 giờ không có cặp nào -> NaN (không phải lỗi).
    """
    return pd.Series({lag: s.corr(s.shift(freq=f"{lag}h")) for lag in lags}, name=s.name)


def daily(s):
    """Funding quy năm trung bình mỗi ngày UTC. Ngày không có dữ liệu -> NaN."""
    return s.resample("D").mean()


def regimes(d):
    """Ngày -> 'neg' (< 0), 'normal' (0 tới HIGH), 'high' (> HIGH). NaN giữ NaN."""
    out = pd.Series(np.nan, index=d.index, dtype=object)
    out[d < 0] = "neg"
    out[(d >= 0) & (d <= HIGH)] = "normal"
    out[d > HIGH] = "high"
    return out


def transition(reg):
    """Bảng P(regime ngày mai | regime hôm nay), mỗi dòng cộng lại = 1."""
    return pd.crosstab(reg, reg.shift(-1), normalize="index")


def run_lengths(reg, label):
    """Độ dài (ngày) của từng đợt liên tiếp mang nhãn label. Ngày thiếu dữ liệu cắt đợt."""
    is_label = reg == label
    run_id = (is_label != is_label.shift()).cumsum()
    runs = is_label.groupby(run_id).agg(["first", "size"])
    return runs.loc[runs["first"], "size"].reset_index(drop=True)


def p_stay(s, threshold=HIGH, lag_h=24):
    """P(funding lúc t + lag_h > threshold | funding lúc t > threshold), ghép theo thời gian."""
    later = s.shift(freq=f"-{lag_h}h").reindex(s.index)     # giá trị lúc t + lag_h, đặt ở dòng t
    pairs = later[(s > threshold) & later.notna()]
    return (pairs > threshold).mean()
