# Plan: Hyperliquid Funding & Basis Carry

Viết ngày 2026-12-17. Phí và giới hạn API hay thay đổi: kiểm lại trang gốc (mục 8) trước khi đưa số vào code.

## 1. Câu hỏi

> Long spot + short perp cùng khối lượng có lãi thật không, sau phí, slippage và chi phí vốn?

**"Có lãi"** = lợi suất ròng trên **tổng vốn** cao hơn lãi suất nếu chỉ gửi stablecoin, đo ở đoạn dữ liệu khóa.

Kết quả âm vẫn là một câu trả lời.

## 2. Phạm vi

Làm BTC và ETH trước. Xong mới thêm SOL và HYPE.

| Biến thể | Long | Short | Ghi chú |
|---|---|---|---|
| A | Spot Binance | Perp Binance | Chuẩn so sánh, dữ liệu dài nhất |
| B | Spot Binance | Perp Hyperliquid | Vốn chia hai sàn, có rủi ro lệch USDT/USDC |
| C | Spot Hyperliquid | Perp Hyperliquid | Chỉ khoảng 7 tháng dữ liệu giá, không kết luận dài hạn |

Binance có spot HYPEUSDT (kiểm 2026-12-17), nên HYPE làm được cả 3 biến thể.

**Không làm:** đặt lệnh thật, WebSocket, database, portfolio margin, tối ưu nhiều tham số.

## 3. Cấu trúc

```
hyperliquid-carry/
├── README.md                # tiếng Anh: câu hỏi, kết quả, hình chính, hạn chế
├── pyproject.toml
├── requirements-lock.txt
├── docs/
│   ├── plan.md              # file này
│   └── research_plan.md     # chốt TRƯỚC khi backtest (mục 6)
├── data/                    # ngoài git
│   ├── raw/                 # đúng như API trả về, không sửa
│   └── clean/
├── src/carry/
│   ├── __init__.py
│   ├── hyperliquid.py       # tải funding, nến
│   ├── binance.py           # tải funding, nến
│   ├── clean.py             # UTC, trùng, thiếu giờ, ghép bảng
│   ├── funding.py           # quy năm, autocorrelation, regime
│   ├── backtest.py          # vào/ra, phí, funding, thanh lý
│   └── metrics.py           # chép từ algo-ml, kiểm lại sau khi chép
├── notebooks/               # 01_data_check → 05_risk
└── reports/figures/
```

## 4. Dữ liệu

| Dữ liệu | Nguồn | Giới hạn |
|---|---|---|
| Funding và premium Hyperliquid | `POST https://api.hyperliquid.xyz/info`, `fundingHistory` | 500 dòng mỗi lần, phải phân trang |
| Nến Hyperliquid | cùng endpoint, `candleSnapshot` | **Chỉ 5 000 nến gần nhất**: nến 1 giờ ≈ 208 ngày |
| Mã spot Hyperliquid | cùng endpoint, `spotMeta` | BTC spot là UBTC, tên mã có dạng `@số` |
| Funding Binance | `GET /fapi/v1/fundingRate` | Tối đa 1 000 dòng mỗi lần |
| Nến spot và perp Binance | File tháng ở `data.binance.vision` | Tải một lần |

**Bảng sạch**, mỗi dòng là một coin ở một giờ UTC:

| Cột | Ý nghĩa |
|---|---|
| `time`, `coin` | Khóa, không được trùng |
| `hl_funding`, `hl_premium` | Trả lúc t |
| `hl_interval_h` | Số giờ của rate: **8 trước 2023-06-08 01:00 UTC**, sau đó 1 |
| `bn_funding`, `bn_interval_h` | Chỉ có giá trị ở giờ trả funding; số giờ lấy từ khoảng cách hai lần trả |
| `bn_spot_close`, `bn_perp_close`, `bn_perp_high` | Nến Binance |
| `hl_spot_close`, `hl_perp_close`, `hl_perp_high` | Nến Hyperliquid, chỉ có ở đoạn gần đây |

Dòng `time = t` là trạng thái **tại** t: close/high của nến kết thúc lúc t (`open_time + 1h`), funding trả lúc t.

Đoạn cũ không có nến Hyperliquid: dùng spot Binance làm giá tham chiếu, `hl_premium` làm basis, `bn_perp_high` để kiểm thanh lý. Ghi rõ trong báo cáo đây là xấp xỉ.

## 5. Các mốc

Một buổi khoảng 4 giờ. Tổng ước lượng 9–11 buổi, chỉnh lại sau M1.

### M0. Khởi tạo
- [x] Tạo `.venv` (Python 3.12)
- [x] `pyproject.toml`, `.gitignore`, `src/carry/`
- [x] `pip install -e ".[dev]"`, import được `carry`
- [x] Khóa phiên bản, commit đầu tiên

### M1. Dữ liệu (2–3 buổi)
Từ khóa: `requests.post`, phân trang theo `startTime`, epoch mili giây, `dt.floor("h")`, `drop_duplicates`, `merge`.

- [x] **Làm đầu tiên:** tải nến 1 giờ Hyperliquid của BTC, ETH, SOL, HYPE, vì nến cũ mất dần mỗi ngày
- [ ] Tải lại nến ít nhất mỗi vài tháng, nối vào file cũ, không ghi đè
- [x] Funding hai sàn, nến Binance
- [x] Bảng sạch cho BTC và ETH

**Xong khi:** không trùng giờ; biết chính xác số giờ thiếu; 5 giá trị funding khớp trang web của sàn.

Kết quả (2026-12-17, `reports/data_summary.csv`):
- [x] 0 giờ trùng ở mọi nguồn
- [x] Giờ thiếu: funding HL 3 giờ (từ khi trả theo giờ); spot Binance 31 giờ (15 đoạn, 2020–2021); perp Binance 0; nến HL 0; Binance luôn trả mỗi 8 giờ
- [ ] 5 giá trị funding khớp trang web: **tự kiểm tay**
- Nến Binance dừng ở 2026-12-01 (chỉ có file tháng đã kết thúc). Nến HL bắt đầu 2026-05-23 10:00.
- Lần tải nến HL tiếp theo: trước **2027-03**, chạy `python -m carry.hyperliquid`

### M2. Funding (2 buổi)
Từ khóa: quy năm, phân phối, `autocorr` ở 1, 8, 24, 168 giờ, regime, tính dai dẳng.

Viết dự đoán trước khi chạy: funding hôm nay cao thì 24 giờ sau còn cao không?

**Xong khi** trả lời được: funding cao kéo dài bao lâu? Bao nhiêu % thời gian âm? Từng năm khác nhau thế nào?

- [x] Dự đoán ghi trước khi chạy và đoạn khóa (từ 2026-01-01) trong `docs/research_plan.md`
- [x] Trả lời: `notebooks/02_funding.ipynb` mục 5. Hình ở `reports/figures/funding_*.png`

### M3. Basis (1 buổi)
Từ khóa: phân phối basis, hồi quy funding theo premium (`statsmodels` OLS), chênh lệch hai sàn.

**Xong khi:** giải thích được vì sao funding hai sàn lệch nhau.

- [x] Trả lời: `notebooks/03_basis.ipynb` mục 5. Hình ở `reports/figures/`: `basis_hist`, `funding_vs_premium`, `funding_gap`
- Cần nhớ cho M4: tránh vào/ra ở giờ spot Binance ngừng giao dịch; funding Hyperliquid trước 2023-12-11 theo luật clamp cũ

### M4. Backtest (2–3 buổi)
Chốt `research_plan.md` trước.

- [ ] Bản chuẩn: giữ suốt
- [ ] Bản ngưỡng: vào/ra theo funding
- [ ] Phí, slippage, chi phí vốn

**Xong khi:** khớp một ví dụ tính tay 5 giờ; có bảng tách lãi theo nguồn (funding, basis, phí, slippage, vốn).

### M5. Rủi ro và báo cáo (2 buổi)
Từ khóa: thanh lý theo đòn bẩy, drawdown, giờ tệ nhất, kết quả từng năm.

- [ ] Mở đoạn khóa **một lần**
- [ ] README tiếng Anh

**Xong khi:** 5 dòng đầu README trả lời được câu hỏi ở mục 1.

## 6. Cần chốt trong `research_plan.md`

| Việc | Quyết định |
|---|---|
| Khoảng thời gian, đoạn thử, đoạn khóa | |
| Lưới ngưỡng vào/ra (nhỏ, ví dụ 3 × 3) | |
| Slippage mỗi lần khớp | |
| Đòn bẩy chân short | |
| Lãi suất stablecoin để so: nguồn nào, cố định hay theo thời gian | |
| Điều kiện kết luận "không có lãi" | |

Mặc định: phí **taker** (kịch bản xấu). Chốt xong thì không sửa sau khi đã thấy kết quả.

## 7. Công thức

Với khối lượng `q` coin, basis = giá perp − giá spot:

```
lãi = tổng funding nhận
    − (basis lúc ra − basis lúc vào) × q
    − phí 4 lần khớp          (2 chân × vào và ra)
    − slippage 4 lần khớp
    − chi phí vốn

funding mỗi kỳ = q × giá × funding rate     (Hyperliquid: giá oracle, Binance: giá mark)
quy năm        = rate ÷ số giờ của kỳ × 24 × 365
tổng vốn       = tiền mua spot + ký quỹ perp
```

Rate dương: short nhận. Rate âm: short trả.

**Hòa vốn phí** khi funding ở mức nền 0.01% mỗi 8 giờ, chưa tính slippage:

| Cách khớp (taker) | Phí cả vòng | Phải giữ ít nhất |
|---|---|---|
| Hyperliquid spot + perp | 0.23% | ~7.7 ngày |
| Binance spot + Hyperliquid perp | 0.29% | ~9.7 ngày |
| Binance spot + perp | 0.30% | ~10 ngày |

Ra vào liên tục gần như chắc chắn thua phí, nên tính dai dẳng của funding (M2) quyết định cả project.

**Đòn bẩy chân short** (BTC, ký quỹ duy trì 1.25%, funding ở mức nền, trước phí):

| Đòn bẩy | Giá tăng bao nhiêu thì thanh lý | Lợi suất năm trên tổng vốn |
|---|---|---|
| 1× | ~97% | 5.5% |
| 2× | ~48% | 7.3% |
| 3× | ~32% | 8.2% |
| 5× | ~18% | 9.1% |

## 8. Lỗi cần tự kiểm

- [ ] So rate 1 giờ của Hyperliquid với rate 8 giờ của Binance mà chưa quy đổi
- [ ] Dùng funding của giờ t để vào lệnh **trước** giờ t
- [ ] Nhận funding cho kỳ chưa giữ vị thế
- [ ] Chia lợi suất cho notional thay vì tổng vốn
- [ ] Tính phí 2 lần khớp thay vì 4
- [ ] Kiểm thanh lý bằng close, bỏ qua high
- [ ] Không làm tròn timestamp về giờ trước khi `merge`
- [ ] Chọn ngưỡng đẹp nhất trên toàn bộ dữ liệu rồi báo cáo chính số đó

**Nguồn cần kiểm lại:**
- Hyperliquid: [funding](https://hyperliquid.gitbook.io/hyperliquid-docs/trading/funding), [phí](https://hyperliquid.gitbook.io/hyperliquid-docs/trading/fees), [info endpoint](https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/info-endpoint), [thanh lý](https://hyperliquid.gitbook.io/hyperliquid-docs/trading/liquidations)
- Binance: [funding history](https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Get-Funding-Rate-History), [dữ liệu tải sẵn](https://github.com/binance/binance-public-data), [phí futures](https://www.binance.com/support/faq/360033544231)
- Nền tảng: He, Manela, Ross, von Wachter, [Fundamentals of Perpetual Futures](https://arxiv.org/abs/2212.06888)
