# ESP32-S3 bench Phase 2A

Hồ sơ lịch sử của console Phase 2A. Môi trường `n8r2_bench` hiện build console motor/encoder Phase 4. Xem [thủ tục hiện hành](../../../docs/PHASE4_HARDWARE_VALIDATION.md).

Console bench chạy trên UART0 qua cổng **USB-to-UART**. Cổng USB native dành cho Pi. Kê và cố định xe để **cả hai bánh rời mặt đất**. Ngắt nguồn tải khi đấu dây hoặc nạp. Kiểm tra jumper ENA/ENB đã tháo, pull-down ngoài, GND chung và mức 3,3 V ở ngõ vào S3. Giữ công tắc ngắt nguồn motor trong tầm tay. Servo và Z không cần cấp nguồn khi thử. [Sơ đồ GPIO](GPIO_MAPPING.md)

## Nạp và mở monitor

Từ thư mục gốc, dùng `COM8` nếu `pio device list` còn hiển thị bridge UART của S3 ở cổng đó. Đối chiếu bằng thao tác rút/cắm cổng UART của **S3**. Đóng monitor cũ trước khi nạp.

```powershell
pio device list
pio run -d firmware/esp32s3 -e n8r2_bench -t upload --upload-port COM8
pio device monitor -d firmware/esp32s3 -e n8r2_bench --port COM8 --baud 115200 --echo --eol LF
```

Nhấn RESET nếu đã bỏ lỡ boot log. Đọc `3.0.0-phase2a-bench`, `IDLE_LOCKED` và `mode=BENCH motor=LOCKED`. Gõ một lệnh mỗi dòng rồi Enter. Monitor chạy không dùng bộ lọc `send_on_enter`, nên phím `!` đến ngay khi nhấn. Sau `!`, nhấn Enter để kết thúc dòng bị hủy.

## Danh sách lệnh

| Lệnh | Tác dụng |
|---|---|
| `HELP` | Danh sách cú pháp. |
| `STATUS` | Mode, trạng thái motor, NVS, geometry, lookahead, polarity và giới hạn test. |
| `LINE_READ` | Raw, normalized, từng GPIO, phân loại và offset nếu hợp lệ. |
| `LINE_POLARITY HIGH` / `LINE_POLARITY LOW` | Chọn mức đen trong RAM của phiên bench. |
| `LINE_MONITOR ON` / `LINE_MONITOR OFF` | Bật/tắt đọc line định kỳ 250 ms. |
| `ENCODER_READ` | Xung tích lũy, xung từ lúc đặt mốc, mm danh nghĩa và lỗi snapshot PCNT. |
| `ENCODER_RESET STILL` | Đặt mốc hiển thị khi DISARM và hai count ổn định ít nhất 500 ms. Chỉ gửi sau khi xác nhận bánh đứng yên. |
| `ENCODER_MONITOR ON` / `ENCODER_MONITOR OFF` | Bật/tắt đọc encoder định kỳ 250 ms. Chỉ một monitor chạy mỗi lần. |
| `LIMIT_READ` | Raw và active của Z_MIN/Z_MAX theo COM–NC, INPUT_PULLUP và active HIGH. |
| `MOTOR_ARM LIFTED` | Xác nhận hai bánh đã kê. Cấp cửa sổ 5 giây cho đúng một lần thử khi monitor đã tắt. ARM chưa cấp PWM. |
| `MOTOR_TEST LEFT FWD 80 300` | Thử bánh trái, hướng lệnh tiến, duty 80/1023 trong 300 ms. Chọn `LEFT`/ `RIGHT`, `FWD`/ `REV`, duty 1–255, thời gian 1–1000 ms. Các số ví dụ là yêu cầu thử, không phải mức tối ưu đã đo. |
| `MOTOR_DISARM` | Dừng motor và thu hồi quyền thử. |
| `STOP` hoặc `!` | Dừng motor và monitor. STOP có ưu tiên xử lý khi đang chạy. `!` ngắt cả khi đang gõ một dòng chưa hoàn chỉnh. |

## Trình tự thử

1. **Line.** Giữ nguồn tải ngắt. Dùng trắng/đen cho từng mắt, chốt mức đen quan sát được rồi kiểm tra `0110` hoặc cụm ngang `1111`. Lưu raw/normalized, offset và bề mặt thử. [Chi tiết line](LINE_CALIBRATION.md)
2. **Encoder.** Quay từng bánh bằng tay, dùng mốc vật lý để đếm vòng và log total/run. So sánh hai bánh ở cả hai chiều. Bench hiển thị khoảng cách danh nghĩa không dấu. [Chi tiết encoder](ENCODER_CALIBRATION.md)
3. **Limit.** Đấu COM về GND và NC về GPIO41/42 theo từng công tắc. Gõ `LIMIT_READ` khi cả hai thả, nhấn lần lượt từng cái và thử dây hở khi tải đã ngắt. Kỳ vọng LOW/INACTIVE khi đóng, HIGH/ACTIVE khi mở. Với dây NC, nhấn và tuột dây cùng biểu hiện mạch hở.
4. **Motor.** Cố định khung xe, tải PTZ ngắt, tắt monitor và cấp nguồn motor. Thử `MOTOR_TEST LEFT FWD 80 300` trước ARM và kiểm tra console báo `ERR NOT_ARMED`. Sau mỗi ARM riêng, gửi test ngắn một bánh, quan sát bánh còn lại và hướng thật. Tăng dần duty trong giới hạn 255 để ghi mức đầu tiên bánh bắt đầu quay. Nếu bánh vẫn đứng ở giới hạn bench, ngắt nguồn và kiểm tra nguồn, cầu H, tải và dây. Ghi riêng ngưỡng hai bánh ở hai chiều.
5. **Dừng.** Xác nhận lệnh test tự kết thúc với `TEST_TIMEOUT` và `LOCKED`. Lặp một test rồi gửi `STOP` hoặc nhấn `!` trong lúc chạy để kiểm tra dừng ưu tiên. Nếu bánh không dừng như dự kiến, cắt nguồn motor ngay. Timeout phần mềm phụ thuộc firmware tiếp tục chạy, và bánh có thể còn trớn sau khi disable.
6. **Kết thúc.** Ngắt nguồn motor, thoát monitor bằng Ctrl+C, nạp lại `pio run -d firmware/esp32s3 -e n8r2 -t upload --upload-port COM8` rồi kiểm tra production báo `IDLE_LOCKED`.

Khi gửi kết quả, kèm log STATUS, raw line từng mắt trên trắng/đen, xung từng vòng bánh, limit thả/nhấn/hở, duty khởi động và hướng thật của từng bánh, cùng log STOP và timeout. Phase 2B chờ các dữ liệu này.
