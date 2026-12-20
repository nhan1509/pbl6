# Phase 3 · Báo cáo mô phỏng offline

Lượt Windows ngày 09/12/2026 dùng OpenCV và NumPy của môi trường kiểm thử. Thời gian dưới đây đo riêng bước Vision và bước Path Tracking. Đọc PNG, render overlay và ghi báo cáo nằm ngoài hai phép đo.

| Dữ liệu và profile | Số lượt xử lý | Lookahead | Vision p95 | Path Tracking p95 |
| --- | ---: | --- | ---: | ---: |
| 41 PNG thật, `image-fixed` | 410 | 24/41 ảnh | 2,673 ms | 1,468 ms |
| 41 PNG thật, `image-adaptive` | 410 | 26/41 ảnh | 2,486 ms | 1,288 ms |
| 30 frame ảo, `virtual-fixed` | 600 | 24/30 frame mỗi chuỗi | 2,477 ms | 1,396 ms |

Các PNG thật gồm 32 ảnh của đợt chấm đầu ở gá 200 mm, tám ảnh của đợt bổ sung và marker đơn cũ. Danh sách của hai đợt nằm trong [bộ nhãn ban đầu](../edge/tests/fixtures/vision_phase2_captured_200mm_labels.json) và [bộ nhãn bổ sung](../edge/tests/fixtures/vision_phase2_captured_200mm_followup_labels.json). Một vòng xử lý dựng pipeline mới cho mỗi ảnh. Kết quả Vision khớp trạng thái trong báo cáo trước đó trên 40 ảnh chấm. Mọi lookahead được chọn đều nằm trong ảnh và giữa hai hàng quan sát hợp lệ. Chế độ ảnh trả vận tốc 0 ở tất cả lần chạy.

Mô phỏng metric dùng `--demo` và [homography ảo](../edge/tests/fixtures/phase3_virtual_ground.json). Trong mỗi chuỗi, 24 frame đầu có cua phải và sinh FOLLOW, sáu frame cuối mất line và sinh STOP với tốc độ hai bánh bằng 0. Kết quả JSON giống từng byte khi chạy lại với cùng đầu vào và cấu hình. Benchmark đo 480 FOLLOW và 120 STOP. Vận tốc được kiểm tra thêm bằng unit test để xác nhận dấu rẽ, quan hệ vi sai và giới hạn gia tốc ở từng frame.

Ba ảnh trong `edge/tests/fixtures/phase3-regression` là bản sao nguyên byte từ PNG gốc. Bộ hồi quy giữ nguyên nhãn và xác nhận lại sai số Phase 2 là 15 px, 17,5 px và 7 px. Phase 3 không dùng tâm fallback cũ làm quan sát tại hàng đánh giá. Hai ảnh cua vẫn có thể cho lookahead ở xa hơn, trên phần cua có đủ quan sát.

Kết quả `scripts/check.py`: 36 bài kiểm tra edge, 5 bài kiểm tra contract và 4 bài kiểm tra tích hợp đều đạt. Bài kiểm tra native đạt 14 vector Serial dùng chung, hai bộ xác nhận boot và bộ xác nhận interlock Arduino bench. Bộ kiểm tra Phase 3 bao phủ đường thẳng, cua hai hướng, chữ S, một/hai/ba vạch, line một mép, dữ liệu null, confidence thấp, frame cũ, mất line và lỗi camera.

Lượt chạy lưu overlay và JSON tại `data/vision-phase3/validation/real-png` và `data/vision-phase3/validation/virtual`. [Lệnh tái lập và điều kiện tích hợp](PHASE3_PATH_TRACKING.md#chạy-kiểm-thử).
