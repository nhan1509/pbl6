# Điều khiển Pan, Tilt và Z trên ESP32-S3 N8R2

Profile `n8r2_ptz` trong firmware chính hỗ trợ điều khiển thủ công khi đã tháo tải.
Giữ nguyên Pan GPIO1, Tilt GPIO2, IN1–4 GPIO35/36/37/47, MIN GPIO41, MAX GPIO42.
Hai công tắc COM–NC dùng pull-up, HIGH khi nhấn hoặc hở dây. Giữ nguồn bánh xe tắt.
Boot và arm đều chưa phát xung. Dùng nguồn cơ cấu đã kiểm tra, chung GND và chuẩn bị ngắt nguồn khi cần.

## Nạp và mở CLI

Từ thư mục gốc trong PowerShell, đóng monitor rồi xem cổng bằng `pio device list`.
Ví dụ dưới dùng COM8 của cầu USB–UART để nạp. Thay bằng cổng thực tế.
Cắm cổng USB Native của S3 để điều khiển. CLI tự tìm một thiết bị 303A:1001.
Nếu có nhiều thiết bị, thêm `--port COM10` với số COM Native thực tế. UART0 chỉ dành cho log.

```powershell
$env:UV_OFFLINE="1"
pio run -d firmware/esp32s3 -e n8r2_ptz -t upload --upload-port COM8
& "$HOME/.platformio/penv/Scripts/python.exe" scripts/ptz_control.py
```

Gõ `arm` khi đã xác nhận không tải, nguồn và dây đúng. Nhập từng lệnh và đợi EXECUTED.
ACCEPTED là đã tiếp nhận. Có thể dừng bất kỳ lúc nào. Không cần home để thử góc hoặc bước.

| Lệnh | Tác dụng |
| --- | --- |
| `60 120` | Pan 60°, Tilt 120° |
| `pan 60`, `pan 120`, `tilt 90` | Chọn riêng từng trục |
| `z 720`, `z -720` | Đi tương đối khoảng 10 mm theo chiều dương hoặc âm, tối đa 12960 half-step |
| `cycle 25920` | Đi về MAX trước, đảo khi chạm MAX/MIN, dừng sau tổng 25920 half-step |
| `cycle -25920` | Bắt đầu về MIN |
| `home` | Tìm MIN, lùi 2 mm rồi về MIN chậm |
| `mm 50`, `rel -10` | Đặt Z 50 mm tính từ MIN hoặc giảm 10 mm sau home |
| `preset 60 120 50` | Đặt ba trục sau home |
| `status` | Đọc trạng thái, giới hạn và số lần đảo |
| `stop`, `quit` | Tắt PWM, nhả cuộn dây, bỏ mốc và thu hồi arm. quit thoát CLI |
| `!` hoặc Ctrl+C | Dừng khẩn PTZ và chốt ESTOP |
| `clear` | Xóa lỗi sau khi kiểm tra nguyên nhân và nhả cả hai công tắc. Cần arm lại |

Sau `z` hoặc `cycle`, Z mất mốc và nhả cuộn dây sau khi ổn định. Sau home và lệnh mm,
Z giữ điện để giữ mốc. Servo giữ PWM sau lệnh góc. Dùng stop khi xong. CLI gửi STATUS định kỳ,
mất liên lạc 1 giây làm S3 dừng. Nếu kẹt, rung mạnh hoặc đi sai chiều, ngắt nguồn cơ cấu.

Khi đã arm, S3 tạm ngưng đọc lệnh trong lúc mất tín hiệu USB SOF. Nếu SOF trở lại
trước 30 ms, phiên tiếp tục. Nếu mất liên tục từ 30 ms, S3 thu hồi quyền và chốt
`LINK_LOST`. Bộ đếm `armed_recovered` và `disconnects` trên UART0 giúp kiểm tra kết nối.
Nếu thấy `FAULT LINK_LOST`, kiểm tra cáp USB Native, nguồn và cơ cấu. Mở lại CLI nếu bị ngắt.
Khi `status` trả `MIN=0 MAX=0 stable=1`, gõ `clear`, chờ EXECUTED rồi gõ `arm`.
Không tự mở khóa hoặc phát lại lệnh khi kết nối phục hồi.

## Quy đổi và giới hạn

[PTZConfig.h](../include/config/PTZConfig.h) dùng 6480 bước toàn phần trên 180 mm trong khoảng 20 giây theo số đo Arduino.
[Stepper.cpp](https://github.com/arduino-libraries/Stepper/blob/master/src/Stepper.cpp) dùng bốn pha với bốn chân.
Driver S3 dùng tám pha, do đó 36 bước toàn phần/mm tương ứng 72 half-step/mm.
Tốc độ mục tiêu 648 half-step/s tương ứng 9 mm/s. Tăng giảm tốc và đảo chiều sẽ làm thời gian thực khác đi.
Chiều dương dự kiến đi về MAX theo thứ tự IN1, IN3, IN2, IN4 trong sketch Arduino.
Khi ở MAX, dùng chiều âm để rời công tắc trước khi home. Nếu đang ở MIN, dùng chiều dương.
CYCLE giới hạn mỗi chặng 12960 half-step. Mất tín hiệu nhả sau 256 half-step khi rời công tắc sẽ gây lỗi.
Không chạy vào limit đang nhấn. Z theo mm có miền lệnh 0–180, công tắc thực vẫn ưu tiên.

Góc 0–180° là giá trị đặt danh định theo 1000–2000 µs ở 50 Hz. Lệnh đầu bắt đầu từ 1500 µs.
Chưa hiệu chuẩn góc, chiều và hành trình trên S3. Không dùng với tải hoặc tự động chụp.
[JSONL v1.1](../../../contracts/ptz_jsonl_v1.md) giữ riêng quyền xe và PTZ, dùng chung USB Native.
