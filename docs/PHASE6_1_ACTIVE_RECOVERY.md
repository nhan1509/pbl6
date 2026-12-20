# PBL6 Phase 6.1 – Active Line Recovery & Tight Corner Escape

## 1. Source code audit và kết luận

Profile FIELD hiện hành chạy 320×240, IMX708, Otsu, chín scanline, adaptive lookahead danh định 0.190 m, gá cao 230 mm và vươn trước trục 210 mm. `VisionPipeline`, `LineTracker`, `PathTracking`, `AutonomousController` và `SerialService` chạy ở Pi. `MotionLink`, `DriveController`, `MotorCommandArbiter`, `MotorDriver` và encoder ở ESP32. Mission/PTZ, classifier marker legacy, watchdog và GPIO tiếp tục dùng cấu hình hiện có. Frame 395 có một scanline NORMAL và line bị cắt mép. Một STOP thu hồi ARM khiến Pi không thể tự cấp PWM nữa. Pivot cũ vận hành bằng từng PWM có dấu do Pi quản lý. Cấu trúc mới tiếp quản trước STOP khi còn ARM hợp lệ và có đường đi gần nhất đáng tin cậy.

`DriveCalibration` đặt `pwm.inverted={true,true}` và 20 xung/vòng đã được người vận hành xác nhận trước đây. PWM logic dương là tiến, điện âm ở cả hai bánh; PWM logic âm là lùi, điện dương. `MotorDriver` giữ dead time 20 ms và `MotorCommandArbiter` vẫn sở hữu đầu ra. Encoder đơn kênh chỉ cung cấp độ lớn và số xung, do đó không xác minh dấu vận tốc hay góc tuyệt đối. Profile FIELD hiện không phát sự kiện START/STATION/END bằng camera. Classifier legacy và counter không bị thay đổi, nhưng xác nhận station thực tế khi recovery là BLOCKED đến khi tích hợp marker vision/mission. Guard marker bảo thủ chặn recovery nếu mask nghi ngờ vạch ngang, không tạo sự kiện marker mới.

## 2. Kiến trúc và file

| File | Trách nhiệm |
|---|---|
| `edge/src/pbl6_edge/control/active_recovery.py` (mới) | LastValidPath, lịch sử 20 frame, bỏ frame lỗi/marker, đồng thuận hướng, điều kiện request, xác nhận frame mới |
| `edge/config/phase6_recovery.json` (mới) | Chính sách Pi mặc định `enabled=false`, hướng và confidence, tuổi dữ liệu, cấu hình ước lượng encoder |
| `edge/src/pbl6_edge/communication/serial_service.py`, `motion_mock.py` | Serial V1 profile 5, slot request/update, quyền sở hữu MCU, STOP ưu tiên, tích hợp giả lập |
| `scripts/phase6_autonomous.py`, `scripts/autonomous_web.py` | Chạy camera, request trước STOP, Dry Run read-only, log và overlay, reset tracker/EMA khi hoàn tất |
| `firmware/esp32s3/include/config/RecoveryConfig.h` (mới) | Thông số vận hành và giới hạn cứng của MCU |
| `firmware/esp32s3/src/control/RecoveryController.h` (mới) | State Machine không blocking, encoder, timeout, retry, PWM |
| `firmware/esp32s3/src/control/DriveController.h/.cpp` | Tiếp quản motor, zero hold, PWM nội bộ giới hạn 180–200, trả quyền và reset PI |
| `firmware/esp32s3/src/communication/MotionLink.h/.cpp`, `include/common/Version.h` | Capability `ol=5`, phiên/CRC/dedupe, trạng thái, lỗi, khóa và watchdog |
| `scripts/phase6_recovery_bench.py` (mới), `scripts/phase6_pivot_bench.py` | Kiểm thử giá kê có xác nhận thủ công; PWM pivot legacy được nâng min lên 180 |
| `edge/tests/test_active_recovery.py`, `test_phase5_serial.py`, `test_phase3_path_tracking.py`, `firmware/esp32s3/test/phase4_test.cpp`, `tests/contract/serial_vectors.tsv` | Kiểm thử logic, tích hợp và codec mới |
| `docs/PHASE5_SERIAL_PROTOCOL.md` | Hợp đồng Serial V1 đã được người vận hành duyệt |

Pi giữ history TRACKING hợp lệ tối đa 20 frame, dùng tối đa 10 frame gần nhất trong một giây. Direction yêu cầu ít nhất ba frame đồng thuận và tỷ lệ 70%, dựa trên heading có dấu dương trái. Mỗi request gắn ID frame và `rid`, camera/encoder/serial phải mới, không có fault hay marker nghi ngờ, xe đã ARM và đang chạy. Pi không gửi PWM tracking khi MCU sở hữu quyền. Trong recovery, Vision tiếp tục cập nhật tới MCU tối đa mỗi frame mới một lần. E_STOP, STOP, watchdog, heartbeat và lỗi phần cứng có ưu tiên. Không tự xóa STOP lock.

## 3. State Machine

| Trạng thái | Điều kiện chuyển tiếp |
|---|---|
| TRACKING | Planner có STOP phục hồi được + lịch sử, encoder, Vision còn hiệu lực → RECOVERY_REQUEST |
| DEGRADED_CONFIRM | MCU dừng, xác nhận tối đa 300 ms; nếu năm frame đã căn chỉnh thì hoàn tất sớm |
| RECOVERY_PREPARE | PWM 0, chờ 150 ms trước mỗi chu kỳ |
| RECOVERY_REVERSE | Bánh trong PWM -200, bánh ngoài 0; mục tiêu 5 xung, giới hạn 7 xung, timeout 1,5 s |
| RECOVERY_VERIFY | PWM 0 trong 150 ms trước khi tiến; kết thúc sớm nếu 5 frame đã căn chỉnh |
| RECOVERY_FORWARD | Hai bánh PWM 180, mục tiêu 4 xung/bánh, giới hạn 6 xung, timeout 1 s; cho phép bước tìm line hữu hạn với Vision mới |
| RECOVERY_ALIGN | PWM 0, 5 frame liên tiếp với heading ≤0.25 rad, lateral của target ≤25 mm, timeout 500 ms |
| RECOVERY_COMPLETE | PWM 0, xóa lệnh và PI history, MCU trở lại ARMED; Pi xóa EMA/path history và dùng frame mới |
| RECOVERY_FAILED / FAULT_STOP | Dừng và thu hồi ARM; cần xác nhận của người vận hành trước lượt mới |

Firmware 6.1.1 dùng một phiên recovery mỗi ARM, tối đa 6 chu kỳ và 15 s. Ngân sách FIELD tracking 10 s tạm ngừng trong recovery và tiếp tục sau khi phục hồi. Timeout Vision 250 ms, heartbeat 350 ms, lease nội bộ 180 ms và watchdog giữ nguyên. Stall 350 ms tính khi PWM thực đã được áp dụng đúng chiều, bao gồm bảo vệ stall của DriveController. Marker, lỗi encoder, mất camera hoặc STOP vẫn kết thúc recovery ngay. Profile pivot legacy còn opt-in riêng.

### Encoder và sai số

Chu vi 65π = 204.20 mm, mỗi xung khoảng 10.21 mm. Lùi bánh trong 5 xung (51.05 mm), tiến 4 xung/bánh (40.84 mm). Ngân sách tích lũy 30 xung lùi và 24 xung tiến mỗi bánh, có thể dừng sớm do giới hạn quãng đường, số lần thử hoặc thời gian. Đây là quãng đường bánh xe ước lượng, cần đo trượt và quán tính. Trường `rot` được giữ trong Serial V1 để tương thích và bằng 0 trong chiến lược mới.

## 4. Protocol

Giữ Serial V1, 192 byte, ASCII/LF, CRC16. Chi tiết payload, capability `ol=5`, ACK/DONE và EVENT trong [PHASE5_SERIAL_PROTOCOL.md](PHASE5_SERIAL_PROTOCOL.md). ID tăng dần, cache phản hồi trùng, rid và frame tăng; MCU chỉ nhận recovery trong FIELD đã ARM và đang Running. RECOVERY_STATUS 100 ms hoặc đổi state; TELEMETRY/ENCODER_STATUS vẫn 200 ms. Pi báo LastValidPath, hướng, owner, encoder/PWM, trạng thái, lần thử, quãng đường/góc ước lượng, lỗi. Không tự động chuyển từ khóa STOP sang recovery.

## 5. Kiểm thử trước phần cứng

| Hạng mục | Kết quả |
|---|---|
| Audit mã, pinout/polarity, cơ chế STOP/lease | PASS (source audit và lịch sử operator) |
| Python LastValidPath, marker guard ảnh thật, request direction, Serial Mock, Pivot/Phase 1–6 regression | PASS (94 + 8 + 44 tests, 34 vector Serial chung, 6/6 ảnh marker 230 mm bị guard chặn) |
| C++ host: reverse, rotate hai hướng, verify/forward/align, PWM min, encoder counts, STOP, duplicate Vision, khóa tracking, mất Vision, stall | PASS |
| Build `n8r2`, `n8r2_serial_bench`, `n8r2_pwm_lifted`, `n8r2_pwm_field`, `n8r2_bench` | PASS |
| Nạp firmware, chạy thử giá kê, chiều quay và đo quán tính thực tế | NOT TESTED |
| Dry Run trên Pi, thực địa trái/phải, rung/phản sáng, mất Serial/camera/encoder trong recovery | NOT TESTED |
| Kiểm tra marker START/STATION/END thật và chống đếm trùng sau recovery | BLOCKED: vision marker/mission chưa tích hợp FIELD |
| Mục tiêu ≥90% / tối thiểu 20 lượt cua | NOT TESTED |

Giả định cần nghiệm thu: encoder 20 xung/vòng và đường kính 65 mm, track 130 mm; PWM điện ±180 di chuyển ổn định dưới tải; thời gian và quán tính đủ nhỏ; khoảng trống trước/sau xe; ngưỡng marker guard 2.2 lần bề rộng line không bỏ sót marker trong các tư thế chưa thử. Không có cảm biến vật cản trong profile này. Không kích hoạt motor ở bước phần mềm.

## 6. Hướng dẫn triển khai và kiểm thử (sau xác nhận)

Build tại laptop:

```powershell
python scripts/check.py
python firmware/esp32s3/test/run_host.py
pio run -d firmware/esp32s3 -e n8r2_pwm_field
```

Firmware hiện tại trên xe chưa nâng version. Khi người vận hành xác nhận ngắt nguồn tải và kê bánh, nạp `n8r2_pwm_field` qua cổng USB nạp đã xác minh. Đồng bộ Pi các file `edge/src/pbl6_edge/control/active_recovery.py`, `autonomous.py`, `edge/src/pbl6_edge/communication/serial_service.py`, `motion_mock.py`, `edge/config/phase6_recovery.json`, `scripts/phase6_autonomous.py`, `autonomous_web.py`, `phase6_recovery_bench.py`, `phase6_pivot_bench.py` vào repo hiện có. Không dùng Pi profile 5 để ARM firmware FIELD profile 4.

### Giá kê

Đặt hai bánh khỏi mặt đất, chuẩn bị công tắc cắt tải và cấp nguồn tải khi sẵn sàng. Lệnh test chỉ thực hiện sau xác nhận tại console:

```bash
cd ~/pbl6-vision-phase5
py="$HOME/pbl6-vision-phase1/.venv-vision/bin/python"
port=/dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_10:BD:A3:62:57:9C-if00
"$py" -u scripts/phase6_recovery_bench.py --serial-port "$port" --side left | tee "$HOME/pbl6-recovery-bench-left.log"
```

Nhập `ARM RECOVERY LIFTED`. Tool kiểm tra tiến 180, lùi, xoay, tiến lại bằng Vision giả lập có giới hạn cho riêng giá kê. Lặp lại `--side right`. Kiểm tra PWM logic có dấu, thực tế hai bánh đúng chiều điện, số xung, `RECOVERY_COMPLETE`, STOP DONE và PWM zero. Lặp lại với STOP/E_STOP, ngắt USB và kiểm tra timeout có kiểm soát; thử vật lý encoder lỗi khi nguồn tải đã ngắt trước khi thao tác dây. Trên mặt đất trống, sau khi những bài giá kê PASS, đo riêng quãng đường và quán tính, chưa thống kê năng lực tránh va chạm.

### Vision Dry Run (không ARM, đẩy tay)

```bash
"$py" -u scripts/phase6_autonomous.py --mode AUTONOMOUS_DRY_RUN --seconds 120 \
  --serial-port "$port" --camera-height 230mm --normal-path-refit --active-recovery \
  2>&1 | tee "$HOME/pbl6-recovery-dryrun.log"
```

Kiểm tra `RECOVERY_DRY_RUN_TRIGGER`, LastValidPath, direction, marker_suspected, encoder hợp lệ; PWM thực luôn 0. Không nhận ARM. Sau khi Dry Run và Motor Recovery Test PASS, mới xin xác nhận bật FIELD với `--active-recovery` (không dùng `--field-pivot-recovery` cùng lúc), tiến hành ≥20 lượt cua, ghi lỗi và tỷ lệ thành công. Kết thúc mỗi lượt bằng STOP thông thường hoặc E_STOP khi cần.
## Điều chỉnh kích hoạt sớm sau log FIELD 123522

- Frame 407–409 DEGRADED nhưng vẫn có đích hợp lệ và PWM được planner cho phép. Lease của lệnh frame 407/408 chỉ còn 36/37 ms, gần bằng chu kỳ camera. Frame 410 kết thúc bởi `LEASE_EXPIRED` trước khi nhánh recovery chờ PWM bằng 0 có thể chạy.
- Khi active recovery được bật, một frame DEGRADED có đích mới hợp lệ, confidence đủ và heading cùng hướng với lịch sử TRACKING có thể yêu cầu MCU vào `DEGRADED_CONFIRM` sớm. Các điều kiện encoder, freshness, marker, ARM và fault hiện có vẫn được kiểm tra.
- Regression phần mềm PASS (95 edge, 8 contract, 44 integration tests và 34 vector Serial). Firmware và watchdog giữ nguyên. Kết quả chạy thật sau cập nhật: HARDWARE_TEST_PENDING.

## Adaptive Pivot + Differential Forward (6.1.2)

Log lượt recovery 140–278 cho thấy bánh trong lùi 5 xung, heading giảm từ 0.812 xuống 0.633 rad; tiến đồng PWM 180/180 làm heading tăng trở lại 0.786 rad. Sau lần thứ hai target lệch phải 55 mm; lần thứ ba LOST. Phiên mới sử dụng lùi 4–5 xung, dừng sớm nếu 5 frame đã căn chỉnh. Verify yêu cầu 5 frame TRACKING hợp lệ trước khi tiến. Khi tiến, PWM 180/240 hoặc 240/180 theo `steer` từ Pure Pursuit, 180/180 khi thẳng; giới hạn PWM 255, mục tiêu 5 xung bánh tiến nhanh, giới hạn 7 xung/bánh. Nếu mất bằng chứng line trong bước tiến, dừng bước đó và thử lại trong giới hạn hiện hữu. Tổng ngân sách 30 xung lùi, 30 xung tiến mỗi bánh, tối đa 6 lần và 15 s.

Handover bổ sung cho cua có heading ≤0.65 rad, target lateral ≤35 mm, confidence motion và target ≥0.72, ≥2 hàng hỗ trợ, và planner FIELD có lệnh FOLLOW_LINE hợp lệ cho frame hiện tại. MCU yêu cầu 5 frame liên tiếp trước khi hoàn tất. Đường bám hiện tại được tiếp tục cập nhật qua handover; bộ lọc motion được reset. Marker guard được kiểm chứng bằng ba ảnh thực tế frame 232–234 và marker đơn, kép, ba. `RECOVERY_VERIFY_START` là log chuyển trạng thái, không đánh dấu đã tìm lại line. Kết quả host/build PASS; kiểm thử chuyển động thực tế còn chờ.

## Straight Reverse Reapproach (6.1.3)

Sau log các lượt trước, người vận hành xác nhận lỗi encoder do dây cắm bị lỏng đã được khắc phục. Recovery được đổi từ lùi riêng bánh trong sang lùi thẳng hai bánh đồng thời. Mỗi bánh lùi tối đa 5 encoder xung trong một nhịp, với ngưỡng tối thiểu 4 xung khi đã có 5 frame vision hợp lệ mới; sai lệch dừng tối đa một xung mỗi bánh. Giới hạn mỗi nhịp vẫn là 7 xung, ngân sách toàn phiên 30 xung lùi và 30 xung tiến, 6 lần thử, tối đa 15 giây. Encoder/drive fault, frame stale, marker, mất vision và E_STOP vẫn dừng recovery.

Sau mỗi nhịp lùi, cả hai bánh dừng để MCU nhận frame vision mới. Chỉ sau 5 frame quan sát hợp lệ mới được tiến. Tiến dùng PWM vi sai giới hạn: 180/240 theo hướng Pure Pursuit hoặc 180/180 khi gần thẳng; tối đa 5 xung mục tiêu, 7 xung mỗi bánh mỗi nhịp. Nếu line mất bằng chứng trong lúc tiến, bước tiến dừng và recovery quay lại chu trình trong các giới hạn hiện có. Hoàn tất chỉ khi nhận đủ 5 frame liên tục được planner FIELD xác nhận FOLLOW_LINE; không tự động resume từ frame cũ.

Firmware được đánh dấu `6.1.3-straight-reapproach`. Không đổi Serial V1, GPIO, PWM frequency/resolution, safety interlock, watchdog hoặc lease. Pi recovery config dùng `STRAIGHT_REVERSE_REAPPROACH`. Đây là thay đổi hành vi chuyển động; chỉ thử đầu tiên trên giá kê, sau đó thử tốc độ thấp trên tuyến trống với E_STOP sẵn sàng. Kết quả phần cứng chưa xác nhận cho đến khi người vận hành chạy và gửi log.

