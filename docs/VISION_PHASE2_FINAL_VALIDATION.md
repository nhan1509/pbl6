# PBL6 · Phase 2 Final Validation

**Phase 2 được người dùng chấp thuận để chuyển sang Phase 3 ngày 09/12/2026.** Người dùng chấp nhận bộ ảnh hiện có và miễn yêu cầu xác minh đầy đủ Ethernet cùng benchmark 30 phút khi xét chuyển phase. Bộ 32 PNG ban đầu ở gá 200 mm đạt MAE **2,658 px** trên 26 tâm. Lượt bổ sung đạt MAE **5,552 px** trên sáu tâm, với hai ảnh cua lệch **15,0 px** và **17,5 px**. Sáu ảnh chụp từng phần cụm ba vạch ở gá 200 mm có **0/6** trường hợp lấy tâm từ vạch ngang. Kiểm thử điều kiện ánh sáng đang tạm hoãn theo yêu cầu người vận hành.

Cấu hình nghiệm thu là Raspberry Pi 4, IMX708, gá 200 mm, 320×240, Otsu, LensPosition 4,549 D, 9 hàng quét và EMA 0,55. Dùng profile `phase1-200mm` của file cấu hình hiện tại. Các khóa và ý nghĩa đã có trong `VisionResult` được giữ. Bản này bổ sung sáu trường debug. Phase 2 chạy với xe đứng yên. [Báo cáo triển khai Phase 2](VISION_PHASE2.md).

## Audit nguồn tâm

| Trường mới | Ý nghĩa |
| --- | --- |
| `center_source` | `NORMAL_AT_REFERENCE`, `INTERPOLATED_NORMAL`, `NEAREST_NORMAL`, `NEAREST_PARTIAL`, hoặc `null` |
| `interpolation_source_rows` | Chính xác hai hàng `NORMAL_LINE` kẹp hàng đánh giá khi nội suy, theo thứ tự y tăng. Các trường hợp khác là `[]`. |
| `nearest_valid_row` | Hàng gần nhất trong nguồn được sử dụng, hoặc `null` khi thiếu tâm. |
| `normal_scanline_count`, `wide_region_count`, `ambiguous_count` | Số hàng theo phân loại cuối của frame. |

`WIDE_REGION` và `AMBIGUOUS` loại khỏi tập điểm tâm. Chỉ hai hàng `NORMAL_LINE` trong **cùng frame** mới làm nguồn nội suy. Nội suy qua hàng quét bị thiếu, lấy tâm hàng gần nhất hoặc ước lượng từ một biên chỉ có thể đưa tới `DEGRADED`. Ca thiếu tối thiểu hai hàng cung cấp bằng chứng sẽ là `LOST`. Khi `LOST` hoặc `CAMERA_FAULT`, offset thô và EMA đều là `null`. Tâm của frame cũ chỉ tham gia dự đoán ứng viên/độ liên tục. EMA tiếp tục theo công thức hiện có và xóa lịch sử khi dữ liệu mất hiệu lực.

HTTP gửi cùng `VisionResult` với JSON offline. `preview_frame_id` định danh JPEG đã mã hóa vì tốc độ debug thấp hơn FPS xử lý. Khi mất frame mới, status chuyển `stalled`, trả `vision: null`, và server ngừng cấp lại JPEG cũ cho client mới. Nếu một frame bị loại vì trùng hoặc lỗi, status của lần xử lý đó mang kết quả thiếu line và xóa JPEG đang lưu.

## Đo offline từ ảnh thật

### Bộ PNG chụp ở gá 200 mm ngày 09/12/2026

Thư mục `png-data-line` có 33 PNG 320×240. Chấm điểm 32 PNG theo [nhãn của bộ ảnh 200 mm](../edge/tests/fixtures/vision_phase2_captured_200mm_labels.json). Giữ `marker-ba-20261209T061622863Z-26424.png` để đối chiếu trực quan vì camera được nâng cao hoặc đổi tư thế khi chụp theo xác nhận của người vận hành. Ảnh này nằm ngoài toàn bộ phép đo và mẫu số.

| Nhóm ảnh | Số ảnh | TRACKING / DEGRADED / LOST | MAE (px), số tâm có nhãn |
| --- | ---: | ---: | ---: |
| Line thẳng, giữa/trái/phải | 3 | 3 / 0 / 0 | 0,484 · 3 |
| Cua trái | 9 | 7 / 2 / 0 | 4,733 · 9 |
| Cua phải | 9 | 6 / 3 / 0 | 2,397 · 9 |
| Cua có phản sáng | 2 | 2 / 0 / 0 | 0,476 · 2 |
| Marker một và hai vạch | 6 | 2 / 4 / 0 | 0,849 · 3 |
| Line sát biên, chỉ thấy một mép | 2 | 0 / 0 / 2 | — |
| Mất line hoàn toàn | 1 | 0 / 0 / 1 | — |
| Toàn bộ | 32 | 20 / 9 / 3 | 2,658 · 26 |

- Tỷ lệ `TRACKING` 62,50%, `DEGRADED` 28,13%, `LOST` 9,38%. Kết quả từ ảnh tĩnh độc lập. Mỗi ảnh chạy với một pipeline mới.
- False tracking **0/1** và false valid **0/1**. PNG `line-sat-bien-20261209T061727230Z-28355.png` được gán nhãn mất line theo nội dung gốc. Hai ảnh sát biên còn lại vẫn có line, trả `LOST` với tâm và offset rỗng.
- Nhầm nguồn tâm sang vạch ngang **0/6** trên hai ảnh marker đơn và bốn ảnh marker kép. Có ba ảnh marker mà hàng y=201 đi qua vạch ngang. Các ảnh đó vẫn được kiểm tra nguồn tâm.
- Gán tâm từ hai mép của ảnh PNG gốc. Dùng gradient theo trục x của trung vị năm hàng y=199–203, trong cửa sổ tìm mép chọn bằng quan sát ảnh. Nhãn lưu cả tọa độ hai mép. Với ảnh mất line, chỉ thấy một mép hoặc hàng y=201 giao vạch ngang, nhãn tâm để trống.
- Hai ảnh sai lệch lớn là `cua-phai-20261209T061027201Z-15763.png` (tâm 138,5 px so với nhãn 122,5 px, dùng y=136) và `cua-trai-20261209T060822215Z-12016.png` (171,5 px so với 211,0 px, dùng y=115). Trong cả hai ảnh có bóng đổ, mặt nạ tạo vùng rộng gần y=201. Pipeline loại các hàng đó và trả `DEGRADED` với `NEAREST_NORMAL` từ xa hàng đánh giá.
- Cảnh phản sáng đã có ảnh thật. Phản sáng làm line đứt đoạn rõ rệt, tập âm đa dạng hơn và các phần của cụm ba vạch quan sát được ở gá 200 mm vẫn cần thêm bằng chứng.

Chạy lại từ thư mục gốc repository trên Windows. Thư mục tạm chỉ nhận ảnh có nhãn, nên ảnh tham chiếu ba vạch tự động được loại khỏi lượt chạy. Chọn đường dẫn output chưa tồn tại.

```powershell
$labels = 'edge/tests/fixtures/vision_phase2_captured_200mm_labels.json'
$stage = Join-Path $env:TEMP ("pbl6-captured-200mm-" + [guid]::NewGuid())
New-Item -ItemType Directory -Path $stage | Out-Null
(Get-Content -Raw -Encoding UTF8 $labels | ConvertFrom-Json).PSObject.Properties.Name |
  ForEach-Object { Copy-Item -LiteralPath (Join-Path 'png-data-line' $_) -Destination $stage -ErrorAction Stop }
.venv\Scripts\python.exe scripts/line_analyze.py $stage --output data/vision-phase2/final-validation/recheck-captured-200mm --config edge/config/vision_phase2.json --mount phase1-200mm --threshold-mode otsu --labels $labels --csv
```

Lượt chạy đã lưu `report.json`, `report.csv`, ảnh debug và `capture-manifest.json` chứa SHA-256 của 32 PNG tham gia chấm tại `data/vision-phase2/final-validation/captured-200mm`.

### Lượt bổ sung ở gá 200 mm

Có 12 PNG mới. Chấm tám ảnh gồm hai ảnh cua cơ sở và sáu vị trí của cụm ba vạch. Hoãn hai ảnh cua có bóng chủ đích và hai ảnh nền trống có bóng rõ. Ảnh toàn cụm chụp ở gá cao hơn tiếp tục dùng để đối chiếu trực quan. Lượt này có [nhãn độc lập](../edge/tests/fixtures/vision_phase2_captured_200mm_followup_labels.json). Để chạy lại, dùng lệnh ở trên với file nhãn này và thư mục output mới. Kết quả từng ảnh và SHA-256 nằm ở `data/vision-phase2/final-validation/captured-200mm-followup`.

| Cảnh | TRACKING / DEGRADED / LOST | Sai số tâm |
| --- | ---: | ---: |
| Cua phải `…54131.png` | 0 / 1 / 0 | 15,0 px |
| Cua trái `…58277.png` | 0 / 1 / 0 | 17,5 px |
| Sáu vị trí cụm ba vạch | 3 / 3 / 0 | MAE 0,202 px trên 4 tâm |
| Toàn bộ lượt bổ sung | 3 / 5 / 0 | MAE 5,552 px trên 6 tâm |

Ở hai ảnh cua, các hàng y=178, 199 và 220 đều bị phân loại `WIDE_REGION`. Pipeline trả `DEGRADED` và lấy tâm gần nhất từ y=157, cách hàng đánh giá y=201 **44 px**. Hai ảnh cơ sở xác nhận lỗi lấy tâm xa vẫn xuất hiện trong lượt chụp bổ sung.

Đối chiếu mặt nạ Otsu và dải cường độ xám cho thấy hai đường dẫn khác nhau dẫn đến cùng kết quả:

| Ảnh | Dữ liệu tại hàng quét y=199 | Tâm nhãn / dự đoán ở y=201 |
| --- | --- | ---: |
| Cua phải `…54131.png` | Mặt nạ còn hai dải x=0–115 và x=120–199. Kiểm tra dải xám thấy một vùng rộng x=0–199. Tại y=201, phép đóng nối hai phần thành một dải x=0–199 trong mặt nạ. | 160,5 / 175,5 px |
| Cua trái `…58277.png` | Mặt nạ giữ dải line x=107–189, rộng 83 px. Kiểm tra dải xám gộp phần nền tối với line thành x=33–190, rộng 158 px, và loại hàng trước khi xét ứng viên trong mặt nạ. | 151,0 / 133,5 px |

Ngưỡng bề rộng của bộ lọc là 123,75 px với hiệu chuẩn 75 px. Hai ca cho thấy fallback từ hàng xa gây sai số trên cua và bước kiểm tra dải xám có thể loại một hàng mà mặt nạ vẫn giữ được line.

Ở sáu ảnh chụp các phần cụm ba vạch, hàng nguồn tâm đều nằm ngoài dải vạch ngang gán nhãn (**0/6** nhầm nguồn). Hai ảnh có hàng đánh giá đi qua vạch ngang được bỏ khỏi MAE và vẫn tham gia kiểm tra nguồn tâm. Phép đo áp dụng cho từng PNG độc lập. False tracking và false valid ở lượt này có mẫu số bằng 0 vì hai ảnh nền trống có bóng được hoãn.

### Các ảnh thử trước

Nhãn nằm tại `edge/tests/fixtures/vision_phase2_final_labels.json`. Hai mép line ở hàng đánh giá được đánh dấu từ PNG gốc bằng vùng tìm mép do người kiểm tra chọn và gradient xám trong vùng đó. Số đo tâm là trung điểm hai mép. Dải marker dựa trên vùng vạch ngang nhìn thấy trên ảnh gốc. Với marker kép, hàng đánh giá y=201 đi qua vạch ngang nên giữ `center_x=null` cho nhãn MAE. Ảnh vẫn được dùng để kiểm tra nguồn tâm có lấy từ marker hay không. Tên file xác định hai ảnh thử 200 mm. PNG không mang metadata focus để xác nhận vị trí lens khi chụp.

| Tập ảnh | TRACKING / DEGRADED / LOST | MAE tâm, số mẫu có nhãn | Nhầm marker thành line | False tracking |
| --- | ---: | ---: | ---: | --- |
| 200 mm, 2 PNG marker đơn/kép | 0% / 100% / 0% | **7,0 px, 1/1** | 0/2 | Chưa đo, không có ảnh âm |
| Tham chiếu 150 mm, 3 PNG line thẳng và cua | 33,3% / 66,7% / 0% | 0,48 px, 3/3 | Chưa đo, không có marker được gán nhãn | Chưa đo, không có ảnh âm |

Sai số ảnh marker đơn 200 mm xuất hiện ở hàng đánh giá y=201, nơi bóng ở mép trái nối với line trong mặt nạ. Bộ nhận diện loại hàng đó và dùng tâm **155,5 px** ở hàng bình thường gần nhất y=178. Tâm đo từ PNG ở y=201 là **162,5 px**. Với marker kép, hai hàng nguồn là y=115 và y=220, đều nằm ngoài dải vạch ngang đã gán nhãn. Khoảng nội suy rộng và kết quả là `DEGRADED`.

`false_tracking_rate` lấy số ảnh gán `line_present=false` bị báo `TRACKING` chia số ảnh âm. `false_valid_rate` tính thêm `DEGRADED` có tâm trên chính mẫu số đó. `marker_confusion_rate` lấy số ảnh có dải marker mà một hàng nguồn đã dùng nằm trong dải, chia số ảnh có dải marker được gán nhãn. Báo cáo xuất `null` khi mẫu số bằng 0. Tỷ lệ 0/2 chỉ áp dụng cho hai ảnh đã kiểm tra.

### Thu ảnh bổ sung

Đã có sáu PNG chụp các phần của cụm ba vạch ở gá 200 mm. Bài thử phản sáng làm mặt nạ line bị chia đoạn và nhóm ảnh âm theo điều kiện ánh sáng được tạm hoãn.

Trong preview Phase 2, chọn **Cảnh thử** và bấm **Chụp PNG**. Trình duyệt tải xuống ảnh gốc đúng độ phân giải, kèm tên cảnh, thời điểm và ID frame trong tên tệp. Ảnh cùng nguồn với JPEG của preview gần nhất, không có overlay hoặc dấu tâm. Có thể chụp cả khi trạng thái nhận diện là `LOST`, miễn camera đang có ảnh mới. Server chỉ giữ một frame gốc gần nhất cho chức năng này và xử lý tối đa một lượt mã hóa PNG đồng thời. Lưu lại cấu hình gá và focus khi gán nhãn ảnh.

```powershell
.venv\Scripts\python.exe scripts/line_analyze.py data/vision-phase2/final-validation/originals/phase1-200mm --output data/vision-phase2/final-validation/recheck-200mm --config edge/config/vision_phase2.json --mount phase1-200mm --threshold-mode otsu --labels edge/tests/fixtures/vision_phase2_final_labels.json --csv
```

Mỗi lượt dùng thư mục output mới. Báo cáo JSON/CSV, ảnh xám, mask và overlay nằm cùng thư mục output. Giữ ảnh gốc riêng và ghi lại hash của ảnh dùng để đối chiếu.

## Telemetry và nghiệm thu phần cứng

Khối `PHASE 2 VALIDATION` ghi `event=phase2_validation` mỗi khoảng 5 giây và khi benchmark kết thúc hoặc camera lỗi. Mỗi dòng có FPS trong cửa sổ, p95 xử lý, RSS hiện tại, CPU theo đơn vị 100% một core, số frame, lỗi capture tích lũy, trạng thái camera và tracking, confidence, số hàng hợp lệ. RSS lấy từ số trang resident trên Linux. Host Windows dùng Working Set. Số liệu thời gian cho báo cáo cuối là các mẫu số trong lượt benchmark có thời hạn. Hệ thống giữ một JPEG gần nhất và cửa sổ telemetry tối đa 512 số đo xử lý. Client chậm chờ ở từng kết nối HTTP.

Lượt 10 phút trên Pi **trước hardening** đã đạt 30,001 FPS, p95 10,122 ms, không có frame lỗi, và RSS đỉnh 181,68 MiB. Phiên hiện tại tới được bước xác thực SSH qua IPv4, nhưng không có phiên Pi để triển khai bản mới tự động. Lượt 30 phút và thử rút/cắm Ethernet được ghi là `HARDWARE_TEST_PENDING`.

Người vận hành gửi log từ lượt benchmark 30 phút sau hardening. Bản log đính kèm có 237 mẫu từ 5,009 đến 1.189,808 giây, tới frame 35.690. FPS theo cửa sổ là 29,544–30,153. p95 theo cửa sổ là 9,978–15,319 ms. RSS nằm trong 177,242–183,312 MiB và lỗi capture bằng 0 ở các mẫu đã gửi. Bản đính kèm chưa có dòng `event=line_benchmark` ở mốc 1.800 giây hoặc dấu mốc rút/cắm dây. Kết quả này ghi nhận phần đo có trong log.

### Lượt 30 phút trên Pi và thử mạng

Giải nén gói hardening vào thư mục Phase 2 đang dùng. Dừng tiến trình preview cũ, giữ xe đứng yên và dùng console tại Pi để vẫn đọc được log khi rút dây. Ví dụ dùng IPv4 LAN đã cấu hình từ Phase 1. Với tunnel, bỏ `--host 192.168.2.2` để dùng bind loopback mặc định.

```bash
cd ~/pbl6-vision-phase1
tar -xzf ~/pbl6-vision-phase2-final.tar.gz -C .
.venv-vision/bin/python scripts/benchmark_line.py \
  --resolution 320x240 --threshold-mode otsu --lens-position 4.549 \
  --config edge/config/vision_phase2.json --mount phase1-200mm \
  --host 192.168.2.2 --benchmark 1800 2>&1 | tee ~/pbl6-phase2-final.log
```

1. Trên Windows mở `http://192.168.2.2:8081/`, đợi hai cửa sổ log. Đóng tab preview khoảng 15 giây, sau đó mở lại và xem `frame_id` đã tăng.
2. Rút Ethernet trong khoảng 15 giây. Tại console Pi, kiểm tra `event=phase2_validation` vẫn xuất định kỳ, `frames` tăng, camera `streaming`, `capture_errors` không tăng. Cắm lại dây, đợi link lên, mở lại trang và kiểm tra stream từ frame mới.
3. Khi đủ 1800 giây, giữ file log nguyên vẹn. So sánh FPS, p95, CPU và RSS theo cửa sổ sau khi ổn định, trước/sau ngắt client và trước/sau rút dây.

```bash
grep -E 'event=phase2_validation|event=line_benchmark' ~/pbl6-phase2-final.log
```

## Kết quả và quyết định

| Hạng mục | Trạng thái | Bằng chứng hoặc việc còn lại |
| --- | --- | --- |
| Nguồn tâm, loại WIDE/AMBIGUOUS, reset khi stale/lost | PASS | Regression pipeline và kiểm tra hai PNG marker đúng nguồn hàng. |
| JSON và HTTP khi nguồn cũ bị gián đoạn | PASS | Regression xác nhận status stale bỏ kết quả cũ và client mới không nhận JPEG cũ. |
| MAE mẫu marker đơn 200 mm ≤ 5 px | FAIL | 7,0 px trên một ảnh có tâm nhãn. |
| MAE bộ ảnh ban đầu 200 mm ≤ 5 px | PASS | 2,658 px trên 26 tâm. Hai ca `DEGRADED` lệch 16,0 và 39,5 px. |
| MAE lượt bổ sung 200 mm ≤ 5 px | FAIL | 5,552 px trên sáu tâm. Hai ảnh cua cơ sở lệch 15,0 và 17,5 px. |
| Nguồn tâm trên marker một và hai vạch | PASS | 0/6 ảnh có hàng nguồn nằm trong dải vạch ngang. |
| Nguồn tâm trên phần cụm ba vạch ở gá 200 mm | PASS | 0/6 PNG có hàng nguồn nằm trong dải vạch ngang. |
| False tracking trên bộ ảnh ban đầu | PASS | 0/1 ảnh âm, false valid 0/1. |
| Độ phủ kịch bản ảnh thật | REAL_IMAGE_TEST_PENDING | Tạm hoãn bài thử bóng, phản sáng làm đứt line và ảnh âm dưới các điều kiện ánh sáng bổ sung. |
| Đóng/mở client và client đọc chậm | PASS | Windows replay PNG marker kép thật qua HTTP loopback, pipeline tiếp tục từ frame 1 → 62 khi ngắt client và → 332 khi một client ngừng đọc. Client kết nối lại nhận JPEG. |
| Mất và phục hồi Ethernet trên Pi | HARDWARE_TEST_PENDING | Cần chạy thao tác vật lý với phiên camera tại Pi. |
| Bộ nhớ và hiệu năng 30 phút sau hardening | HARDWARE_TEST_PENDING | Cần chuỗi RSS, CPU, p95 và log frame trong 1800 giây. |

Replay Windows chạy 19 giây ở 30,00 FPS, p95 xử lý 3,29 ms. Bốn mẫu RSS là 52,35–52,61 MiB. Kết quả xác nhận công cụ thu telemetry và đường HTTP loopback với dữ liệu ảnh thật, còn xu hướng RAM dài hạn cần đo trên Pi.

### Quyết định chuyển Phase 3

Người dùng chấp thuận chuyển phase với bộ ảnh hiện có. Kết quả kỹ thuật trong bảng ghi theo bằng chứng đã thu. Log benchmark gửi kèm tới **1.189,808 giây**. Kiểm thử rút/cắm Ethernet trong lúc pipeline hoạt động vẫn thiếu bằng chứng trực tiếp. Hai hạng mục này được miễn khi xét chuyển phase.

Mang sang Phase 3 các ca kiểm thử hồi quy cua phải `…54131.png`, cua trái `…58277.png` và mẫu marker đơn cũ lệch 7 px. Các bài thử ánh sáng tiếp tục tạm hoãn. Việc xác minh interlock, watchdog, STOP khẩn cấp, giới hạn và phần cứng vẫn là điều kiện trước khi cho xe chạy.
