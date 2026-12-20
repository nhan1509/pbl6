# Phase 4 · Motor và encoder ESP32-S3

Phase 4 dùng firmware N8R2 ở `firmware/esp32s3`. Môi trường `n8r2` kết thúc boot tại `IDLE_LOCKED`. Môi trường `n8r2_bench` dùng cùng HAL và mở console Phase 4 riêng trên UART0. GPIO giữ theo `BoardPins.h`. GPIO4–9 là motor và GPIO39/40 là một đầu vào encoder cho mỗi bánh. Log IR của firmware cũ trên COM9 chỉ nhận diện được ứng dụng cũ, nên cần đối chiếu dây trực tiếp trước khi nạp image N8R2.

Bench vô hiệu hóa đọc IR và HC-SR04 khi boot, giữ các ngõ ra hiện có ở trạng thái an toàn. Console bench cũ vẫn có kiểm thử hồi quy. USB native và giao thức production giữ nguyên, tiếp tục dành cho Phase 5. `DriveController::velocity` và `DriveController::body` là các interface C++ cục bộ cho vận tốc đích.

## Điều khiển và cấu hình

- `MotorCommandArbiter` kiểm tra `DrivePermit` trước khi gọi `MotorDriver`. LEDC dùng 5 kHz và 8 bit trong bench. Profile bench trên giá kê có cap 120/255 và bài thử PWM khởi động 120 → duy trì 100 với lease 800 ms. Khi đảo dấu, ngắt enable, đặt hai chân hướng về thấp và đợi dead time mặc định 20 ms trước khi cấp PWM theo chiều mới. STOP dùng coast, ngắt enable ở cả hai bánh. Chế độ phanh chủ động cần xác minh riêng trên L298N.
- PCNT đếm cạnh lên từng kênh với lọc glitch 1 µs trong bench. Bộ tích lũy IDF vượt cửa sổ phần cứng 32.767 xung. Driver khóa lỗi trước giới hạn signed accumulator. GPIO ISR giữ timestamp và chu kỳ bằng clock microsecond. Snapshot đọc PCNT giữa hai snapshot ISR để bỏ chu kỳ có race hoặc chênh số cạnh bất thường. Hai bánh được lấy mẫu độc lập. Reset mốc đếm hợp lệ khi đã dừng và xung ổn định 500 ms, dùng offset logic.
- Encoder chỉ đo tốc độ theo độ lớn. Hướng ghi trong báo cáo là hướng suy ra từ PWM. Khi tốc độ thấp dùng chu kỳ xung và tuổi cạnh cuối. Cửa sổ đếm mặc định 80 ms được ưu tiên trộn khi có ít nhất ba xung. Bộ lọc dùng thời gian thực giữa hai lần đo. Mặc định xác nhận tốc độ 0 sau 1,5 giây thiếu xung, cần điều chỉnh theo PPR và tốc độ thấp nhất xác minh được.
- Vòng điều khiển 10 ms dùng m/s. Hai bộ PI độc lập cộng feedforward, có bão hòa và anti-windup. Vận tốc tăng/giảm theo ramp. PI reset khi qua zero để đổi chiều hoặc khi STOP/FAULT. Watchdog cục bộ hết hạn lệnh sẽ khóa chuyển động. Task watchdog của ESP32-S3 có timeout 1 giây để reset nếu vòng bench bị treo. Khi vòng điều khiển chạy trễ quá giới hạn cấu hình 50 ms, firmware dừng và báo lỗi.
- Differential drive dùng `vL = v − ωB/2`, `vR = v + ωB/2` với B = 0,130 m và D = 0,065 m. Khi quá giới hạn, scale cả hai bánh cùng hệ số. Bench vòng kín mặc định khóa lùi và quay tại chỗ. Mỗi bánh có kiểm tra stall riêng theo target, PWM đã cấp, thời gian từ xung cuối, chu kỳ xung dự kiến và ramp. Bánh có target 0 được miễn kiểm tra stall. Timeout hữu hạn, tối đa 2,5 giây theo mặc định.

## Bảng hiệu chuẩn

`firmware/esp32s3/include/config/DriveCalibration.h` khai báo cấu hình phiên bản 1. Người vận hành xác nhận mỗi bánh cho 20 xung hiệu dụng/vòng khi quay tay. Với đường kính danh nghĩa 65 mm, mỗi xung tương đương khoảng 10,21 mm theo chu vi bánh. Kp, Ki, ngưỡng PWM phát hiện stall và bảng feedforward cho từng bánh/từng chiều đang chờ đo. Cần ít nhất bốn điểm PWM–vận tốc ổn định cho mỗi bảng sử dụng. Chỉ đặt `calibrationVerified=true` sau khi xác nhận dữ liệu và giới hạn.

| Hạng mục | Trạng thái |
| --- | --- |
| PPR hiệu dụng từ thao tác quay tay | PASS · 20 xung/vòng mỗi bánh theo số đo người vận hành |
| Bảng PWM–vận tốc và PI thực tế | CALIBRATION_PENDING |
| Nguồn, mức tín hiệu, chiều bánh và khóa lúc reset trên xe | HARDWARE_TEST_PENDING |
| Watchdog, STOP, stall và vòng kín trên xe | HARDWARE_TEST_PENDING |

[Thủ tục bench và nghiệm thu](PHASE4_HARDWARE_VALIDATION.md) · [Báo cáo hồi quy](PHASE4_REGRESSION.md).
