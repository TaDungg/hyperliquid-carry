"""Ghép funding và nến hai sàn thành bảng sạch, mỗi dòng = 1 coin ở 1 mốc giờ UTC.

Chạy (từ thư mục hyperliquid-carry, sau khi đã tải dữ liệu thô):
    python -m carry.clean

Quy ước thời gian: dòng `time = t` là trạng thái TẠI mốc t, mọi cột đều đã biết lúc t:
    - *_close, *_high: nến KẾT THÚC lúc t, tức nến mở lúc t - 1h (time = open_time + 1h)
    - hl_funding, hl_premium: funding Hyperliquid trả lúc t
    - hl_interval_h: số giờ của rate hl_funding (8 trước HL_HOURLY_FROM, sau đó 1)
    - bn_funding: funding Binance trả lúc t (rate cả kỳ), NaN ở giờ không trả
    - bn_interval_h: số giờ từ lần trả trước tới lần này
    - bn_premium: premium index Binance, trung bình (open, high, low, close) của giờ kết thúc lúc t

Output: data/clean/{coin}.parquet, reports/data_summary.csv
"""
from pathlib import Path

import numpy as np
import pandas as pd

from carry import binance, hyperliquid

# ---------------------------------------------------------------- cấu hình
ROOT = Path(__file__).resolve().parents[2]
CLEAN_DIR = ROOT / "data" / "clean"
REPORT_DIR = ROOT / "reports"

COINS = ["BTC", "ETH"]
# trước mốc này Hyperliquid trả funding mỗi 8 giờ, rate là rate 8 giờ (0.01% mức nền);
# từ mốc này trả mỗi giờ, rate 1 giờ (0.00125%). Kiểm trong funding_BTC.json ngày 2026-12-17.
HL_HOURLY_FROM = pd.Timestamp("2023-06-08 01:00", tz="UTC")
# đoạn khóa: load() mặc định cắt bỏ
LOCK_START = pd.Timestamp("2026-01-01", tz="UTC")

COLUMNS = ["hl_funding", "hl_premium", "hl_interval_h", "bn_funding", "bn_interval_h", "bn_premium",
           "bn_spot_close", "bn_perp_close", "bn_perp_high",
           "hl_spot_close", "hl_perp_close", "hl_perp_high"]


# ---------------------------------------------------------------- từng nguồn -> index giờ
def _by_hour(df, time_col, cols, name):
    """Làm tròn time_col xuống giờ, đặt làm index. Trùng giờ: giữ bản sau, đếm vào log."""
    out = df.assign(time=df[time_col].dt.floor("h")).sort_values("time")
    dup = out["time"].duplicated(keep="last")
    out = out[~dup].set_index("time")[cols]
    return out, {f"{name}_dup": int(dup.sum())}


def _candles(df, prefix):
    """Nến -> cột {prefix}_close, {prefix}_high, index = giờ ĐÓNG nến."""
    df = df.assign(close_time=df["open_time"] + pd.Timedelta(hours=1))
    out, log = _by_hour(df, "close_time", ["close", "high"], prefix)
    return out.add_prefix(f"{prefix}_"), log


def _bn_premium(df):
    """Nến premium index -> cột bn_premium. Trung bình OHLC xấp xỉ trung bình cả giờ."""
    df = df.assign(close_time=df["open_time"] + pd.Timedelta(hours=1),
                   bn_premium=df[["open", "high", "low", "close"]].mean(axis=1))
    return _by_hour(df, "close_time", ["bn_premium"], "bn_premium")


def _bn_funding(df):
    out, log = _by_hour(df, "time", ["funding"], "bn_funding")
    out = out.rename(columns={"funding": "bn_funding"})
    out["bn_interval_h"] = out.index.to_series().diff().dt.total_seconds() / 3600
    return out, log


def _hl_funding(df):
    out, log = _by_hour(df, "time", ["funding", "premium"], "hl_funding")
    out = out.rename(columns={"funding": "hl_funding", "premium": "hl_premium"})
    out["hl_interval_h"] = np.where(out.index < HL_HOURLY_FROM, 8.0, 1.0)
    return out, log


# ---------------------------------------------------------------- bảng sạch
def build_table(coin):
    """Trả về (bảng, log). Index là lưới giờ đầy đủ: giờ thiếu hiện thành NaN, không điền."""
    parts = [
        _hl_funding(hyperliquid.load_funding(coin)),
        _bn_funding(binance.load_funding(coin)),
        _candles(binance.load_klines(coin, "spot"), "bn_spot"),
        _candles(binance.load_klines(coin, "perp"), "bn_perp"),
        _bn_premium(binance.load_klines(coin, "premium")),
        _candles(hyperliquid.load_candles(coin, "spot"), "hl_spot"),
        _candles(hyperliquid.load_candles(coin, "perp"), "hl_perp"),
    ]
    log = {}
    for _, part_log in parts:
        log.update(part_log)

    table = pd.concat([p for p, _ in parts], axis=1, sort=True)
    grid = pd.date_range(table.index.min(), table.index.max(), freq="h", name="time")
    table = table.reindex(grid)
    table = table[[c for c in COLUMNS if c in table.columns]]   # bỏ cột high của spot
    table.insert(0, "coin", coin)

    assert table.index.is_unique
    return table, log


def quality_report(table):
    """Mỗi cột: khoảng có dữ liệu và số giờ thiếu BÊN TRONG khoảng đó.

    bn_funding chỉ có ở giờ trả nên không đếm thiếu theo giờ; xem bn_interval_h.
    hl_funding, hl_premium chỉ đếm từ HL_HOURLY_FROM (trước đó trả mỗi 8 giờ).
    """
    rows = {}
    for col in COLUMNS:
        s = table[col].dropna()
        first = s.index.min()
        if col in ("hl_funding", "hl_premium"):
            first = max(first, HL_HOURLY_FROM)
        inside = table.loc[first:s.index.max(), col]
        hourly = col not in ("bn_funding", "bn_interval_h", "hl_interval_h")
        rows[col] = {
            "start": s.index.min(),
            "end": s.index.max(),
            "rows": len(s),
            "missing_h": int(inside.isna().sum()) if hourly else None,
        }
    return pd.DataFrame.from_dict(rows, orient="index")


def save(table, coin, clean_dir=CLEAN_DIR):
    path = Path(clean_dir) / f"{coin}.parquet"
    path.parent.mkdir(parents=True, exist_ok=True)
    table.to_parquet(path)
    return path


def load(coin, include_locked=False, clean_dir=CLEAN_DIR):
    """Đọc bảng sạch. Mặc định chỉ trả phần trước LOCK_START."""
    table = pd.read_parquet(Path(clean_dir) / f"{coin}.parquet")
    if include_locked:
        return table
    return table[table.index < LOCK_START]


# ---------------------------------------------------------------- chạy toàn bộ
def run_all(coins=COINS):
    reports = []
    for coin in coins:
        table, log = build_table(coin)
        path = save(table, coin)
        report = quality_report(table)
        print(f"\n=== {coin}: {len(table)} giờ -> {path.name}  {log}")
        print(report.to_string())
        print("bn_interval_h:", table["bn_interval_h"].value_counts().to_dict())
        reports.append(report.assign(coin=coin))

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    summary = pd.concat(reports).rename_axis("column").reset_index()
    summary.to_csv(REPORT_DIR / "data_summary.csv", index=False)
    print(f"\nBảng số liệu: {REPORT_DIR / 'data_summary.csv'}")
    return summary


if __name__ == "__main__":
    run_all()
