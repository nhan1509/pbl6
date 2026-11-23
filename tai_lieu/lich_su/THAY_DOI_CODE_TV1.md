# Bảng đối chiếu code xe TV1 với ZIP gốc

Camera hiện hành: CSI nhận trạm; USB chụp lá. Lần đổi camera này không sửa thêm firmware ESP32. Bảng dưới gồm toàn bộ thay đổi tích hợp trước đó so với ZIP xe gốc.

9 file gốc giữ nguyên byte; 1 file gốc thay đổi.

| File gốc | Kết quả |
|---|---|
| `esp32_line_3sensor_ultrasonic_avoid/CONTROL_REVIEW.md` | Giữ nguyên byte |
| `esp32_line_3sensor_ultrasonic_avoid/ENCODER_MONITOR.md` | Giữ nguyên byte |
| `esp32_line_3sensor_ultrasonic_avoid/README.md` | Giữ nguyên byte |
| `esp32_line_3sensor_ultrasonic_avoid/RobotTypes.h` | Giữ nguyên byte |
| `esp32_line_3sensor_ultrasonic_avoid/SONAR_FILTER_NOTES.md` | Giữ nguyên byte |
| `esp32_line_3sensor_ultrasonic_avoid/esp32_line_3sensor_ultrasonic_avoid.ino` | Đã sửa |
| `tests/esp32_avoid/Arduino.h` | Giữ nguyên byte |
| `tests/esp32_avoid/encoder_monitor.cpp` | Giữ nguyên byte |
| `tests/esp32_avoid/prototype_order.cpp` | Giữ nguyên byte |
| `tests/esp32_avoid/test.cpp` | Giữ nguyên byte |

## File thêm trong vùng code xe / test

- `esp32_line_3sensor_ultrasonic_avoid/giao_tiep_pi.h`
- `esp32_line_3sensor_ultrasonic_avoid/giao_tiep_pi_impl.h`
- `tests/esp32_avoid/pi_protocol.cpp`

## Các chỗ sửa trong .ino

| Vị trí | Thay đổi | Mục đích |
|---|---|---|
| Đầu file | include giao_tiep_pi.h | Khai báo cờ và giao thức Pi |
| applyMotorPWM() | Chặn PWM khi held/fault, áp piSpeedCap | Không nhánh motor nào vượt quyền Pi |
| Trước control() | include giao_tiep_pi_impl.h | Nạp xử lý giao thức |
| control() | piBeforeControl() trước updateControl() | Watchdog/HOLD/vật cản ưu tiên |
| handleCommand() | Chặn lệnh điều khiển cũ trong PI mode, giữ D/E | Tránh tranh quyền chạy |
| pollSerialCommands() | piHandle() trước parser cũ | Dùng chung một parser Serial |

## Hàm mới trong giao_tiep_pi_impl.h

| Hàm | Tác dụng |
|---|---|
| piHandle() | HELLO, HB, STATUS, HOLD, RUN, CAP; kiểm tra ticket và quyền chạy |
| piHold() | Giữ dừng và ghi mốc encoder |
| piQuiet() | Xác nhận encoder yên đủ thời gian |
| piBeforeControl() | Chốt lỗi khi mất HB, dừng bất thường hoặc vật cản |

FOLLOW_LINE, PD, encoder và bộ lọc siêu âm không được viết lại. Trong PI mode, vật cản gây HOLD/fault thay vì tự vòng qua; thuật toán né cũ vẫn giữ cho PI_CONTROL_ENABLED=0. Mặc định PI mode phải bắt tay với Pi mới được chạy.

Patch nguyên văn: patches/doi_chieu_xe_TV1.patch.
