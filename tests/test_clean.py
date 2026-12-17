import pandas as pd

from carry.clean import HL_HOURLY_FROM, _bn_funding, _candles, _hl_funding


def test_candle_keyed_by_close_time():
    # nến mở 00:00 đóng 01:00 -> giá close thuộc dòng 01:00, không phải 00:00
    df = pd.DataFrame({"open_time": pd.to_datetime(["2024-01-01 00:00", "2024-01-01 01:00"], utc=True),
                       "close": [100.0, 101.0], "high": [102.0, 103.0]})
    out, _ = _candles(df, "bn_perp")
    assert out.loc["2024-01-01 01:00", "bn_perp_close"] == 100.0
    assert out.loc["2024-01-01 02:00", "bn_perp_high"] == 103.0


def test_funding_floored_to_hour_and_interval():
    # Binance trả lệch vài mili giây sau mốc giờ
    times = pd.to_datetime(["2024-01-01 00:00:00.007", "2024-01-01 08:00:00.002",
                            "2024-01-01 12:00:00.000"], utc=True)
    out, log = _bn_funding(pd.DataFrame({"time": times, "funding": [1e-4, 2e-4, 3e-4]}))
    assert list(out.index.minute) == [0, 0, 0]
    assert out["bn_interval_h"].tolist()[1:] == [8.0, 4.0]
    assert log["bn_funding_dup"] == 0


def test_hl_interval_before_and_after_switch():
    times = pd.DatetimeIndex([HL_HOURLY_FROM - pd.Timedelta(hours=1), HL_HOURLY_FROM])
    df = pd.DataFrame({"time": times, "funding": [1e-4, 1.25e-5], "premium": [0.0, 0.0]})
    out, _ = _hl_funding(df)
    assert out["hl_interval_h"].tolist() == [8.0, 1.0]
