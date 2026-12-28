# Phase 9.3.2 — Thử Pan SG90 không tải

## Bằng chứng đầu vào

Bản ghi tại máy `data/ptz_limits/20261213T151839128930Z.json` của Phase 9.3.1 đạt PASS.
Khi thả cả hai, nhấn MIN, thả MIN, nhấn MAX rồi thả MAX, mức ổn định lần lượt là
00, 10, 00, 01, 00. Số cạnh cuối là (2, 2). Trên bo này cả hai nhả LOW, tác động HIGH.
Phép thử không xác nhận mốc cơ khí Z. Người vận hành đã xác nhận Pan là SG90 loại thường,
đã tháo tải và kiểm tra nguồn, GND chung cùng đường tín hiệu GPIO1.

[SG90 data sheet](https://robu-prod-media.s3.ap-south-1.amazonaws.com/uploads/2017/09/sg90_datasheet.pdf)
cho giá trị tham khảo 50 Hz và xung giữa 1500 µs. [PanBenchConfig.h](../include/config/PanBenchConfig.h)
giới hạn thử 544–2400 µs, thay đổi tối đa 1856 µs mỗi lệnh. Quy ước danh nghĩa 0–180° ứng với 544–2400 µs. Bản thử tăng hoặc giảm tối đa 20 µs mỗi chu kỳ,
giữ 50 Hz. Servo tự quyết định tốc độ cơ học. [Tower Pro](https://towerpro.com.tw/product/sg90-analog/)
công bố thông số tốc độ cho mẫu SG90 Analog, chưa đo tốc độ của servo trên bo này.
Cần nạp lại firmware Pan nếu trước đây dùng bản giới hạn 60–120°. Chỉ thử khi đã xác minh servo phù hợp dải xung này. Vị trí ban đầu chưa biết, servo có thể quay
ngay khi nhận xung giữa. Không dùng với servo quay liên tục. Không suy ra góc tuyệt đối từ các xung.

## Thao tác trên Windows

1. Cố định thân servo, tháo liên kết cơ khí, để trục tự do. Ngắt nguồn cơ cấu khi nạp. Đóng monitor.
   Cả hai limit phải nhả. Xác nhận lại cổng CH343 bằng `pio device list`.
2. Từ thư mục gốc, nạp riêng profile Pan bằng các lệnh dưới đây. Profile này thay firmware
   đang chạy trên bo cho tới lần nạp tiếp theo. Khi nạp xong, chỉ cấp nguồn nhánh Pan đã kiểm tra.
   Giữ nguồn bánh xe và Z ngắt trong suốt phép thử.

```powershell
$env:UV_OFFLINE = "1"
pio run -d firmware/esp32s3 -e n8r2_pan_bench -t upload --upload-port COM8
```

3. Chạy công cụ. Cổng COM8 có thể làm reset bo khi mở. Trước khi xác nhận, công cụ chỉ gửi STATUS.

```powershell
& "$HOME/.platformio/penv/Scripts/python.exe" scripts/ptz_pan.py --port COM8
```

4. Gõ **y** và Enter một lần để bắt đầu. Nhập khác hoặc Enter trống để hủy.
   Khởi tạo ở giữa (1472 µs), rồi thử 0° (544 µs) và 180° (2400 µs). Mỗi nấc chỉ gửi khi nấc trước
   đã có phản hồi DONE. Kết thúc bằng STOP. Không cần nhập số hay xác nhận theo đồng hồ.
   Ctrl+C trong phiên yêu cầu ngắt khẩn. Nếu rung mạnh, kẹt, nóng, quay liên tục hoặc mất phản hồi,
   ngắt ngay nguồn Pan độc lập. Không chờ timeout hay dựa vào UART để bảo vệ phần cứng.
5. Khi công cụ báo PWM tắt, kiểm tra JSON trong `data/ptz_pan/`. PWM tắt không ngắt nguồn điện.
   COMMANDS_COMPLETED xác nhận xong chuỗi lệnh và STOP. Không có phản hồi vị trí.
   Nếu FAULT hoặc ESTOP, ngắt nguồn servo và kiểm tra nguyên nhân trước khi reset bo.
   Khi firmware đã báo STOP hoặc STATUS với lỗi chốt và PWM tắt, script giữ nguyên lỗi và ghi
   firmware_state cùng firmware_reason. Việc mở lại COM8 không đảm bảo xóa ESTOP. Sau khi kiểm tra,
   nhấn RESET/EN trên bo khi nguồn servo đã ngắt. Cần nạp đúng bản firmware cho hai góc trước khi chạy script.
6. Khi kết thúc thử, ngắt nguồn cơ cấu. Để trở lại firmware PTZ khóa của Phase 9.3.1, nạp lại
   `pio run -d firmware/esp32s3 -e n8r2_ptz -t upload --upload-port COM8`.

## Cách hoạt động

[BenchMain](../src/bench/BenchMain.cpp) dùng chung boot an toàn, watchdog và TX UART0 có giới hạn.
Profile n8r2_pan_bench chỉ tạo [PanConsole](../src/bench/PanConsole.h) và PanPermit. Không tạo
DriveController, không chạy MotionLink, không phục vụ JSONL trên COM10. Các firmware khác giữ nguyên
giao thức và điều kiện cấp quyền. Không ghi NVS hoặc thay đổi PTZConfig.h.

Console cục bộ dùng COM8 115200 8N1, LF. Không mở terminal và công cụ Python đồng thời.

| Lệnh | Tác dụng |
| --- | --- |
| STATUS | Đọc trạng thái, không gia hạn thời gian |
| ARM PAN | IDLE → ARMED khi boot đạt và cả hai limit LOW liên tục 50 ms. Chưa có PWM |
| PAN 1472 | Lệnh đầu bắt buộc tại giữa, sau đó cho phép PAN với số µs trong giới hạn |
| STOP | Nhả PWM và về IDLE nếu đang hoạt động. Không xóa lỗi |
| ! hoặc ESTOP | Chốt ESTOP. Firmware nhận ký tự ! ngay cả khi dòng chưa kết thúc |

ACCEPTED → RAMPING → SETTLING → HOLDING/DONE. Mỗi 20 ms cập nhật tối đa 20 µs, chờ 800 ms sau
xung cuối. DONE chỉ xác nhận chuỗi lệnh. Chỉ một lệnh đang chạy, không tự thử lại. Chốt lỗi khi
limit HIGH, lệnh sai trong phiên, quá hạn, lỗi I/O hoặc PWM. Mất cáp UART không được phát hiện
tức thì, firmware ngắt PWM theo hạn 10 giây từ lệnh điều khiển cuối. Không để thiết bị chạy không giám sát.

## Kiểm thử không cần bo

```powershell
python firmware/esp32s3/test/run_host.py
.venv/Scripts/python scripts/check.py
```

Test HAL giả kiểm tra PWM Pan, trạng thái khởi động, thời gian, lỗi, hai limit và cấm đầu ra khác.
Test tích hợp chạy công cụ Python với bản tin của C++ mock. Cần quan sát thực tế trước khi chốt trung
tính, chiều tăng góc và giới hạn lắp ráp. Không tự động chuyển sang Tilt hoặc thử Z.
