# Phase 5 · Tích hợp Serial Raspberry Pi – ESP32-S3

Phase 5 dùng pipeline Vision hiện có với IMX708, profile `ground-200mm` và lookahead 0,19 m. [Hồ sơ hiệu chuẩn Phase 3](PHASE3_PATH_TRACKING.md) · [Số đo bàn giao Phase 4](PHASE4_REGRESSION.md).

`VisionResult → PathGeometry → Lookahead → Pure Pursuit → MotionCommand → SerialService → USB CDC → DriveController → MotorCommandArbiter`.

- `SerialService` chạy worker riêng, tái sử dụng `SerialTransport` và `SafetyManager`. Cổng native được nhận diện bằng VID/PID Espressif `303A:1001` nếu chỉ có một cổng, hoặc đặt rõ bằng `--port`. Read/write dùng thời hạn 0, vòng camera chỉ đăng kết quả mới nhất vào bộ nhớ.
- Mỗi khung vận tốc phải có kết quả hình học theo mét và timestamp còn mới. IMAGE_SPACE, mất line, lỗi camera, frame cũ hoặc lỗi MCU thu hồi lệnh và yêu cầu STOP nếu đã ARM. Pi ngừng gửi khi mất interlock. ESP32 tự dừng khi mất cổng, mất heartbeat, hết lease hoặc lỗi encoder.
- Phase 5 có profile motor 20 kHz, 8 bit, cap PWM 170 và đảo cực riêng cho **cả hai bánh** theo quan sát raw `-170` làm xe tiến. Vận tốc đích dương là tiến. Dữ liệu khai báo có 20 xung/vòng mỗi bánh. Hai điểm PWM 200 của Phase 4 là tốc độ trung bình một giây và chưa đủ để dựng bảng feedforward hoặc chốt PI. Firmware vì vậy trả `CALIBRATION_PENDING` khi thử ARM ở build bench thực.
- `SERIAL_MOCK` mô phỏng encoder, trao đổi lệnh và lỗi. `SERIAL_CONNECTED_SAFE` mở USB để đọc telemetry với motor khóa. `BENCH_INTEGRATION` cần build bench do người vận hành chọn, lệnh `ARM LIFTED` chủ động và điều kiện cục bộ hợp lệ. Cấu hình bàn giao chưa cấp quyền chạy bánh thật.

Log chia khối `PHASE 5 SERIAL INTEGRATION`. Log gắn frame Vision với lệnh phát, ghi ID giao dịch, ACK/DONE/NACK, vận tốc/PWM qua telemetry, số xung encoder, tuổi heartbeat và lease còn lại. [Đặc tả profile Serial V1](PHASE5_SERIAL_PROTOCOL.md).

## Chạy mô phỏng

```powershell
.venv\Scripts\python.exe scripts/phase5_serial.py --mode SERIAL_MOCK --seconds 3
```

Chuỗi mặc định tạo đoạn cua rồi mất line, có thể xem SET_WHEEL_SPEED, encoder mock và STOP trong log. Với PNG thật 320×240, thêm `--image <file.png>`. Replay PNG chỉ có trong mode mock. Để đọc telemetry thật, dùng `SERIAL_CONNECTED_SAFE` theo [quy trình bench](PHASE5_HARDWARE_VALIDATION.md).

[Báo cáo hồi quy Phase 5](PHASE5_REGRESSION.md).
