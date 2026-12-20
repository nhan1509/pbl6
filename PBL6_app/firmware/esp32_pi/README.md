# Firmware ESP32 ghép Raspberry Pi cho app PBL6

Bản độc lập dựa trên `autonomous_car` commit `f60f2e5c7d4a452eb213bc24adab47a0a65a4eff`.
Lớp giao tiếp tham khảo bản ghép Pi đã có trong lịch sử repo, commit
`8b947c0bfbfb0d8ca5804ae6ce673bad2b8aed76`. Xem `SOURCE_PROVENANCE.json`.
Không thay thế code trong repo GitHub hoặc chương trình đang chạy trên Pi.

## Thay đổi

- Mặc định giữ PWM hai bánh bằng 0 khi khởi động; chờ Pi HELLO và encoder đứng yên ít nhất 200 ms.
- Nhận `PI id HELLO`, `HOLD`, `RUN pwm`, `CAP pwm`, `PI 0 HB`, `PI 0 STATUS` ở 115200 baud.
- STATE trả đúng ticket/held/quiet/fault/mode/encoder mà adapter XeESP32 trên Pi đang đọc.
- RUN/CAP chỉ nhận PWM 90..100. Lệnh RUN cần ticket mới, phiên đã HELLO, đang giữ dừng và QUIET.
- HOLD ưu tiên dừng kể cả ticket cũ/0. Mất heartbeat quá 800 ms chốt lỗi và giữ dừng;
  có heartbeat trở lại không tự chạy. Phiên lỗi cần kiểm tra rồi reset ESP32 để bắt tay phiên mới.
- Chế độ Pi khóa lệnh A/F/B/L/R và đổi tốc độ Serial cũ. S/M vẫn dừng và chốt lỗi; D/E vẫn đọc được.
- Thuật toán dò line, né vật cản, encoder và GPIO được giữ từ autonomous_car.
  Lớp MotorDriver chỉ thêm giữ dừng và giới hạn PWM theo Pi. Lỗi ABORT của controller vẫn dừng xe.
- Dòng khởi động nhận diện bản này: `PBL6_PI_BRIDGE_APP_V1`.

## Build trên laptop

Tại `D:\PBL6_app`:

```powershell
$env:PLATFORMIO_CORE_DIR = 'D:\PBL6_app\build\platformio-core'
.\build\esp32-build-tools\Scripts\python.exe -m platformio run -d .\firmware\esp32_pi -e esp32devkit_v1
```

Board/core giữ nguyên ESP32 DevKit V1, pioarduino 55.03.33 / Arduino ESP32 3.3.3.
`platformio.ini` bật `PBL6_PI_CONTROL_ENABLED=1`. Nếu tự dùng cờ 0 thì quay lại hành vi
độc lập A/S; bản đó không đáp ứng giao thức Pi và không dùng cho app.

## Kiểm thử trên máy tính

```powershell
.\backend\.venv\Scripts\python.exe .\firmware\esp32_pi\test\verify_original.py
.\build\firmware-tools\Scripts\python.exe .\firmware\esp32_pi\test\run_host_tests.py --zig
```

Linux có g++ có thể chạy `python3 test/run_host_tests.py` từ project firmware.
Test bao gồm controller độc lập, lớp Pi, parser Serial thật có phân mảnh,
watchdog/QUIET/lỗi encoder, né và ABORT, liên kết production main.cpp, và adapter Python
giao tiếp firmware C++ qua pipe. Camera/GPIO/Serial vật lý được thay bằng fixture trong test;
test không gọi backend thật, không gửi dữ liệu mô phỏng vào app và không mở motor.

## Nạp và kiểm tra trên xe

Chưa tự nạp firmware vào bo. Giữ bản firmware cũ để có thể quay lại.
ESP32 hiện cắm trên Pi: không dùng COM của laptop để nạp nhầm thiết bị.
Dừng chương trình Pi/Serial Monitor trước khi nạp; nạp đúng ESP32, không nạp Uno.
Ngắt nguồn động lực hoặc kê bánh trong lần xác nhận đầu tiên.

Nếu chuyển dây USB ESP32 từ Pi sang laptop, xem COM trong Device Manager rồi chạy từ
`D:\PBL6_app` (thay COM7 bằng cổng thật):

```powershell
.\firmware\esp32_pi\flash-from-laptop.ps1 -Port COM7
```

Script chỉ chấp nhận bridge CP2102 VID/PID 10C4:EA60 đúng loại đang thấy trên Pi,
build lại, đọc sao lưu toàn bộ flash vào `build/esp32-backups/`, rồi mới upload.
Nếu sao lưu lỗi thì không ghi firmware. Chưa chạy script này khi chưa cắm đúng ESP32.
Sau khi nạp xong chuyển lại dây USB về Pi.

Sau khi nạp, chạy lại đúng chương trình Pi đang dùng với khóa app. Pi phải đi từ BOOT sang IDLE,
trả `xe_san_sang: true`, `esp32` có STATE với held/quiet=true và fault=false.
Nếu còn HOLD timeout, kiểm tra đúng firmware trên bo, cổng Serial và không có tiến trình khác giữ cổng.
Không thay đổi ngưỡng/cờ hiệu chỉnh để bỏ qua lỗi giao thức.

Ghép firmware này chưa thay việc xác nhận gốc Z hoặc hiệu chỉnh dừng tại trạm.
Không bấm bắt đầu chuyến cho tới khi điều kiện phần cứng được kiểm tra.
