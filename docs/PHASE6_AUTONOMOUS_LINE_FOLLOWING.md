# PBL6-V2 · Phase 6A và 6B

Phase 6A chạy pipeline và đầu ra PWM mô phỏng. Phase 6B dùng IMX708 và Serial thật ở chế độ khóa. Phase 6C dùng `AUTONOMOUS_LIFTED` và firmware `n8r2_pwm_lifted` khi thử trên giá kê. Sau khi được người vận hành xác nhận, `AUTONOMOUS_FIELD` dùng firmware riêng `n8r2_pwm_field` để thử từng lượt ngắn trên mặt đất. Các chế độ dùng chung bộ lập lệnh thử nghiệm `AUTONOMOUS_OPEN_LOOP_EXPERIMENTAL`.

## Kiến trúc và phạm vi tái sử dụng

| Thành phần | Cách dùng |
| --- | --- |
| Picamera2, Vision và Path Tracking | Tái sử dụng `VisionResult → PathGeometry → Lookahead → Pure Pursuit`. IMX708 320×240, Otsu, gá 200 mm, lệch trước 180 mm, profile `ground-200mm`, lookahead 0,19 m. |
| Bộ lập lệnh `control/autonomous.py` | Lấy tỷ lệ hai setpoint từ Pure Pursuit. Với setpoint hành trình danh định, quy đổi PWM cơ bản là 190. Nếu một bánh vượt 200, giảm đồng thời hai PWM theo cùng hệ số rồi làm tròn. Khi đang `TRACKING` và PWM chuyển động thấp hơn 170, dịch các PWM khác 0 lên và nén chênh lệch nếu cần để giữ thứ tự nhanh/chậm trong dải 170–200. PWM 0 được giữ nguyên. |
| `SerialService`, `SafetyManager`, USB Serial/JTAG | Dry-run dùng `SERIAL_CONNECTED_SAFE` và permit khóa. LIFTED dùng mode `PWM_LIFTED`, chỉ ARM khi Vision còn mới, có lookahead và người vận hành nhập xác nhận. |
| `MotionPermit`, `MotorCommandArbiter`, Motor HAL và Encoder HAL | ESP32 sở hữu chuyển động và telemetry. Profile giá kê Phase 6 dùng PWM 20 kHz 8 bit, cap 200 và đảo chiều hai bánh. GPIO motor 4–9 theo BoardPins N8R2, đường kính bánh 65 mm, trục 130 mm, encoder 20 xung/vòng. Profile Phase 5 giữ PI và khóa `CALIBRATION_PENDING`. |

Planner chặn bánh chạy lùi, dữ liệu cũ hoặc trùng, lỗi camera, mất line, lỗi Serial, thiếu lookahead và confidence thấp. `DEGRADED` chỉ được tính PWM khi còn hình học metric, lookahead và confidence đạt ngưỡng đang dùng của tracker. Khi lệnh giảm tốc thấp hơn sàn 170, planner trả STOP với lý do `degraded_pwm_below_floor`. Mức cơ bản 190, sàn 170 và trần 200 dùng chung cho bộ lập lệnh Phase 6. Dải 170–200 giới hạn chênh lệch PWM hai bánh khi cả hai đang quay, nên cần xác minh lại khả năng vào cua trước thử tải hoặc chạy thực địa. Đầu ra mock có lease 200 ms. STOP thu hồi ARM trong mô phỏng và hồi phục Vision không tự ARM lại.

## Chạy trên máy tính

```powershell
python scripts/phase6_autonomous.py --mode AUTONOMOUS_MOCK --arm-mock --seconds 30
```

Mở preview tại `http://127.0.0.1:8081/`. Chuỗi mặc định là cảnh tạo bằng phần mềm để thử CLI. Dùng `--image FILE.png` nhiều lần để phát PNG thật 320×240. Khi có nhiều ảnh, CLI chuyển cảnh mỗi giây và giữ ảnh cuối tới khi hết thời gian. Bỏ `--arm-mock` nếu chỉ muốn xem PWM dự kiến. `--no-web` tắt HTTP.

## Chạy trên Pi

Dùng môi trường Phase 5 hiện có với Picamera2, OpenCV, NumPy và pyserial. Nếu dự án trên Pi là bản Phase 5, bổ sung ba file:

- `scripts/phase6_autonomous.py`
- `scripts/autonomous_web.py`
- `scripts/camera_debug.py` và `scripts/path_simulate.py` là phụ thuộc của preview. Gói Phase 5 có `path_simulate.py` và thiếu `camera_debug.py`.
- `edge/src/pbl6_edge/control/autonomous.py`

Khởi tạo camera và Vision trước khi mở worker Serial. Lệnh chạy, tunnel và tiêu chí thực địa ở [checklist phần cứng](PHASE6_HARDWARE_VALIDATION.md). Preview tái sử dụng server MJPEG và status JSON, các thao tác vẽ và mã hóa JPEG chạy ở worker riêng với hàng chờ tối đa một frame. Preview có camera/scanlines, mask, centerline/lookahead, heading, curvature, confidence, PWM dự kiến và áp dụng, encoder, Serial, lease và trạng thái dừng. Cổng mặc định bind loopback.

## Contract Phase 6C đã duyệt

Giữ codec và khung Serial V1. Firmware `n8r2_pwm_lifted` từ bản 6.0.2 quảng bá `ol=2,pwm_max=200` trong HELLO DONE. CLI giá kê yêu cầu khớp cả phiên bản và trần PWM. Hai lệnh PWM dùng phiên, boot ID và token theo profile Phase 5:

| Lệnh | Payload và hành vi |
| --- | --- |
| `ARM_PWM` | `confirm=LIFTED` hoặc `confirm=FIELD`, cùng `boot_id=<id>,arm_token=<token>`. Firmware kiểm tra xác nhận khớp bản build và interlock cục bộ. Quyền gắn với phiên hiện tại. |
| `SET_WHEEL_PWM` | `left_pwm=<0..200>,right_pwm=<0..200>,lease_ms=<1..300>`. Hai giá trị là duty không âm. ESP32 kiểm tra phiên, sequence và mode trước khi yêu cầu HAL. |

V1 ACK và DONE tách riêng, cache lệnh trùng giữ deadline cũ. Pi gửi lease 200 ms và heartbeat theo nhịp 100 ms. ESP32 hết hạn heartbeat sau 350 ms. STOP/E_STOP, mất heartbeat/lease, USB hoặc encoder thu hồi permit và đầu ra. ESP32 thực thi timeout độc lập với Pi. Hai PWM bằng 0 cũng thu hồi ARM. Dùng telemetry PWM hiện có để báo đầu ra áp dụng. Mỗi bánh được theo dõi xung khi PWM thực sự được cấp. Nếu trong 2,5 giây liên tục cấp PWM mà bánh thiếu xung, firmware báo `LEFT_STALL` hoặc `RIGHT_STALL` và dừng cả hai. Giám sát này chưa phân biệt ma sát tĩnh với kẹt bánh. Hai bánh đã quay trên giá kê ở PWM `[170,164]`. Hiệu quả của mức 190–200 dưới tải chưa được xác minh.

Profile PWM dùng DriveController, MotionPermit và MotorCommandArbiter. Nhánh này có ARM riêng và từ chối lệnh vận tốc trong phiên ARM PWM. Controller PI và ARM vận tốc hiện có tiếp tục dùng khóa hiệu chuẩn. Vector Python/C++ kiểm tra HELLO capability và framing của hai lệnh mới.

Firmware thử mặt đất `6.0.3-pwm-field` thêm `field=1` vào HELLO DONE. Tên lệnh giữ nguyên, nhưng `ARM_PWM` yêu cầu `confirm=FIELD` với đúng boot ID và token. Firmware giá kê yêu cầu `confirm=LIFTED`. Pi từ chối ARM khi chế độ và capability không khớp. Với FIELD, ESP32 giới hạn **2 giây tính từ ARM** kể cả khi lease và heartbeat vẫn được gia hạn, rồi báo `FIELD_LIMIT` và thu hồi quyền. Camera phải có đường bám `TRACKING` và lookahead hợp lệ. Lệnh dừng hoặc fault vẫn ưu tiên trước. Hết lượt cần `CLEAR_FAULT` và xác nhận ARM mới. Chưa có kết quả chạy thực địa.

[Báo cáo hồi quy Phase 6](PHASE6_REGRESSION.md).
