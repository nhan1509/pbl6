# Phase 5 · Xác minh Pi–ESP32-S3

**PASS** cho bài ổn định Serial 60 giây ở chế độ khóa với firmware 5.0.3. **HARDWARE_TEST_PENDING** cho các phép thử khi cấp quyền chuyển động. Dùng USB native ESP32-S3 cho giao thức và UART0 cho boot log. Giữ xe kê chắc, xác minh nguồn, dây và mức enable theo hồ sơ Phase 4. [Kết quả hồi quy](PHASE5_REGRESSION.md) · [Kiểm tra phần điện và giá kê](PHASE4_HARDWARE_VALIDATION.md).

Trên Pi 4 đang thử, dùng cổng USB màu đen đã xác nhận hoạt động và đường dẫn `/dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_10:BD:A3:62:57:9C-if00`. Đây là cấu hình đã thử trên bộ thiết bị hiện tại.

## 1. Build và kết nối ở chế độ khóa

```powershell
python scripts/check.py
python firmware/esp32s3/test/run_host.py
pio run -d firmware/esp32s3 -e n8r2 -e n8r2_serial_bench -e n8r2_bench
```

`n8r2` chạy profile Serial và luôn từ chối ARM. `n8r2_serial_bench` dùng cùng HAL và profile Serial, có quyền yêu cầu ARM khi đủ hiệu chuẩn và liên động. `n8r2_bench` giữ console Phase 4. Chọn đúng image và cổng trước khi người vận hành nạp thủ công với tải đã ngắt.

Từ thư mục dự án trên Pi, dùng venv có pyserial. Cổng bên dưới là ví dụ. Có thể bỏ `--port` khi chỉ có một USB native Espressif.

```bash
.venv-vision/bin/python scripts/phase5_serial.py --mode SERIAL_CONNECTED_SAFE --port /dev/ttyACM0 --seconds 20
```

Kỳ vọng `HELLO` có ACK và DONE, telemetry ở trạng thái khóa, target và PWM hai bên bằng 0. Quay tay từng bánh và kiểm tra kênh encoder tương ứng. Lưu log.

## 2. Tiêu chí thử với motor bị khóa

| Tác vụ | Kỳ vọng |
| --- | --- |
| Chạy `BENCH_INTEGRATION` 60 giây với nguồn motor tắt, không ARM | Một HELLO DONE, không timeout hay nối lại, đóng cổng bình thường. Đã đạt với bản 5.0.3. |
| Rút USB rồi cắm lại | Pi mở phiên mới, trạng thái về khóa, target/PWM vẫn bằng 0. |
| Reset MCU khi chương trình Pi đang chạy | Boot mới có `boot_id` mới, Pi handshake lại và vẫn khóa. Đã đạt với bản 5.0.3. |
| Thêm `--camera` và che line bằng nền trắng rồi bỏ tấm che | Log `vision_state` chuyển sang `LOST` rồi xác nhận thấy lại line. Giữ cáp CSI trong suốt lượt thử. Đã đạt với 5.0.3 và CLI cập nhật trong `BENCH_INTEGRATION` khi xe đang khóa. |
| Build bench, yêu cầu `ARM LIFTED` với hiệu chuẩn bàn giao | ESP32 trả `ERR code=CALIBRATION_PENDING` và hai bánh ở 0. |
| Gửi `E_STOP`, sau đó `CLEAR_FAULT` ở chế độ khóa | ESP32 trả ACK và DONE cho từng lệnh. Telemetry báo lỗi `E_STOP` rồi trở về `LOCKED` với lỗi `NONE` sau `CLEAR_FAULT`. Các mẫu đối chiếu đều có PWM hai bánh bằng 0. Đã đạt với bản 5.0.3. |

## 3. Điều kiện cho thử tải

Cần dữ liệu feedforward và PI đã xác minh, đo waveform enable khi reset, interlock, STOP khẩn cấp và watchdog trên giá kê. Chỉ chọn `BENCH_INTEGRATION` khi người vận hành chủ động kiểm tra đã kê bánh và gõ `ARM LIFTED` sau khi kết nối. Theo dõi UART0 và giữ công tắc cắt tải trong tầm tay. Kết quả heartbeat/lease, lỗi encoder và thử dừng trên xe thật sẽ được bổ sung sau khi có bằng chứng đo. Phase 5 hiện đóng ở phần tích hợp giao thức và mô phỏng.
