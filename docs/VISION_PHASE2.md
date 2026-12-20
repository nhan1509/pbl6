# Vision Phase 2 · Nhận diện line bằng OpenCV

Bản kiểm tra sau hardening có tại [Phase 2 Final Validation](VISION_PHASE2_FINAL_VALIDATION.md).

**Benchmark live 10 phút trên Pi đạt mục tiêu FPS và p95 xử lý ở 320×240 với web bật.** Còn chờ bộ ảnh nghiệm thu đại diện và xác nhận Phase 2. [Hồ sơ Phase 1](implementation/vision_phase_1.md) ghi riêng kết quả camera và LAN.

## Kiến trúc và đầu ra

CLI live dùng `Picamera2Manager` để lấy BGR từ IMX708 và dùng lại HTTP/MJPEG server của Phase 1. CLI offline đưa PNG/JPEG/BMP qua cùng pipeline. Phase 2 xuất `VisionResult` trong tiến trình và qua HTTP debug. Serial, firmware ESP32-S3, GPIO, điều khiển chuyển động và phân loại marker thuộc phạm vi sau.

Pipeline chuyển BGR sang xám → Gaussian blur → Fixed, Otsu hoặc Adaptive Gaussian ở chế độ nhị phân đảo → opening/closing tùy cấu hình → đánh giá chín hàng quét từ đáy lên → ước lượng tâm tại hàng tham chiếu → EMA và confidence. Xem [hướng dẫn thresholding của OpenCV](https://docs.opencv.org/4.4.0/d7/d4d/tutorial_py_thresholding.html).

- Hàng quét xét các đoạn foreground theo chiều rộng, tương phản với nền kề bên, vị trí dự đoán từ các hàng trước và lịch sử của cùng hàng ở frame trước. Các đoạn gần nhau có thể được xét chung khi kích thước và tương phản còn phù hợp.
- Hàng rộng được kiểm tra cả trên mặt nạ và profile xám. Bộ kiểm tra này loại vùng marker ngay cả khi Adaptive chỉ phân đoạn các dải sát mép. `WIDE_REGION` và `AMBIGUOUS` không cung cấp tâm. `PARTIAL_LINE` cần bề rộng đã hiệu chuẩn hoặc bề rộng từ frame trước đủ tin cậy. Biên nằm ngoài ảnh xuất `null`.
- Các hàng `NORMAL_LINE` được ưu tiên để nội suy tâm tại hàng đánh giá. Nếu hàng đánh giá nằm ngoài vùng có tâm quan sát, dùng tâm gần nhất. `TRACKING` cần đủ hàng bình thường và confidence đạt ngưỡng. `DEGRADED` có tâm với bằng chứng yếu hơn. `LOST` và `CAMERA_FAULT` trả `line_valid=false`, tâm và offset `null`. Confidence trong `[0, 1]` là điểm dựa trên độ phủ hàng, tương phản, bề rộng, biên quan sát, liên tục theo hàng/frame và độ mơ hồ.
- Dấu dương của `offset_px` chỉ line ở bên phải tâm tham chiếu. `offset_normalized` lấy offset thô chia nửa chiều rộng và giới hạn ở `[-1, 1]`. `filtered_offset_px` là EMA riêng. `offset_mm` dùng tỷ lệ đã xác minh tại hàng đánh giá và đúng cấu hình gá.
- Mỗi frame có ID tăng và timestamp monotonic. CLI live dùng `SensorTimestamp` khi có để loại frame trùng hoặc lùi thứ tự. Mất line, lỗi camera hoặc gián đoạn quá `max_frame_gap_s` xóa lịch sử EMA. Capture dùng `queue=False`. HTTP giữ một JPEG gần nhất dùng chung cho các client. Mặc định preview cập nhật tối đa 8 FPS, còn bộ nhận diện xử lý theo nhịp camera.

## Cấu hình

`edge/config/vision_phase2.json` có version 1, phần ngưỡng, bộ lọc, chiều rộng hợp lệ, thời gian và profile riêng theo độ phân giải/gá. Chạy không có file dùng mặc định thử nghiệm 320×240, 30 FPS, Otsu, focus 7,547 D, Gaussian 5×5, morphology 3×3, chín hàng và EMA 0,55.

Profile `phase1-150mm` và `phase1-200mm` là điểm bắt đầu dựa trên ảnh Phase 1. Ở 200 mm, focus mẫu là 4,549 D. Các bề rộng pixel là ước lượng khởi đầu, `geometry_verified=false` và `pixel_to_mm=null`. `forward_mount_mm=null` cho tới khi đo khoảng cách từ trục bánh tới vị trí gá. Profile hiệu chuẩn có các cặp `[tỷ_lệ_hàng, bề_rộng_px]`, tâm tham chiếu và tỷ lệ mm/pixel tại hàng đánh giá. Khi một độ phân giải có nhiều profile, chọn `--mount`. Override focus bằng giá trị khác sẽ bỏ hiệu chuẩn chiều rộng và mm của profile đang chọn.

## Chạy trên Windows

Từ thư mục gốc repo, dùng venv có OpenCV/NumPy. OpenCV headless cài cho thử Windows. Pi dùng thư viện hệ thống.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r edge/requirements.txt opencv-python-headless
.\.venv\Scripts\python.exe scripts/check.py
.\.venv\Scripts\python.exe scripts/line_analyze.py C:\path\to\phase1-images --output data/vision-phase2/comparison-01 --threshold-mode all --csv --config edge/config/vision_phase2.json --mount phase1-150mm
```

`line_analyze.py` nhận một ảnh hoặc một thư mục cùng cấp ở hai kích thước hỗ trợ. Thư mục output phải mới. Mỗi ảnh và chế độ lưu ảnh gốc, ảnh xám, hai mặt nạ, overlay và JSON. Báo cáo tổng là `report.json`, thêm `report.csv` với `--csv`. Dùng `--labels` với JSON ánh xạ tên ảnh tới `{"row": 201, "center_x": 174}` để xuất MAE và số ảnh được ước lượng theo độ phân giải. Ca thiếu tâm vẫn có trong tổng số ảnh gán nhãn.

## Chạy trên Raspberry Pi

Dùng thư mục `~/pbl6-vision-phase1` đã có `.venv-vision` với thư viện hệ thống. Chép `pbl6-vision-phase2.tar.gz` vào home của Pi qua SCP hoặc USB, rồi giải nén vào thư mục Phase 1. Từ Windows có thể chép qua LAN tĩnh bằng `scp -o HostKeyAlias=tomato data/vision-phase2/pbl6-vision-phase2.tar.gz pi@192.168.2.2:/home/pi/`.

```bash
tar -xzf ~/pbl6-vision-phase2.tar.gz -C ~/pbl6-vision-phase1
```

Trước khi thử, để xe đứng yên và dừng preview Phase 1.

```bash
cd ~/pbl6-vision-phase1
.venv-vision/bin/python scripts/line_test.py \
  --resolution 320x240 --config edge/config/vision_phase2.json \
  --mount phase1-200mm --save-sample data/vision-phase2/sample-01
```

Web mặc định bind `127.0.0.1:8081`. Mở PowerShell riêng để tạo tunnel, rồi mở `http://127.0.0.1:18081/`.

```powershell
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:18081:127.0.0.1:8081 pi@tomato
```

Với LAN tĩnh Phase 1, có thể thêm `--host 192.168.2.2` trên Pi rồi mở trực tiếp `http://192.168.2.2:8081/`. Web hiển thị ảnh gốc, xám, hai mặt nạ, overlay biên/tâm/hàng quét, offset thô/EMA, confidence, trạng thái, số hàng hợp lệ, thời gian xử lý, độ phân giải, focus và phương pháp threshold.

### Benchmark và thu ảnh trên Pi

```bash
cd ~/pbl6-vision-phase1
for mode in fixed otsu adaptive; do
  .venv-vision/bin/python scripts/benchmark_line.py --resolution 320x240 \
    --config edge/config/vision_phase2.json --mount phase1-200mm \
    --threshold-mode "$mode" --no-web --benchmark 30
done
.venv-vision/bin/python scripts/benchmark_line.py --resolution 320x240 \
  --config edge/config/vision_phase2.json --mount phase1-200mm \
  --host 192.168.2.2 --benchmark 600
```

Mở một client preview trong lượt có web. Dòng `event=line_benchmark` ghi FPS xử lý, mean/median/p95/max của thu ảnh, xử lý ảnh, tạo hình debug và mã hóa JPEG. FPS tính cả vòng lặp trên Pi. CPU tính theo 100% cho một core, RSS đỉnh có trên Linux. Thời gian trình duyệt và độ trễ đầu cuối cần phép đo phía client. Trường `network_latency_ms` của benchmark Pi là `null`.

Khi thu ảnh, ghi chiều cao, khoảng cách trước trục bánh, độ phân giải và focus. Lưu PNG line giữa/lệch trái/lệch phải, cua trái/phải, bóng, lóe có kiểm soát, mép đầu/mép trong/mép cuối của cụm vạch và ca mất line. Gán nhãn hai biên thật tại hàng đánh giá. Ảnh đoạn cua gây lóe có kiểm soát và bộ nhãn đại diện tại gá 200 mm còn thiếu trong lượt Windows này.

## Kết quả đã chạy

**Host regression.** `scripts/check.py` trả đạt với 30 kiểm thử Python, 14 vector Serial dùng chung ở C++ và các phép thử boot/interlock hiện có. Test Phase 2 bao phủ hai độ phân giải, dấu offset, line thẳng/cua, lóe chia đoạn, bóng, marker ngang, một biên, nhiều ứng viên, ảnh trắng/đen, mất line, frame lỗi, camera timeout, EMA và JSON.

**Ảnh thật offline.** 12 PNG Phase 1 gồm line thẳng có/không thước, cua dưới ánh sáng đều, marker đơn, thước dọc và cụm marker. Mỗi ảnh chạy độc lập với ba threshold. Tâm tham chiếu của ba ảnh mỗi độ phân giải lấy từ hai mép được chọn trên ảnh gốc và gradient cục bộ tại hàng 201/402. Đây là phép đo thăm dò trên tập nhỏ.

| Phương pháp | TRACKING / DEGRADED / LOST | MAE 320×240, 3 ảnh | MAE 640×480, 3 ảnh | p95 xử lý Windows, gộp 12 ảnh |
| --- | ---: | ---: | ---: | ---: |
| Fixed | 8 / 4 / 0 | 7,51 px | 9,10 px | 22,92 ms |
| Otsu | 8 / 4 / 0 | 0,48 px | 0,43 px | 3,85 ms |
| Adaptive | 6 / 6 / 0 | 24,89 px | 25,00 px | 21,03 ms |

Otsu giữ mặc định dựa trên kết quả ở tập nhỏ này. Fixed và Adaptive có thể bám một phần line khi bóng hoặc lóe tách vùng tối, gây lệch tâm. Bóng rộng và thước trong ảnh có thể kích hoạt `WIDE_REGION`. Các số đo Windows chỉ mô tả host.

**Live với camera giả trên Windows.** Luồng 320×240 chạy với và không có web. Đã giải mã MJPEG, kiểm tra status JSON, ảnh mẫu và benchmark. Camera giả phát theo lịch 30 FPS. Trong hai lượt ngắn, p95 xử lý đo 3,27 ms khi tắt web và 5,27 ms khi bật web.

**Xác minh preview trên Pi qua tunnel.** Windows nhận HTTP 200 ở trang Phase 2 và ở endpoint MJPEG qua `127.0.0.1:18081`. Client nhận 39 JPEG trong 5,03 giây, đúng tốc độ preview đã giới hạn khoảng 8 FPS. Ảnh ghép giải mã ở 960×526 từ camera IMX708 320×240. Snapshot status tại frame 3998 ghi 29,69 FPS xử lý và 8,41 ms ở frame đó, focus 4,549 D. Cảnh mẫu có nền tối với họa tiết sáng và bị che một phần. Trạng thái `LOST` với một hàng hợp lệ phù hợp với ảnh mẫu.

**Live 320×240, Otsu, focus 4,549 D trên cảnh bạt thật.**

| Cảnh | Trạng thái | Hàng hợp lệ | Offset thô / EMA | FPS hiển thị | Xử lý ở frame hiển thị |
| --- | --- | ---: | ---: | ---: | ---: |
| Line thẳng lệch trái | TRACKING | 9/9 | −24,00 / −24,00 px | 30,01 | 10,06 ms |
| Marker ngang cắt qua line | DEGRADED | 4/9 | −9,50 / −9,50 px | 30,02 | 9,02 ms |

Ở cảnh marker, status live xác nhận năm hàng `WIDE_REGION` đều có tâm và hai biên `null`. Tại hàng đánh giá y=201, kết quả −9,50 px dùng tâm 150,5 px ở hàng bình thường gần nhất y=178 so với tâm tham chiếu 160 px. Status tăng từ frame 3998 lên 24414 trong 680,706 giây theo đồng hồ monotonic của Pi, tương đương 29,99 FPS giữa hai lần đọc. Trong 24 lần đọc tiếp theo kéo dài 11,93 giây, bộ đếm tăng 358 frame (30,01 FPS), các mẫu đều là `DEGRADED` với 4/9 hàng. p95 của 24 mẫu trạng thái là 13,97 ms, giá trị lớn nhất 16,88 ms.

**Benchmark nghiệm thu trên Pi qua log người vận hành.** IMX708 ở 320×240, Otsu, web bật, mục tiêu 30 FPS. Xử lý 18.001 frame trong 600,019 giây, đạt **30,001 FPS**. Tỷ lệ frame không hợp lệ và `LOST` đều 0%, lỗi camera bằng 0. Camera đóng thành công cuối lượt.

| Hạng mục | Trung bình (ms) | Trung vị (ms) | p95 (ms) | Lớn nhất (ms) |
| --- | ---: | ---: | ---: | ---: |
| Thu ảnh | 20,366 | 22,996 | 23,293 | 33,227 |
| Xử lý line | 10,100 | 9,954 | **10,122** | 46,077 |
| Tạo ảnh debug | 4,367 | 4,137 | 5,379 | 9,038 |
| Mã hóa JPEG | 5,834 | 5,764 | 5,900 | 22,858 |

CPU trung bình tương đương 60,2% một core. RSS đỉnh là 181,68 MiB. Đây là một giá trị đỉnh của tiến trình, không có chuỗi RSS theo thời gian. Lượt đo không ghi độ trễ mạng và một số frame xử lý mất hơn một chu kỳ 30 FPS dù p95 đạt mục tiêu.

## File bàn giao

- `edge/src/pbl6_edge/vision/` chứa config, data model, preprocessing, segmentation, scanline, tracker, EMA, confidence, pipeline, debug và benchmark metrics.
- `edge/config/vision_phase2.json` có các profile thử 150/200 mm.
- `scripts/line_test.py`, `scripts/line_web.py`, `scripts/line_analyze.py`, `scripts/benchmark_line.py` là các điểm chạy thử và debug.
- `scripts/camera_debug.py` hỗ trợ trang HTML tùy chọn. `edge/src/pbl6_edge/camera/picamera2_manager.py` nhận FPS mục tiêu tùy chọn.
- `edge/tests/test_vision_phase2.py`, `docs/VISION_PHASE2.md` và mục Phase 2 trong README.

## Checklist nghiệm thu

| Hạng mục | Trạng thái |
| --- | --- |
| Synthetic và regression Phase 1/Serial | Đã chạy trên Windows |
| So sánh ba threshold trên 12 PNG thật Phase 1 | Đã chạy offline |
| MAE ≤ 5 px ở 320×240 trên tập có nhãn đại diện | Otsu đạt trên ba ảnh thăm dò, chờ thêm nhãn thực tế |
| FPS ≥ 28 và p95 xử lý ≤ 20 ms trên Pi ở 320×240 | Đạt, 30,001 FPS và p95 10,122 ms |
| Live 10 phút, kiểm tra bộ nhớ và luồng debug trên Pi | Đạt thời lượng 600,019 giây với web bật. Có RSS đỉnh 181,68 MiB, chưa có chuỗi RSS theo thời gian |
| Ảnh theo gá hiện tại, đoạn cua gây lóe có kiểm soát và các góc marker khác | `REAL_IMAGE_TEST_PENDING` |

Người dùng đã chấp thuận chuyển sang Phase 3 ngày 09/12/2026. Xem phạm vi chấp thuận và kết quả đo trong [báo cáo nghiệm thu Phase 2](VISION_PHASE2_FINAL_VALIDATION.md#quyết-định-chuyển-phase-3).
