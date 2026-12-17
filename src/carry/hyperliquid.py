"""Tải funding và nến 1 giờ từ Hyperliquid.

Chạy (từ thư mục hyperliquid-carry):
    python -m carry.hyperliquid

Thư mục data/raw/hyperliquid/:
    candles_{coin}_{perp|spot}_{ngày tải}.json   mỗi lần tải 1 file, không ghi đè lần trước
    funding_{coin}.json                          toàn bộ lịch sử, tải lại thì thay file cũ

Nến: API chỉ trả 5 000 nến gần nhất (~208 ngày nến 1h) -> phải tải lại mỗi vài tháng,
load_candles() ghép mọi lần tải.
"""
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests

# ---------------------------------------------------------------- cấu hình
ROOT = Path(__file__).resolve().parents[2]      # thư mục hyperliquid-carry
RAW_DIR = ROOT / "data" / "raw" / "hyperliquid"
URL = "https://api.hyperliquid.xyz/info"

COINS = ["BTC", "ETH", "SOL", "HYPE"]
# mã cặp spot với USDC, kiểm bằng spotMeta ngày 2026-12-17 (UBTC, UETH, USOL, HYPE)
SPOT = {"BTC": "@142", "ETH": "@151", "SOL": "@156", "HYPE": "@107"}

PAUSE = 1.0     # giây giữa 2 request; giới hạn ~1200 weight/phút, mỗi request ~20


# ---------------------------------------------------------------- request
def post(body, tries=5):
    """POST tới info endpoint. Lỗi 429 (quá giới hạn) thì chờ rồi thử lại."""
    for i in range(tries):
        r = requests.post(URL, json=body, timeout=30)
        if r.status_code == 429:
            time.sleep(10 * (i + 1))
            continue
        r.raise_for_status()
        return r.json()
    raise RuntimeError(f"vẫn bị 429 sau {tries} lần: {body}")


def fetch_funding(coin, start_ms=0):
    """Toàn bộ funding từ start_ms. API trả tối đa 500 dòng mỗi lần -> phân trang theo time."""
    rows = []
    while True:
        page = post({"type": "fundingHistory", "coin": coin, "startTime": start_ms})
        if not page:
            break
        rows += page
        start_ms = page[-1]["time"] + 1
        if len(page) < 500:
            break
        time.sleep(PAUSE)
    return rows


def fetch_candles(name, interval="1h"):
    """5 000 nến gần nhất. name: tên perp ("BTC") hoặc mã spot ("@142")."""
    now_ms = int(time.time() * 1000)
    req = {"coin": name, "interval": interval, "startTime": 0, "endTime": now_ms}
    return post({"type": "candleSnapshot", "req": req})


# ---------------------------------------------------------------- lưu file thô
def _save_json(rows, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rows))
    return path


def download_candles(coin, raw_dir=RAW_DIR):
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    for market, name in [("perp", coin), ("spot", SPOT[coin])]:
        rows = fetch_candles(name)
        path = _save_json(rows, Path(raw_dir) / f"candles_{coin}_{market}_{today}.json")
        print(f"{coin} {market}: {len(rows)} nến -> {path.name}", flush=True)
        time.sleep(PAUSE)


def download_funding(coin, raw_dir=RAW_DIR):
    rows = fetch_funding(coin)
    path = _save_json(rows, Path(raw_dir) / f"funding_{coin}.json")
    print(f"{coin} funding: {len(rows)} dòng -> {path.name}", flush=True)


# ---------------------------------------------------------------- đọc file thô
def load_candles(coin, market, raw_dir=RAW_DIR):
    """Ghép mọi lần tải thành 1 bảng: open_time (UTC), open, high, low, close, volume.

    Nến cuối của mỗi lần tải là nến đang chạy (chưa đóng) -> bỏ.
    Nến trùng giữa các lần tải: giữ bản của lần tải sau.
    """
    paths = sorted(Path(raw_dir).glob(f"candles_{coin}_{market}_*.json"))
    if not paths:
        raise FileNotFoundError(f"chưa tải nến {coin} {market} trong {raw_dir}")
    parts = [pd.DataFrame(json.loads(p.read_text())).iloc[:-1] for p in paths]
    df = pd.concat(parts).drop_duplicates("t", keep="last").sort_values("t")

    out = pd.DataFrame({"open_time": pd.to_datetime(df["t"], unit="ms", utc=True)})
    for src, col in [("o", "open"), ("h", "high"), ("l", "low"), ("c", "close"), ("v", "volume")]:
        out[col] = df[src].astype(float).to_numpy()
    return out.reset_index(drop=True)


def load_funding(coin, raw_dir=RAW_DIR):
    """Bảng: time (lúc trả, UTC, chưa làm tròn giờ), funding, premium. Rate mỗi giờ."""
    rows = json.loads((Path(raw_dir) / f"funding_{coin}.json").read_text())
    df = pd.DataFrame(rows)
    return pd.DataFrame({
        "time": pd.to_datetime(df["time"], unit="ms", utc=True),
        "funding": df["fundingRate"].astype(float),
        "premium": df["premium"].astype(float),
    })


# ---------------------------------------------------------------- chạy toàn bộ
def run_all(coins=COINS):
    for coin in coins:          # nến trước: nến cũ mất dần mỗi ngày
        download_candles(coin)
    for coin in coins:
        download_funding(coin)


if __name__ == "__main__":
    run_all()
