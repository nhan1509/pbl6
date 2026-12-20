# Vision Phase 3 · Path Tracking và Pure Pursuit

Phase 3 chạy offline trên máy tính. Đầu vào là `VisionResult` Phase 2 và đầu ra là hình học, điểm lookahead cùng `MotionCommand` mô phỏng. [Quyết định chuyển Phase 3](VISION_PHASE2_FINAL_VALIDATION.md#quyết-định-chuyển-phase-3).

## Kiến trúc

| Module | Trách nhiệm |
| --- | --- |
| `control/path_geometry` | Lọc hàng quét, gom tâm cùng frame, fit đa thức, ước lượng heading, độ cong và confidence. |
| `control/path_geometry/coordinates.py` | Tách tọa độ ảnh, mặt đất dưới camera và hệ robot tại tâm trục bánh. |
| `control/lookahead` | Chọn giao điểm giữa đường đã fit và vòng tròn lookahead trong phần có quan sát. |
| `control/pure_pursuit` | Tính Pure Pursuit và vận tốc hai bánh, giới hạn vận tốc và gia tốc cho mô phỏng. |
| `control/path_tracking.py` | Ghép các module, kiểm tra tuổi frame và xóa lệnh trước khi STOP. |
| `scripts/path_simulate.py` | Replay PNG/JPEG và chạy cảnh ảo, sinh overlay, JSON, log có dấu phân cách và benchmark. |

Audit Phase 2 giữ `VisionResult` làm interface. `NavigationService`, `SafetyManager` và `SerialTransport` hiện có tiếp tục phục vụ kiến trúc điều phối. Nhánh `esp32_navigation` có `MotorCommandArbiter` và interface `MotionPermit`. Nhánh `esp32s3` có HAL riêng và `MotionPermit` mặc định từ chối. Đường gọi của CLI mới kết thúc tại JSON và PNG.

## Hình học và đơn vị

- `IMAGE_SPACE` mặc định. Tọa độ ngang dương sang phải từ tâm tham chiếu. Tọa độ tiến dương từ đáy ảnh về phía trên ảnh. Vị trí và lookahead dùng pixel, curvature dùng px⁻¹.
- `GROUND_SPACE` cần homography cho đúng độ phân giải và `calibration_valid=true`. Homography đưa pixel về hệ mặt đất dưới camera, với ảnh hưởng chiều cao, pitch và roll được đo trong hiệu chuẩn. Phép quay yaw và offset dọc/ngang đưa kết quả về hệ robot. Khoảng cách và sai số trong hệ robot dùng mét, curvature dùng m⁻¹. `lateral_error_px` vẫn là số đo pixel.
- Mỗi `NORMAL_LINE` phải đạt quality 0,45. `PARTIAL_LINE` cần quality 0,55 và có trọng số 0,6. Các hàng `WIDE_REGION` và `AMBIGUOUS` bị loại trước khi fit. Bộ điều khiển dùng tâm từng hàng của frame hiện tại. EMA của Phase 2 không tham gia kết quả Phase 3.
- Đa thức `x(s)` có hệ số theo lũy thừa tăng dần. Bộ fit thử các bậc 1–3 trong dung sai RMS và giới hạn độ cong, tăng bậc khi sai số còn lớn hơn mức nhiễu cấu hình và bậc mới giảm sai số ít nhất 20%. `heading_error_rad = -atan(x′)` và `curvature_estimate = -x″ / (1 + x′²)^(3/2)`, với dấu dương chỉ rẽ trái. Nếu y đánh giá thiếu hai điểm kề hợp lệ, sai số ngang và curvature là `null`. Nếu thiếu ít nhất bốn hàng `NORMAL_LINE`, curvature cũng là `null`. Heading khi thiếu hỗ trợ ngay ở y đánh giá được tính tại hàng hợp lệ gần nhất và báo `DEGRADED`.
- Lookahead giao với vòng tròn bán kính `Ld`. Chế độ thích ứng dùng `Ld = clamp((L0 + kv × speed) / (1 + kc × |curvature|), Lmin, Lmax)`, với hệ số giảm cong chỉ áp dụng khi curvature có giá trị. Chỉ nhận giao điểm ở phía trước, nằm giữa hai hàng quét hợp lệ kề nhau và chiếu ngược vào trong ảnh. Các đoạn thiếu hàng hỗ trợ bị loại khỏi vùng chọn mục tiêu.

## Lệnh mô phỏng và giới hạn

`MotionCommand` chứa ID frame, thời gian monotonic, trạng thái, cờ hiệu lực, vận tốc thân xe, hai bánh, curvature thực tế của lệnh đã giới hạn, lookahead theo mét, confidence và lý do dừng. Vận tốc thân và tốc độ tiếp tuyến của từng bánh dùng m/s. Vận tốc góc thân xe dùng rad/s.

- `alpha = atan2(-right, forward)`, `kappa = 2 × sin(alpha) / Ld`, `omega = v × kappa`. Với khoảng cách hai tâm bánh `B = 0,130 m`, `v_left = v − omega × B/2` và `v_right = v + omega × B/2`. Đường kính bánh mặc định `0,065 m`, dùng cho phép tính tốc độ quay bánh `2 × v_wheel / diameter`.
- `FOLLOW` dùng tốc độ mô phỏng mặc định 0,12 m/s. `REDUCED_SPEED` đặt mục tiêu bằng tốc độ đó nhân confidence và hệ số 0,65. Vận tốc tuyến tính/góc/bánh giới hạn lần lượt ở 0,15 m/s, 1,5 rad/s và 0,19 m/s. Giới hạn gia tốc tương ứng 0,35 m/s², 4 rad/s² và 0,55 m/s². Đây là tham số mô phỏng trong [cấu hình Phase 3](../edge/config/phase3_path_tracking.json).
- `LOST`, `CAMERA_FAULT`, dữ liệu cũ/trùng, target thiếu hoặc curvature đích vượt giới hạn tạo `STOP` với vận tốc bằng 0 và xóa lệnh trước. STOP áp dụng ngay. Các frame có hiệu lực dùng cùng một hệ số giới hạn gia tốc cho v, omega và hai bánh để giữ quan hệ động học. `IMAGE_SPACE` hiển thị lookahead và quỹ đạo theo pixel, đồng thời trả STOP cho lệnh theo SI để chờ hiệu chuẩn mét. `INVALID` biểu diễn đích metric không hợp lệ, còn `FAULT` dành cho interface lệnh. Lỗi camera xuất STOP với lý do `camera_fault`.

## Chạy kiểm thử

Từ thư mục gốc, dùng venv có OpenCV và NumPy. Chọn đường dẫn output mới cho mỗi lần chạy.

```powershell
.venv\Scripts\python.exe scripts/check.py
.venv\Scripts\python.exe scripts/path_simulate.py edge/tests/fixtures/phase3-regression --profile image-fixed --profile image-adaptive --repeat 40 --output data/vision-phase3/regression-check
.venv\Scripts\python.exe scripts/path_simulate.py --demo --config edge/tests/fixtures/phase3_virtual_ground.json --profile virtual-fixed --sequence --repeat 20 --output data/vision-phase3/virtual-check
```

Replay ảnh tĩnh mặc định reset pipeline cho từng ảnh. Dùng `--sequence` cho chuỗi frame có thứ tự tên file, cùng độ phân giải, phát theo nhịp cấu hình. `--profile` có thể lặp lại cho cùng bộ ảnh. `--speed` là đầu vào cho adaptive lookahead theo px/s hoặc m/s, tùy profile. Báo cáo `summary.json` ghi thời gian xử lý riêng cho Vision và Path Tracking. `results.json` và các overlay chứa quan sát, centerline, heading, lookahead, cung đích và lệnh mô phỏng.

## Điều kiện tích hợp phần cứng

### Hiệu chuẩn IMX708 tại gá 200 mm

Người vận hành đo chiều cao 0,200 m, camera nằm trước tâm trục bánh 0,180 m và offset ngang 0 m. Hướng nhìn vuông góc mặt bạt tương ứng pitch danh định 0 rad tính từ phương nhìn thẳng xuống.

Profile `ground-200mm` dùng ảnh `line-thang-tam-co-thuoc-o-luoi-20261209T075434721Z-203164.png`. Fit từ 32 giao điểm và kiểm tra trên tám điểm giữ riêng trong cùng ảnh. Với ô lưới 10 mm, sai số giữ riêng trung bình 0,45 mm, tối đa 1,06 mm. Line 30 mm đo lại gần y=201 cho khoảng 30,13 mm.

PNG `tam-anh-20261209T080033821Z-213919.png` bổ sung dấu tâm và mũi tên hướng tiến. Dấu nhỏ ở khoảng (156,1; 130,0) px là gốc của hệ mặt đất dưới camera. Mũi tên hướng lên trên và hơi sang phải. Fit nét dọc phía trên dấu rồi chiếu qua homography cho góc bù yaw khoảng 0,0482 rad (2,76°) theo quy ước của phép biến đổi. Khi kiểm tra phép chiếu, dấu tâm rơi tại (0; 0,180) m trong hệ robot và đường mũi tên có tọa độ dọc tăng.

Người dùng đã chốt profile cho replay offline với `calibration_valid=true`. Lookahead 0,27 m nằm ngoài vùng quan sát của năm PNG có line. Dùng lookahead cố định 0,19 m cho gá này. Replay sáu PNG cho ba `FOLLOW` với dấu quay phù hợp, hai `REDUCED_SPEED` ở ảnh cua và một `STOP` với vận tốc hai bánh bằng 0 ở ảnh mất line. Cả năm lookahead đều nằm trong ảnh và giữa các hàng có quan sát. Kết quả lưu tại `data/vision-phase3/validation/ground-200mm`.

Trước khi cấp tải, xác minh tư thế gá thực tế sau khi lắp, interlock, watchdog, STOP khẩn cấp, encoder, giới hạn động cơ và chuỗi dừng độc lập trên ESP32. Giữ các ảnh cua lệch 15/17,5 px và marker đơn lệch 7 px làm hồi quy Phase 2. [Báo cáo mô phỏng và benchmark](PHASE3_PATH_TRACKING_SIMULATION.md).

### Hiệu chuẩn gá 230 mm và đèn chủ động

Bộ ảnh `png-new-15-12-dataline` có 40 PNG 320×240. Người vận hành xác nhận lưới 10 mm, focus 4,549 D, chiều cao 230 mm, camera trước trục bánh 210 mm và lệch ngang 0 mm.

Profile `ground-230mm` dùng ảnh lưới `luoi-hieu-chuan-20261215T075316571Z-32070.png`. Homography fit bằng 56 điểm inlier. Trên 17 giao điểm giữ riêng trong cùng ảnh, sai số trung bình 0,35 mm và lớn nhất 0,67 mm. Ảnh `tam-va-huong-tien-20261215T075557306Z-36892.png` xác định dấu gốc khoảng (146, 122) px và hướng tiến. Yaw ước lượng là −0,014 rad theo quy ước của phép biến đổi. Thành phần hình chiếu do độ nghiêng gá được hấp thụ trong homography. `pitch_rad` và `roll_rad` ghi 0 danh định vì chưa có số đo góc riêng.

Profile `phase1-230mm` dùng bề rộng 66 px đo trên các hàng thẳng có hai mép rõ. Hàng đánh giá y=201 có tâm quy chiếu khoảng x=148,37 px trên đường giữa xe và tỷ lệ ngang cục bộ khoảng 0,4645 mm/px. Tỷ lệ này áp dụng tại hàng đánh giá.

Replay 38 ảnh cảnh độc lập với Otsu và `normal_path_refit` cho 10/26 ảnh cua `FOLLOW`, 16/26 `REDUCED_SPEED`, 0/26 `STOP`. Ba ảnh line thẳng lần lượt cho `FOLLOW` ở lệch phải, `REDUCED_SPEED` ở giữa, `STOP` ở lệch trái. Ảnh mất line và hai ảnh chỉ thấy một mép cho `STOP`. Một số ảnh dưới đèn mới còn có hàng `WIDE_REGION`, `INVALID` hoặc `PARTIAL_LINE`. Hai cảnh phản sáng và bóng đổ nằm ngoài lượt thử theo yêu cầu người vận hành. `REDUCED_SPEED` của replay là trạng thái Path Tracking. Chế độ FIELD còn áp dụng các điều kiện cấp lệnh riêng.

Dùng `--camera-height 230mm` để chọn cặp profile khi chạy `phase6_autonomous.py`. Kiểm tra `camera_calibration=phase1-230mm` trong log `AUTONOMOUS_DRY_RUN` trên Pi. Kết quả hình học hiện dựa trên ảnh cùng bộ. Xác minh thực địa của gá mới vẫn đang chờ.
