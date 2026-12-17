# Research plan

Chốt **trước** khi xem kết quả. Đã chốt thì không sửa sau khi thấy kết quả; muốn đổi thì thêm dòng mới, ghi ngày và lý do, giữ dòng cũ.

## Đã chốt

| Việc | Quyết định | Ngày chốt |
|---|---|---|
| Đoạn khóa | Từ **2026-01-01 00:00 UTC** tới hết dữ liệu. `clean.load()` mặc định cắt bỏ đoạn này. Chỉ mở một lần ở M5 | 2026-12-17 |
| Đoạn khám phá (M2, M3) | Binance 2020-01-01 → 2025-12-31. Hyperliquid 2023-06-08 → 2025-12-31 (bỏ 4 tuần đầu trả mỗi 8 giờ) | 2026-12-17 |

Hệ quả: nến Hyperliquid (từ 2026-05-23) nằm trọn trong đoạn khóa, nên biến thể C chỉ được nhìn một lần ở M5.

## Chưa chốt (trước M4)

| Việc | Quyết định |
|---|---|
| Đoạn thử trong đoạn khám phá | |
| Lưới ngưỡng vào/ra (nhỏ, ví dụ 3 × 3) | |
| Slippage mỗi lần khớp | |
| Đòn bẩy chân short | |
| Lãi suất stablecoin để so: nguồn nào, cố định hay theo thời gian | |
| Điều kiện kết luận "không có lãi" | |

## Dự đoán M2 (ghi 2026-12-17, trước khi chạy)

"Cao" = funding trung bình ngày trên 21.9%/năm (gấp đôi mức nền 10.95%).

| Câu hỏi | Dự đoán |
|---|---|
| Hôm nay cao thì xác suất ngày mai còn cao | Dưới 40% |
| Trung vị độ dài một đợt cao | 2–3 ngày |
| % thời gian funding BTC Binance âm | 15–30% |
