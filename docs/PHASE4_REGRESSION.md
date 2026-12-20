# Phase 4 · Báo cáo hồi quy

Kiểm thử trên Windows ngày 09/12/2026. Các kết quả dưới đây ghi nhận host test và build. Trạng thái nghiệm thu phần cứng vẫn chờ dữ liệu đo.

| Hạng mục | Trạng thái | Bằng chứng |
| --- | --- | --- |
| Mock motor và interlock | PASS | Giới hạn PWM, đảo chiều có dead time, đảo cực theo cấu hình, khóa khi boot, STOP ưu tiên, hủy quyền khi watchdog hết hạn và từ chối seq cũ. |
| Mock encoder và động học | PASS | Đếm qua cửa sổ PCNT, chặn tràn accumulator, chu kỳ và tuổi cạnh qua vòng timestamp, ước lượng tốc độ thấp, phát hiện 0 và kết hợp cửa sổ đếm khi đủ xung. |
| Mock vòng kín | PASS | Feedforward + PI, anti-windup, ramp, scale hai bánh, một bánh dừng trong cua, stall chỉ ở bánh có đích chuyển động và lỗi đọc encoder dẫn tới STOP. |
| ESP32-S3 Phase 1 / Phase 2A | PASS | `firmware/esp32s3/test/run_host.py` kiểm tra layout 8 MiB, GPIO, NVS, PWM, PCNT, boot, interlock và console bench cũ. |
| Vision Phase 1–3 và contract | PASS | `scripts/check.py` chạy 36 test edge, 5 contract và 4 integration. 14 vector Serial native cùng kiểm tra boot mock ESP32/Uno và interlock bench Uno đều đạt. |
| Build N8R2 và N8R2 bench | PASS | `pio run -d firmware/esp32s3 -e n8r2 -e n8r2_bench` build thành công cả hai môi trường. Bench 4.0.2 dùng 25.360 byte RAM tĩnh và 358.907 byte flash theo PlatformIO. |
| Xuất CSV bench | PASS | Smoke test parser giữ trường chưa đo rỗng, xuất đúng hai bản ghi đối chứng và bảo vệ file đã tồn tại. |
| Đếm encoder thực tế khi quay tay | PASS | Người vận hành xác nhận 20 xung hiệu dụng/vòng cho mỗi bánh. |
| Hết hạn ARM trên bench, nguồn motor ngắt | PASS | Người vận hành xác nhận mục `ARM LIFTED` đạt theo bài thử chờ hết cửa sổ ARM. |
| STOP thu hồi ARM và khóa vòng kín, nguồn motor ngắt | PASS | Người vận hành xác nhận bài thử STOP chặn `MOTOR_TEST` sau ARM và `SET_WHEEL_SPEED` bị từ chối khi chưa hiệu chuẩn. |
| Reset thu hồi ARM, nguồn motor ngắt | PASS | Người vận hành xác nhận bài thử reset khi đang `ARMED`. Waveform ENA/ENB trong lúc reset vẫn chờ đo. |
| Khởi động bench PWM 120 | FAIL trên giá kê ở cấu hình hiện tại | Các lượt 120 → 100 đều ghi 0 xung. Giữ riêng PWM 120 ở 5 kHz khoảng 1.000 ms trên từng bánh vẫn ghi 0 xung, `COMPLETE`, `fault=NONE`. Chưa có đo dạng sóng ENA/ENB tại L298N. Lượt sau cần đối chiếu cùng duty và thời gian giữa 5 kHz và 20 kHz. |
| Đối chiếu tần số bench 5 kHz / 20 kHz | PASS trên mock, chưa khởi động trên giá kê | Bench 4.0.3, bánh trái FWD, PWM 120. Lượt 5 kHz: 1.000.004 µs, 0 xung, `COMPLETE`. Lượt 20 kHz: 1.000.003 µs, 0 xung, `COMPLETE`. Người vận hành xác nhận cả hai lượt bánh đứng yên. Tần số thay đổi riêng không giúp ở PWM 120. Chưa đo dạng sóng thực tại L298N. |
| Đối chiếu PWM 120 / 200 ở 20 kHz | PASS cho quan sát motor trái vòng hở; CALIBRATION_PENDING | Bench 4.0.4, bánh trái FWD. PWM 120: 1.000.004 µs, người vận hành quan sát bánh đứng. PWM 200: 1.000.006 µs, người vận hành quan sát bánh quay mạnh. Cả hai lượt `COMPLETE`, `fault=NONE`. Encoder chưa gắn trong lượt này, nên 0 xung không dùng để tính tốc độ. Mock xác nhận ARM, STOP, timeout và giới hạn bình thường 120. |
| Hai bánh FWD có encoder, PWM 200 ở 20 kHz | PASS vòng hở trên giá kê | Trái: `P4_AB 49740490,LEFT,FWD,20000,200,31,1000001,COMPLETE` → 93 rpm, 0,317 m/s. Phải: `P4_AB 114678610,RIGHT,FWD,20000,200,36,1000000,COMPLETE` → 108 rpm, 0,368 m/s. Bánh bên kia giữ nguyên số xung trong lượt phải. Các vận tốc là trung bình cả lượt, gồm pha tăng tốc, tính với 20 xung/vòng và đường kính danh nghĩa 65 mm. Bánh phải ghi nhiều hơn 5 xung, khoảng 16% so với lượt trái. |
| Hiệu chuẩn PWM–vận tốc và PI trên xe | CALIBRATION_PENDING | Chưa có dữ liệu vận tốc ổn định và thông số PI thực đo. Bánh trái ở PWM 60/255, 5 kHz, 300 ms rung nhẹ và đếm 0 xung. |
| Thử trên ESP32-S3 và L298N thực | HARDWARE_TEST_PENDING | Cần xác nhận điện, waveform enable, encoder thực, timing vòng điều khiển, STOP, reset, watchdog và stall trên giá kê. |

## Quyết định chuyển Phase 5

Ngày 09/12/2026, người dùng chấp thuận giữ nguyên bộ kết quả Phase 4 và chuyển sang **Phase 5 · tích hợp Serial Pi–ESP32-S3**. Mốc bàn giao là encoder 20 xung/vòng ở cả hai bánh, thử vòng hở PWM 200 ở 20 kHz đạt trên giá kê, cùng kết quả xác minh ARM, STOP và reset thu hồi quyền chạy. Kết quả giữ nguyên số đo 31 xung trái và 36 xung phải trong khoảng 1 giây.

Hiệu chuẩn PWM–vận tốc và PI vẫn là `CALIBRATION_PENDING`. Waveform enable khi reset, thử watchdog/stall và vòng kín trên xe vẫn là `HARDWARE_TEST_PENDING`. Phase 5 có thể bắt đầu với tích hợp giao thức và mô phỏng motor bị khóa. Các điều kiện phần cứng vẫn áp dụng trước khi cho xe chạy.

Audit khởi đầu Phase 5 xác định có thể tái sử dụng frame V1 và CRC, `HELLO`, `STOP`, `E_STOP`, `HEARTBEAT` và payload `MANUAL_DRIVE` hiện có (`left_mm_s`, `right_mm_s`, `lease_ms`). Native USB trên N8R2 được dành cho frame máy đọc, UART0 phục vụ log và bench. Cần chốt ngữ nghĩa cấp quyền, cách phân biệt ACK/DONE và thời hạn lệnh giữa hai đầu trước khi thay đổi giao thức hoặc ghép lệnh Vision. [Đặc tả Serial](serial_protocol.md) · [Kế hoạch xác minh trên giá kê](PHASE4_HARDWARE_VALIDATION.md).

Trong lần thử thực tế đầu tiên, bench `4.0.0` trả `MOTOR_IO` khi cập nhật PWM vì lời gọi LEDC yêu cầu fade service. Lệnh `MOTOR_TEST LEFT FWD 24 300` đã được nhận, nhưng kết thúc `FAULT` với 0 xung và 0 PWM trong trạng thái lỗi. Dòng này không dùng để suy ra ngưỡng PWM khởi động. Bench `4.0.1` cập nhật duty trực tiếp qua `ledc_set_duty` và `ledc_update_duty`. Lượt thử trên giá kê với bản sửa tiếp tục là `HARDWARE_TEST_PENDING`.
