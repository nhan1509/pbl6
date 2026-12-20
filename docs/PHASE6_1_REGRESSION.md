# PBL6 Phase 6.1 — Regression

## Kết luận

**PASS — Regression offline.** `scripts/check.py` chạy 67 test Edge, 5 test contract/codec, 13 test tích hợp/mô phỏng, 27 vector Serial dùng chung và các kiểm tra boot/interlock native. `firmware/esp32s3/test/run_host.py` xác minh phân vùng 8 MiB, GPIO, NVS, PWM, PCNT, geometry, 16 mask IR của firmware cũ và Phase 4 motor/encoder/PI. Một lượt HTTP mock xác minh JSON trạng thái có provenance và MJPEG phát được. PlatformIO build thành công cả năm môi trường ESP32-S3.

**HARDWARE_TEST_PENDING — Raspberry Pi và đoạn cua thực tế.** Kết quả offline chưa bao gồm latency Pi, telemetry encoder thực trong Adaptive hoặc đúng frame 308 từng gây STOP. Các điều kiện chạy thực địa vẫn chờ nghiệm thu trên phần cứng.

Lượt đẩy tay trên Pi đã tái hiện `OUTSIDE_OBSERVED_PATH` trong mode `FIXED`. Tại frame 429, bán kính 0,190 m nằm giữa hai khoảng quan sát 0,150–0,186 m và 0,204–0,213 m. Replay cùng năm ảnh quanh frame 429 trên Pi cho Fixed 3/5 đích, Adaptive 5/5 đích, với 0 đích ngoài ảnh hoặc support ở cả hai mode. Lượt đẩy tay trực tiếp bằng Adaptive vẫn chờ log riêng.

Lượt `AUTONOMOUS_FIELD` dùng Adaptive đã ARM tại frame 150, khi thời gian chạy là 7,921 s. Tại frame 206, khoảng 1,86 s sau ARM, Vision và Path cùng chuyển `DEGRADED`. Adaptive vẫn có giao điểm hợp lệ ở khoảng cách 0,180 m, được hỗ trợ bởi hai hàng 136 và 115. Chính sách FIELD yêu cầu dừng với `field_tracking_required`. Frame 207 ghi `STOP DONE` và `LOCKED`. Ảnh preview frame 797 ghi lý do hiện tại `degraded_pwm_below_floor` sau khi xe đã khóa, PWM thực `[0,0]` và vẫn có đích hợp lệ ở 0,190 m. Log có một `stale_frame` lúc khởi động trước ARM, giữ `fault=NONE` và không mất Serial trong đoạn quan sát. Ảnh sau khi dừng cho thấy phản sáng và mask khuyết, còn nguyên nhân khiến Vision xuống `DEGRADED` ở chính frame 206 chưa xác định được từ log tổng hợp.

## So sánh Fixed và Adaptive

Tập chính gồm 40 PNG thật 320×240 trong `png-data-line`, gồm đường thẳng, cua trái/phải, phản sáng, lệch mép, marker ngang và mất line. Loại ảnh có thước/lưới, ảnh đánh dấu tâm và nhóm `marker-ba-*` dùng để đối chiếu. Giữ toàn bộ ảnh gốc trong repo. Cả hai mode dùng cùng thứ tự tên file, profile `ground-200mm` và năm lượt replay ở dấu thời gian danh định 30 FPS. Không có dữ liệu vận tốc đi kèm. Đây là chuỗi ảnh tĩnh theo tên file, vì vậy độ biến thiên giữa hai ảnh liên tiếp chỉ có ý nghĩa so sánh offline.

| Chỉ số | Fixed 0,190 m | Adaptive |
| --- | ---: | ---: |
| Tổng số frame (40 ảnh × 5) | 200 | 200 |
| Vision `TRACKING` | 105 | 105 |
| Frame có lookahead hợp lệ | 150 | 175 |
| Frame `lookahead_unavailable` | 25 | 0 |
| Mất đích khi Vision `TRACKING` | 10/105 (9,52%) | 0/105 (0%) |
| Đích ngoài support / ngoài ảnh | 0 / 0 | 0 / 0 |
| Lệnh hợp lệ khi Vision `LOST` hoặc `CAMERA_FAULT` | 0 | 0 |
| Thay đổi bán kính tuyệt đối, mean / p95 (m) | 0 / 0 | 0,010 / 0,025 |
| Thay đổi command curvature tuyệt đối, mean / p95 (m⁻¹) | 0,333 / 0,685 | 0,313 / 0,835 |
| Xử lý Vision + Path, mean / p95 (ms, Windows) | 3,406 / 4,166 | 3,339 / 4,524 |
| Xử lý riêng Path, mean / p95 (ms, Windows) | 1,304 / 1,872 | 1,359 / 2,191 |

Adaptive tìm thêm 5 đích trên mỗi lượt và vẫn dừng 5 ảnh mỗi lượt vì điều kiện Vision hoặc hình học. Trong năm ảnh Fixed báo `OUTSIDE_OBSERVED_PATH` có một ảnh cua trái đang `DEGRADED` và bốn ảnh có marker ngang, hai trong số đó đang `TRACKING`. Các ảnh mới lấy đích từ đoạn scanline đủ support. P95 biến thiên độ cong lệnh tăng dù mức trung bình giảm. Cần quan sát riêng trên cùng đoạn cua thực vì thứ tự theo tên ảnh có thể ghép các cảnh rời nhau. Thời gian trên Windows chỉ đo Vision và Path, chưa gồm thu camera, HTTP, ghi ảnh hoặc Serial.

- Cả ba PNG regression Phase 3 giữ nguyên. Fixed và Adaptive cùng đạt 10/15 frame có đích qua năm lượt, không có điểm ngoài support, ngoài ảnh hoặc thay đổi số STOP.
- Replay giả lập 30 frame cho cả hai mode đạt 24 frame có đích và 6 frame STOP khi mất line. R250 hai hướng và đường chữ S có kiểm thử bằng hình học kiểm soát vì bộ ảnh chưa cung cấp chuỗi chuyển động có nhãn cho các cảnh đó.
- Test còn bao phủ vùng quan sát bị ngắt, hàng thiếu, partial line, loại marker/ambiguous, phần nhìn vượt ảnh, không có giao điểm ở bán kính Fixed, không có khoảng bán kính hợp lệ, vận tốc cũ, `STALE`, `CAMERA_FAULT`, kết thúc lease và thu hồi quyền khi mất line. Web ghi nguyên nhân loại điểm và `last_stop_reason`.
- Bộ thu ảnh được kiểm tra offline với một sự kiện có hai frame trước và hai frame sau, xuất đủ mask/overlay/ảnh gốc và đánh dấu đích đã hồi phục. Hiện chưa có dữ liệu ghi của sự kiện mất lookahead thật.

## Tái lập trên máy phát triển

Chạy ở thư mục gốc repo với Python có NumPy và OpenCV. Mỗi thư mục đầu ra phải là thư mục mới.

```powershell
python scripts/check.py
python firmware/esp32s3/test/run_host.py
pio run -d firmware/esp32s3 -e n8r2 -e n8r2_serial_bench -e n8r2_bench -e n8r2_pwm_lifted -e n8r2_pwm_field
$run = "data/vision-phase6-1/replay-$(Get-Date -Format yyyyMMdd-HHmmss)"
$images = "$run/input"
New-Item -ItemType Directory -Path $images -ErrorAction Stop | Out-Null
Get-ChildItem png-data-line -Filter *.png | Where-Object { $_.Name -notmatch '^(marker-ba-|tam-anh-)|co-thuoc-o-luoi' } | Copy-Item -Destination $images
python scripts/path_simulate.py $images --sequence --compare-lookahead --repeat 5 --output "$run/representative"
python scripts/path_simulate.py edge/tests/fixtures/phase3-regression --sequence --compare-lookahead --repeat 5 --output "$run/phase3"
python scripts/path_simulate.py --demo --sequence --compare-lookahead --output "$run/demo"
```

`summary.json` chứa số đo toàn lượt. `results.json` và overlay theo mode giữ chi tiết của lượt thứ nhất để đối chiếu ảnh gốc, giao điểm, support và lý do loại.
