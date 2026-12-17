"""Phân tích funding: quy năm, phân phối, autocorrelation, regime theo ngày; basis và công thức funding.

Funding là số QUY NĂM (0.1095 = 10.95%/năm), short perp nhận khi dương.
Riêng phần công thức và basis ở cuối file dùng rate của kỳ 8 giờ (0.0001 = 1 bps).
Hyperliquid chỉ lấy từ HL_HOURLY_FROM (trả mỗi giờ) -> mỗi dòng của một sàn
đều dài bằng nhau (HL 1 giờ, Binance 8 giờ), nên thống kê không cần trọng số.
"""
import numpy as np
import pandas as pd
import statsmodels.api as sm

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


# ---------------------------------------------------------------- công thức funding
INTEREST = 0.0001       # lãi 8 giờ, cả hai sàn
CLAMP = 0.0005          # biên clamp 8 giờ, cả hai sàn (tài liệu 2026-12)
# Hyperliquid đổi biên clamp trong 2023, mốc -> biên. Suy ra từ dữ liệu BTC và ETH (đổi cùng lúc):
# với lịch này công thức khớp chính xác mọi giờ từ HL_HOURLY_FROM tới 2025-12-31,
# trừ 12 giờ của ETH trong 2023-07-16 -> 07-17.
HL_CLAMP = pd.Series([0.0003, 0.0, 0.0003, 0.0002, 0.0003, 0.0005], index=pd.DatetimeIndex([
    "2023-06-08 01:00", "2023-06-16 21:00", "2023-07-15 03:00", "2023-07-16 01:00",
    "2023-07-18 20:00", "2023-12-11 23:00",
], tz="UTC"))


def formula_8h(premium, clamp=CLAMP, interest=INTEREST):
    """Rate 8 giờ theo công thức chung của hai sàn: P + clamp(I - P, -clamp, clamp)."""
    return premium + (interest - premium).clip(-clamp, clamp)


def hl_clamp(index):
    """Biên clamp Hyperliquid tại từng mốc trong index. Trước mốc đầu -> NaN."""
    return HL_CLAMP.reindex(index, method="ffill")


def per_8h(table):
    """Hai sàn trên cùng các mốc trả của Binance, mọi rate là rate của kỳ 8 giờ (t - 8h, t].

    bn_premium: trung bình trọng số 1..8 (giờ gần mốc trả nặng hơn), như cách Binance tính.
    hl_funding: tổng 8 rate giờ. hl_premium: trung bình 8 giờ.
    Thiếu một giờ bất kỳ trong kỳ -> NaN.
    """
    bn_p = table["bn_premium"]
    weighted = sum(bn_p.shift(k) * (8 - k) for k in range(8)) / 36
    out = pd.DataFrame({
        "bn_funding": table["bn_funding"],
        "bn_premium": weighted,
        "hl_funding": table["hl_funding"].rolling(8).sum(),
        "hl_premium": table["hl_premium"].rolling(8).mean(),
    })
    return out[table["bn_funding"].notna()]


# ---------------------------------------------------------------- basis và chênh lệch hai sàn
def basis(table):
    """Basis Binance = giá perp / giá spot - 1, theo close cùng giờ."""
    return (table["bn_perp_close"] / table["bn_spot_close"] - 1).rename("bn_basis")


def zones(premium):
    """Premium nằm đâu so với dải [I - CLAMP, I + CLAMP] = [-4, +6] bps.

    'inside': funding bị ghim đúng mức nền. 'below' / 'above': funding chạy theo premium.
    """
    out = pd.Series("inside", index=premium.index)
    out[premium < INTEREST - CLAMP] = "below"
    out[premium > INTEREST + CLAMP] = "above"
    return out.where(premium.notna())


def regress(x, y):
    """Hồi quy y theo x (OLS), bỏ dòng thiếu ở 1 trong 2 bên."""
    pair = pd.concat({"x": x, "y": y}, axis=1).dropna()
    fit = sm.OLS(pair["y"], sm.add_constant(pair["x"])).fit()
    return {"n": len(pair), "slope": fit.params["x"], "intercept": fit.params["const"],
            "r2": fit.rsquared}


def split_gap(rates):
    """Tách chênh lệch funding (Hyperliquid - Binance) từ bảng per_8h(), bỏ dòng thiếu.

    premium: đưa premium hai sàn qua CÙNG một công thức, phần lệch còn lại chỉ do premium.
    rule:    phần Hyperliquid tính khác công thức đó (clamp từng giờ, biên clamp cũ năm 2023).
    error:   sai số khi dựng lại funding Binance từ nến premium.
    gap = premium + rule + error.
    """
    r = rates.dropna()
    bn, hl = formula_8h(r["bn_premium"]), formula_8h(r["hl_premium"])
    return pd.DataFrame({
        "gap": r["hl_funding"] - r["bn_funding"],
        "premium": hl - bn,
        "rule": r["hl_funding"] - hl,
        "error": bn - r["bn_funding"],
    })
