"""Tải funding perp, nến 1 giờ spot + perp và premium index từ Binance.

Chạy (từ thư mục hyperliquid-carry):
    python -m carry.binance

Thư mục data/raw/binance/:
    funding_{coin}.json                      toàn bộ lịch sử, tải lại thì thay file cũ
    {spot|perp|premium}/{SYMBOL}-1h-{YYYY-MM}.zip    file tháng từ data.binance.vision, có rồi thì bỏ qua

File tháng chỉ có cho tháng đã kết thúc -> dữ liệu nến dừng ở cuối tháng trước.
"""
import io
import json
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests

# ---------------------------------------------------------------- cấu hình
ROOT = Path(__file__).resolve().parents[2]      # thư mục hyperliquid-carry
RAW_DIR = ROOT / "data" / "raw" / "binance"
FUNDING_URL = "https://fapi.binance.com/fapi/v1/fundingRate"
VISION_URL = "https://data.binance.vision/data"
KLINE_PATH = {"spot": "spot/monthly/klines", "perp": "futures/um/monthly/klines",
              "premium": "futures/um/monthly/premiumIndexKlines"}     # nến của premium index

COINS = ["BTC", "ETH"]
START = "2020-01-01"
KLINE_COLS = ["open_time", "open", "high", "low", "close", "volume"]


def symbol(coin):
    return f"{coin}USDT"


# ---------------------------------------------------------------- funding
def fetch_funding(coin, start=START):
    """Funding từ start. Tối đa 1 000 dòng mỗi lần -> phân trang theo fundingTime."""
    start_ms = int(pd.Timestamp(start, tz="UTC").timestamp() * 1000)
    rows = []
    while True:
        params = {"symbol": symbol(coin), "startTime": start_ms, "limit": 1000}
        r = requests.get(FUNDING_URL, params=params, timeout=30)
        r.raise_for_status()
        page = r.json()
        if not page:
            break
        rows += page
        start_ms = page[-1]["fundingTime"] + 1
        if len(page) < 1000:
            break
        time.sleep(0.5)
    return rows


def download_funding(coin, raw_dir=RAW_DIR):
    rows = fetch_funding(coin)
    path = Path(raw_dir) / f"funding_{coin}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rows))
    print(f"{coin} funding: {len(rows)} dòng -> {path.name}", flush=True)


def load_funding(coin, raw_dir=RAW_DIR):
    """Bảng: time (lúc trả, UTC, chưa làm tròn giờ), funding. Rate mỗi kỳ (thường 8 giờ)."""
    df = pd.DataFrame(json.loads((Path(raw_dir) / f"funding_{coin}.json").read_text()))
    return pd.DataFrame({
        "time": pd.to_datetime(df["fundingTime"], unit="ms", utc=True),
        "funding": df["fundingRate"].astype(float),
    })


# ---------------------------------------------------------------- nến
def months(start=START):
    """Các tháng 'YYYY-MM' từ start tới tháng trước tháng hiện tại."""
    this_month = datetime.now(timezone.utc).strftime("%Y-%m")
    all_months = pd.period_range(start, this_month, freq="M").strftime("%Y-%m")
    return [m for m in all_months if m < this_month]


def download_klines(coin, market, start=START, raw_dir=RAW_DIR):
    """Tải file zip tháng. 404 = coin chưa niêm yết tháng đó -> bỏ qua."""
    sym = symbol(coin)
    folder = Path(raw_dir) / market
    folder.mkdir(parents=True, exist_ok=True)
    n_new, n_missing = 0, 0
    for month in months(start):
        path = folder / f"{sym}-1h-{month}.zip"
        if path.exists():
            continue
        url = f"{VISION_URL}/{KLINE_PATH[market]}/{sym}/1h/{sym}-1h-{month}.zip"
        r = requests.get(url, timeout=60)
        if r.status_code == 404:
            n_missing += 1
            continue
        r.raise_for_status()
        path.write_bytes(r.content)
        n_new += 1
    print(f"{coin} {market}: tải mới {n_new} tháng, không có {n_missing} tháng", flush=True)


def _read_zip(path):
    """Đọc 1 file tháng. File futures có dòng tiêu đề, file spot thì không."""
    with zipfile.ZipFile(path) as z:
        text = z.read(z.namelist()[0]).decode()
    has_header = not text[0].isdigit()
    df = pd.read_csv(io.StringIO(text), header=None, skiprows=int(has_header),
                     usecols=range(6), names=KLINE_COLS)
    return df


def load_klines(coin, market, raw_dir=RAW_DIR):
    """Bảng: open_time (UTC), open, high, low, close, volume."""
    paths = sorted((Path(raw_dir) / market).glob(f"{symbol(coin)}-1h-*.zip"))
    if not paths:
        raise FileNotFoundError(f"chưa tải nến {coin} {market} trong {raw_dir}")
    df = pd.concat([_read_zip(p) for p in paths], ignore_index=True)
    # spot từ 2025 ghi micro giây (16 chữ số), trước đó và futures ghi mili giây (13 chữ số)
    us = df["open_time"] > 10**14
    df.loc[us, "open_time"] = df.loc[us, "open_time"] // 1000
    df["open_time"] = pd.to_datetime(df["open_time"], unit="ms", utc=True)
    return df


# ---------------------------------------------------------------- chạy toàn bộ
def run_all(coins=COINS):
    for coin in coins:
        download_funding(coin)
        for market in KLINE_PATH:
            download_klines(coin, market)


if __name__ == "__main__":
    run_all()
