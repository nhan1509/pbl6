# Phase 9.3.1 — Kiểm tra riêng Z_MIN và Z_MAX

Dùng firmware n8r2_ptz có [LimitDiagnostics](../src/ptz/LimitDiagnostics.h) và
[công cụ hướng dẫn](../../../scripts/ptz_limits.py). Giữ nguyên [mapping](GPIO_MAPPING.md)
Z_MIN GPIO41 và Z_MAX GPIO42. Lấy mức điện từ LimitSwitch::rawLevel() theo cấu hình pull-up
khi boot. Không suy diễn NC/NO hay tự thay đổi Settings. Luồng chẩn đoán trên UART0 chỉ chạy
khi cấu hình PTZ chưa hợp lệ, khởi tạo ngõ vào thành công, đầu ra an toàn khi boot và watchdog sẵn sàng.
JSONL trên USB Native vẫn giữ nguyên. Các số 0 trong PTZ_STATUS khi LOCKED không thay thế phép đo này.

## Chuẩn bị và chạy trên Windows

Cố định tải Z, ngắt nguồn cơ cấu gồm bánh xe, servo, stepper. Kiểm tra dây và mức điện khi đã
ngắt nguồn. Chỉ thử với các tiếp điểm khô đã xác minh giữa từng đầu vào và GND theo pull-up
của bo. Không đưa điện áp nguồn động cơ vào GPIO. Không chạy cùng lúc monitor và công cụ
hướng dẫn trên một cổng. Việc mở USB-to-UART có thể làm bo reset.

Tại thư mục gốc, chạy `pio device list` để xác nhận lại cổng. Trong lần kiểm tra hiện tại,
COM8 là CH343 và COM10 là USB Serial/JTAG. Đóng các chương trình đang giữ cổng.
Khi đã bảo đảm trạng thái chuẩn bị, nạp bản mới một lần rồi chạy công cụ bằng Python của PlatformIO.

```powershell
$env:UV_OFFLINE = "1"
pio run -d firmware/esp32s3 -e n8r2_ptz -t upload --upload-port COM8
& "$HOME/.platformio/penv/Scripts/python.exe" scripts/ptz_limits.py --port COM8
```

UV_OFFLINE dùng cache đã có trên máy này. Công cụ không gửi lệnh xuống bo. Mỗi bước thực hiện
thao tác rồi nhấn Enter, giữ nguyên tới khi có kết quả. Không thao tác thêm lần nào giữa các bước.

| Bước | Thao tác | Mức ví dụ nếu cả hai NC nối GND | Mức ví dụ nếu cả hai NO nối GND |
| --- | --- | --- | --- |
| 1 | Thả cả hai | 00 | 11 |
| 2 | Chỉ giữ MIN | 10 | 01 |
| 3 | Thả MIN | 00 | 11 |
| 4 | Chỉ giữ MAX | 01 | 10 |
| 5 | Thả MAX | 00 | 11 |

Công cụ chấp nhận hai cực tính độc lập. Mỗi lần chỉ kênh tương ứng được đổi mức đúng một lần.
Cần hai bản tin liên tiếp ổn định và nhất quán. Sau năm bước xem JSON trong `data/ptz_limits/`.
PASS xác nhận chuỗi chuyển mức quan sát được trong lần thử, chưa xác minh cơ khí, khả năng
chống đứt dây, vị trí Z hay cho phép chạy. FAIL cần kiểm tra lại thứ tự, dội, chập, đấu chéo,
reset hoặc đứt dây. Mạch NC bị đứt và tiếp điểm mở có thể cùng cho HIGH.
Nếu timeout, kiểm tra cổng, phiên bản đã nạp, log boot limit=OK và tình trạng khóa. Không tự mở khóa.

## Xem thủ công khi đã thoát công cụ

```powershell
pio device monitor -d firmware/esp32s3 -e n8r2_ptz --port COM8 --baud 115200
```

Ví dụ dòng debug, thứ tự MIN rồi MAX cho mọi cặp.

```text
----
PTZ_LIMIT_V1 us=1250000 raw=10 stable=10 edges=1,0
```

Lấy mẫu tối đa 1 kHz, yêu cầu mức liên tục 20 ms, báo tối đa 4 Hz. Dấu ? là đang chờ ổn định.
edges đếm các lần thay đổi sau lọc kể từ khi boot. Khi trễ lấy mẫu từ 20 ms, phải chờ ổn định lại.
Bỏ bản tin khi UART bận. Đây là thời gian cho hiển thị chẩn đoán, không phải hiệu chuẩn an toàn.

Kiểm thử offline bằng `python firmware/esp32s3/test/run_host.py` và `python scripts/check.py`.
Chưa kiểm thử công tắc thật. Giữ khóa PTZ cho tới khi có xác minh phần cứng, nguồn và hiệu chuẩn.
