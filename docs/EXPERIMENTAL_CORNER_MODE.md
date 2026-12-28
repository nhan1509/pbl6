# EXPERIMENTAL_CORNER_MODE

## Giai đoạn 1 – Audit source của USB FIELD trước thay đổi

| Module / điều kiện | Giá trị hoặc nguyên nhân trước thay đổi |
|---|---|
| `vision/config.py`, `vision/pipeline.py`, `line_tracker.py`, `scanline.py` | 9 hàng, tối thiểu 2 NORMAL/PARTIAL để có center, TRACKING cần ≥5 NORMAL, confidence ≥0,60 và support tại hàng tham chiếu. Contrast 22, width 0,40–1,65 lần, gap 0,20 lần, ambiguity 0,12, gap frame 350 ms reset. WIDE/AMBIGUOUS không tạo center. Invalid frame/timestamp hoặc thiếu hàng dẫn LOST. |
| `path_geometry`, `phase3_path_tracking.json` | 2 quan sát tối thiểu gồm NORMAL; quality NORMAL 0,45, PARTIAL 0,55; khoảng hàng ≤50 px, fit RMS ≤25 mm, fit curvature ≤18 m⁻¹, confidence ≥0,40; calibration hợp lệ, điểm trong ảnh và phía trước. |
| `lookahead` / `path_tracking` | 130–230 mm (base 190 mm), confidence ≥0,45, giao điểm thực trong đoạn support, hai hàng kề, không ngoại suy; frame age 250 ms, timestamp/id monotonic. Thiếu giao điểm, support, calibration, geometry hoặc confidence làm motion invalid. |
| `pure_pursuit` | Command curvature ≤12 m⁻¹; heading/target/timestamp hữu hạn; cruise setpoint 0,12 m/s; giảm tốc theo confidence khi DEGRADED (factor 0,65); scale max angular 1,5 rad/s, wheel 0,19 m/s; acceleration 0,35 / 4 / 0,55 theo body/omega/wheel. |
| `autonomous.py` | Serial DISCONNECTED/FAULT, camera fault, frame age >180 ms hoặc id/timestamp lặp, LOST, thiếu lookahead, nonmetric, motion invalid, confidence <0,40, PWM cả hai 0, wheel âm hoặc không hữu hạn → STOP. USB gate cần ≥3 NORMAL, 2 NORMAL hỗ trợ target và confidence ≥0,60; marker 2,20× width; DEGRADED cần ≥4 NORMAL hoặc 3 hàng gần liên tục quality ≥0,75 và heading ≥0,55 rad; confidence 0,65 (ngoại lệ 0,60); episode 800 ms nếu Vision DEGRADED, frame 150 ms, phục hồi 3 TRACKING. Vision TRACKING/Path DEGRADED miễn episode nhưng còn support. |
| `wheel_pwm.py` | Cruise duty 210, thường min 180, max 255, ratio 1,417; bão hòa min 150 khi ratio vượt dải, wheel >0. PWM ratio không đảm bảo vận tốc. |
| `encoder_gate.py` | Mẫu ≤350 ms, counter không âm/giảm, ARM cần speed valid, cả hai tiến xung ≤500 ms, speed ready ≤800 ms; invalid speed sau startup STOP ngay. |
| `phase6_autonomous.py` | Profile camera đã đo và device khớp, firmware HELLO ol=5/pwm_max=255, ARM thủ công với path mới và serial LOCKED. STOP khi planner zero, Serial FAULT/DISCONNECTED, release, EOF hoặc hết `--seconds`; không tự resume; xác nhận STOP/PWM0 trong 600 ms. |
| `serial_service.py` | Session/boot/ARM token/capability, ACK/DONE 300 ms (HELLO/STOP ít nhất còn tối đa 2 retry nếu chưa ACK), telemetry timeout 800 ms/probe 450 ms, heartbeat 100 ms, command period 50 ms, motion age 180 ms, lease 200 ms (frame ngắn theo hạn còn lại), lỗi publish/duty/sequence hoặc permit hết → STOP. |
| `MotionLink.h/.cpp`, `DriveController.h/.cpp` | FIELD_LIMIT 10 s, ARM_EXPIRED 5 s khi chưa chạy, heartbeat 350 ms, lease ≤300 ms, loop 10 ms (gap >50 ms lỗi CONTROL_LATE), duty cap 255, motor IO/encoder IO/counter regression, direct PWM stall 2,5 s, encoder glitch filter 1 µs, watchdog 1 s, USB grace 30 ms ARMED / 600 ms LOCKED. Boot unsafe hoặc fault từ chối ARM. |

Các profile pivot, reverse recovery, manual và speed bench có thêm giới hạn riêng, nhưng không tham gia USB FIELD. Cấu hình experimental không kết hợp các profile đó.

## Giai đoạn 2 – Thay đổi riêng cho experimental

| Điều kiện | Cũ | Mới trong experimental | Tác động |
|---|---|---|---|
| Vision/Path trong cung đã xác nhận | STOP khi lỗi | `ARC_FALLBACK`, ghi lý do soft fault; encoder theo SVG | Có thể bám cung dù hình ảnh LOST; phụ thuộc vị trí đặt xe và độ chính xác odometry. |
| Correction Vision trong cung | Pure Pursuit là nguồn chính | Chỉ hiệu chỉnh curvature tối đa ±0,50 m⁻¹ khi current frame có TRACKING, confidence ≥0,60, 2 NORMAL support | Không đưa đích cũ hoặc lỗi vision vào encoder controller. |
| PWM mapping | 180–255 (150 khi bão hòa), cruise 210 | 0–255, PI riêng từng bánh + feed-forward đo thực tế, cruise target 0,12 m/s | Không có minimum duty, không áp ratio duty; PWM dưới ngưỡng khởi động có thể stall. |
| Encoder | 350 ms / 500 ms / speed ready 800 ms | 500 ms / 1.000 ms; count hợp lệ trước startup; speed valid ưu tiên, nếu estimator chưa ready thì lấy count delta | Mẫu tốc độ từ count có độ phân giải thấp; counter invalid/regression, mất telemetry, stall vẫn STOP. |
| Serial lease | 200 ms hoặc lease theo frame ngắn | 200 ms, nguồn thời điểm control loop mới (không dùng timestamp ảnh khi fallback) | Nếu loop không refresh trong 180 ms, permit/lease vẫn hết hạn. |
| MCU | ol=5, FIELD 10 s, ARM 5 s | ol=6, FIELD 60 s, ARM 10 s | Build độc lập, capability phải khớp. Watchdog/USB/heartbeat/driver/stall giữ nguyên. |
| Kết thúc cung | Theo vision hoặc STOP sớm | So sánh count từng bánh với chiều dài SVG, chuyển VISION_REACQUIRE | Sai số lượng tử xung, trượt bánh và tư thế vào cua phải được kiểm tra thực địa. |

## Giai đoạn 3 – SVG và quy trình thử

Nguồn `edge/config/PBL6_120x170cm.svg` là file SVG gốc do người vận hành cung cấp. Path `M100 335 V1350 A250 250 0 0 0 600 1350 V350 A250 250 0 0 1 1100 350 V1430`.

| Đoạn | Chiều | Chiều dài tâm | Quãng đường trái/phải | Xung trái/phải (65 mm, 20 xung/vòng) |
|---|---|---:|---:|---:|
| Cua 1 | Trái | 785,40 mm | 581,19 / 989,60 mm | 57 / 97 |
| Thẳng giữa | Tiến | 1.000 mm | 1.000 / 1.000 mm | 98 / 98 |
| Cua 2 | Phải | 785,40 mm | 989,60 / 581,19 mm | 97 / 57 |

Tỷ lệ tốc độ ngoài/trong 315/185 = 1,7027; với thân xe 0,12 m/s, mục tiêu ngoài 0,1512 và trong 0,0888 m/s. Độ cao camera 200 mm, hình chiếu camera trước trục bánh 150 mm. Operator đặt **trung điểm trục bánh** tại tiếp điểm bắt đầu cung được chọn, hướng theo đường thẳng vào cung; camera nhìn trước 150 mm. `both` bắt đầu ở đầu cua 1 và bao gồm đoạn thẳng giữa; không chạy đoạn đầu START hoặc đoạn END. Đạt xung đích cuối cùng phát STOP có lý do hoàn thành. Vision reacquire sau cua 1 có đoạn tiến tối đa 120 mm ở 0,06 m/s khi chưa thấy line; sau đó STOP nếu chưa đủ chất lượng. Trong đoạn thẳng, mất Vision thực sự vẫn STOP. SVG có marker trên đoạn thẳng, nên bài thử cả hai cần xác minh khả năng qua các vùng này.

### Hiệu chuẩn feed-forward có tải

Dữ liệu cũ chỉ có mức PWM 190 đủ 2 episode, chưa có bảng đơn điệu ≥3 mức. Thử bằng manual UI với xe không vướng dây và khu vực trống, 2 lượt mỗi mức 150, 170, 190, 210, 230, 250 (chỉ lưu các mức bánh quay ổn định, dừng nếu stall). Giữ khoảng 3–4 s, nhả nút giữa lượt. Dùng firmware FIELD hiện tại cho manual. Sau đó phân tích log thực tế trên Pi:

```bash
cd ~/pbl6-vision-phase5
py="$HOME/pbl6-vision-phase1/.venv-vision/bin/python"
"$py" scripts/manual_pwm_calibration.py /home/pi/DUONG-DAN-LOG/events.jsonl \
  --load-condition loaded --min-pwm 1 --output "$HOME/experimental-wheel-map.json"
```

Bảng phải có `measured=true`, `load_condition=loaded`, 3 điểm tăng đơn điệu trở lên mỗi bánh, bao phủ tốc độ 0,0888–0,1512 m/s. Không thay thế bằng dữ liệu synthetic/mock. Điểm (0,0) chỉ là anchor duty dừng; nội suy thấp và các gain PI là thử nghiệm, chưa xác nhận vận hành tải. Bộ điều khiển đo speed riêng từng bánh, anti-windup và clamp 0–255; tiến trình từng bánh hạn chế sai lệch tiến độ cung.

### DRY_RUN (firmware hiện tại được phép)

```bash
cd ~/pbl6-vision-phase5
py="$HOME/pbl6-vision-phase1/.venv-vision/bin/python"
port=/dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_10:BD:A3:62:57:9C-if00
run="$HOME/experimental-dry-$(date +%Y%m%d-%H%M%S)"
"$py" -u scripts/phase6_autonomous.py --mode AUTONOMOUS_DRY_RUN \
  --experimental-corner --experimental-route both --seconds 120 \
  --usb-profile edge/config/usb_webcam_measured_130mm.json --serial-port "$port" \
  --capture-lookahead-loss "$run" 2>&1 | tee "$run.log"
```

Đặt trục bánh tại đầu cua 1 và đẩy tay theo đường. Không ARM, ngắt nguồn motor. Theo dõi `ARC_FOLLOW`, `ARC_FALLBACK`, `VISION_REACQUIRE`, `STRAIGHT_FOLLOW` và `corner_progress`. Mục tiêu PWM bằng 0 nếu chưa có bảng; PWM áp dụng luôn 0. Có thể dùng `corner1` hoặc `corner2` để thử riêng. Dữ liệu xung unsigned nên chỉ thử tiến, đưa xe lùi bằng tay sẽ làm sai odometry.

### FIELD (sau khi có bảng và nạp firmware experimental theo xác nhận riêng)

Firmware build `pio run -d firmware/esp32s3 -e n8r2_pwm_experimental`. Serial V1 HELLO `ol=6,pwm_max=255,field=1`; ARM_PWM, SET_WHEEL_PWM, ACK/DONE và heartbeat giữ schema. Profile ol=5 không được ARM qua experimental và ol=6 không được ARM qua FIELD thường.

```bash
run="$HOME/experimental-field-$(date +%Y%m%d-%H%M%S)"
"$py" -u scripts/phase6_autonomous.py --mode AUTONOMOUS_FIELD \
  --experimental-corner --experimental-route corner1 --seconds 120 \
  --experimental-wheel-map "$HOME/experimental-wheel-map.json" \
  --usb-profile edge/config/usb_webcam_measured_130mm.json --serial-port "$port" \
  --capture-lookahead-loss "$run" 2>&1 | tee "$run.log"
```

Chỉ `ARM PWM FIELD` khi đúng tiếp điểm đầu cung, hướng xe đúng, khu vực thử trống và trạng thái READY/LOCKED. STOP/E_STOP/lease tiếp tục thu hồi quyền chuyển động. Kiểm tra từng cua riêng trước khi `--experimental-route both`. Giữ firmware hiện tại đến khi người vận hành xác nhận nạp, không tự chạy motor.

Log gồm robot mode, corner ID, tiến độ, mục tiêu/xung đo, actual velocity, PWM, lease age, Vision/Path confidence, Vision soft fault và hardware/control fault. Xem `field_run_stopped` và `stop_frame.stop_module` để xác định tầng dừng. Không kết luận đã vượt cua cho tới khi thử xe thật.

## Giai đoạn 4–7 – Kết quả thực tế ngày 20/12/2026

- PASS regression 181 bài Python, 37 vector Serial, host firmware (gồm capability ol=6 và giới hạn FIELD 60 giây), build hai environment `n8r2_pwm_field` và `n8r2_pwm_experimental`.
- PASS simulation hai cung liên tiếp với soft faults; counter regression, encoder stale, Serial fault, stall và startup timeout dẫn STOP. Bảng motor synthetic chỉ dùng trong test.
- PASS kiểm tra dry-run tĩnh trên Pi 10 giây sau bản cập nhật reader. USB Brio đạt khoảng 29,9–30 FPS sau khởi động, Serial LOCKED, mọi telemetry PWM thực tế 0/0. Counter [5072,4620] không thay đổi vì xe đứng yên. Log `data/usb-camera-migration/experimental-locked-dryrun-final.log`. Reader capture độc lập, chờ frame tối đa 50 ms; khi frame chưa có hoặc lỗi, vòng encoder vẫn cập nhật bằng timestamp điều khiển, không dùng frame cũ.
- HARDWARE_TEST_PENDING dry-run đẩy tay qua cả hai cung, hiệu chuẩn PWM/vận tốc có tải, nạp firmware ol=6, thử cua 1, cua 2 và cả hai. Firmware chỉ build offline, chưa upload.

### L??t ??y tay th?c t? sau dry-run t?nh

Log `experimental-dry-20261129-205503.log` ghi cua 1 t? baseline [5074,4620] ??n [5140,4718], delta [66,98], so v?i m?c ti?u [57,97]. ?? hai ng??ng xung ?? chuy?n VISION_REACQUIRE ? elapsed 24,237 s, nh?ng odometry ??c l??ng yaw 144.0? (delta 32 xung), ch?a ch?ng minh xe th?c s? quay ??ng 180?. Hai tr?ng th?i ARC_FOLLOW/ARC_FALLBACK ho?t ??ng trong khi vision DEGRADED/LOST, PWM th?c t? 0/0. VISION_REACQUIRE nh?n m?t frame ??t ? 24,308 s v? tho?t qu? s?m, frame 24,340 s thi?u support d?n STOP straight_vision_unavailable. Encoder telemetry ti?p t?c ??n [5324,4919] nh?ng state machine ?? kh?a, do ?? ch?a x?c nh?n cua 2.

?? s?a chuy?n tr?ng th?i c?n 5 frame ch?t l??ng h?p l? li?n ti?p trong gi?i h?n reacquire 120 mm, reset b? ??m khi soft fault. L?u target/actual pulse v? yaw theo t?ng ?o?n trong completed_segments, th?m reacquire_good_frames v?o log. Hai test m?i t?i hi?n t?t?x?u ngay sau cua v? gi?i h?n qu?ng ???ng; 8/8 test experimental PASS. ?? ??ng b? l?n Pi; th? ??y l?i hai cua ?ang pending.

### L??t dry-run l?p l?i

Log experimental-dry-20261129-205939.log: baseline [5324,4919]; chuy?n sang VISION_REACQUIRE v?i 69/99 xung (yaw 135?) l?c 14,575 s. ? 16,187 s ?? ?i th?m 11/17 xung (143 mm trung b?nh), kh?ng c? 5 frame li?n ti?p ?? support v? d?ng vision_reacquire_unavailable. PWM telemetry 0/0. Counter ti?p t?c do ??y tay ??n [5626,5217] sau STOP, kh?ng ch?ng minh cua 2.

?i?u ki?n k?t th?c cung ???c ch?nh ?? c?n c? hai ng??ng xung danh ??nh v? yaw trong sai s? m?t xung (4,5?). Khi m?t b?nh v??t m?c ti?u, n?u yaw c?n sai, ?i?u ch?nh m?c ti?u hai b?nh c?ng kho?ng xung ?? gi? ch?nh l?ch 40 xung; v? d? [69,99] -> [69,109], ch? b?nh ngo?i c?n m?c ti?u. B? ti?n ?? b? gi?i h?n t?i ?a 150 mm qu?ng ???ng t?m b? sung; v??t gi?i h?n ghi arc_yaw_correction_distance_limit. Kh?ng s?a h?nh h?c SVG, ???ng k?nh b?nh hay wheelbase theo d? li?u ??y tay. B? sung arc_effective_target_pulses, arc_yaw_deg v? arc_yaw_error_deg. Test experimental 10/10 PASS, ?? ??ng b? Pi. C?n x?c minh v?t l? g?c 180? v? s? ??m khi ??y quanh m?t cung t? ??ng ti?p ?i?m tr?c b?nh tr??c khi th? c? hai.

### L??t ki?m tra ri?ng cua 1 v? g?c encoder

Log experimental-dry-20261129-210540.log: baseline [5626,5234]. T?i 16,67 s delta [17,17] (tr?c b?nh ti?n kho?ng 174 mm nh?ng yaw 0?), sau ?? m?i t?ng yaw. D?ng t?i 28,361 s v?i delta [73,105], yaw 144?, arc_yaw_correction_distance_limit. Ng??i v?n h?nh x?c nh?n ??t xe tr?n ?o?n th?ng tr??c cua v? cu?i l??t ??y ?? th?ng h?ng sau 180?. Encoder cu?i l??t [5731,5377], delta [105,143], yaw 171?, ti?n trung b?nh kho?ng 1.266 mm khi t?nh c? ?o?n th?ng; kh?ng d?ng s? n?y l?m hi?u chu?n cung.

?? th?m CLI --experimental-approach-mm ?? ??nh ngh?a ?o?n ti?p c?n theo kho?ng c?ch ?o th?c t? trung ?i?m tr?c b?nh t?i ti?p ?i?m cung SVG. M?c ??nh 0 gi? ph??ng th?c ??t ngay ti?p ?i?m. V? d? ??t xe ??ng 200 mm tr??c cung r?i ch?y c?ng l?nh v?i --experimental-route corner1 --experimental-approach-mm 200. APPROACH ??m ri?ng kho?ng 20 xung/b?nh, chuy?n baseline t?i ti?p ?i?m (gi? ph?n xung d? trong m?u telemetry) v? ch? sau ?? t?nh cung 57/97. Log segment_kind v? segment_baseline_counts. N?u Vision thi?u d? li?u tr?n APPROACH v?n STOP; ARC_FALLBACK ti?p t?c theo c? ch? ?? c?. 11/11 test experimental PASS, ??ng b? Pi. Ki?m th? ??y tay theo v? tr? m?i ?ang pending.

### L??t APPROACH 200 mm v? replay

Log experimental-dry-20261129-211250.log: t?i elapsed 16,625 s, delta 19/21 xung t??ng ?ng t?m tr?c ?? ?i 204,2 mm v? yaw 9?. ?i?u ki?n c? c?n t?ng b?nh >=20 n?n kh?ng chuy?n cung, d?ng straight_vision_unavailable l?c 16,667 s. Ng??i v?n h?nh ti?p t?c ??y, encoder cu?i [5856,5521], m?i PWM telemetry 0/0.

?? s?a APPROACH k?t th?c theo trung b?nh hai b?nh; n?i suy count ? ti?p ?i?m n?u m?u v??t qua m?c ti?u, gi? heading ?? t?ch l?y ?? t?nh g?c c?n l?i c?a cung. V?i [19,21], yaw v?o cung 9?, target cung c?n l?i [54,92] v? t?ng g?c ??ch v?n 180?. Replay s? d?ng nguy?n chu?i raw encoder count t? l??t n?y (vision sau STOP ???c coi l? kh?ng ?? ?i?u ki?n hi?u ch?nh) cho chuy?n APPROACH -> ARC_FOLLOW l?c 16,625 s, ARC_FALLBACK l?c 16,667 s v? experimental_route_complete l?c 24,102 s, arc pulse [62,99], t?ng yaw 175,5?, trong tolerance m?t xung. ??y l? replay d? li?u ?? ?o, ch?a ph?i xe ch?y firmware m?i. 12/12 test experimental PASS, ?? ??ng b? Pi. Th? cua 2 v? c? hai cung c?n pending.

### Dry-run cua 2

Log experimental-dry-20261129-211755.log: sau frame APPROACH h?p l? ? 2,994 s, Vision DEGRADED l?c 3,039 s khi count 0/0, d?n straight_vision_unavailable. Encoder v?n b?o valid, kh?ng fault v? PWM telemetry lu?n 0/0. Th?m APPROACH_FALLBACK theo ?o?n ti?p c?n ?? ?o, t?c ?? m?c ti?u reacquire 0,06 m/s khi soft fault; Vision ch? hi?u ch?nh n?u ??t ch?t l??ng. Khi ??n ti?p ?i?m theo encoder, chuy?n ARC_FOLLOW/ARC_FALLBACK. Hardware fault/lease/stall v?n STOP. Replay raw count c?a l??t n?y, k? c? count sau STOP (m?u log th?a, n?i suy ti?p ?i?m), cho APPROACH_FALLBACK -> ARC_FALLBACK -> experimental_route_complete v?i t?ng yaw -175,5? v? arc pulse [88,53]. Replay PASS, 13/13 unit test experimental PASS, ??ng b? Pi. Ch?a x?c nh?n v?ng k?n ph?n c?ng.

### Dry-run hai cua li?n ti?p v? marker tr?n ?o?n th?ng

Log experimental-dry-20261129-212351.log: APPROACH v? cua 1 ho?n th?nh, arc target [54,92], actual [65,102], total yaw +175,5?. T? 20,142 s marker_suspected=true. Chuy?n ?o?n th?ng 21,133 s; t?i 22,337 s ?i th?m [12,12] xung, v?n LOST/marker n?n vision_reacquire_unavailable. Hai c?m marker SVG gi?a cua c? v? tr? d?c 252,5?347,5 mm v? 652,5?747,5 mm t? ??u ?o?n th?ng. Camera offset 150 mm, n?a v?ng quan s?t d?c 56,6 mm, margin th? nghi?m 60 mm. STRAIGHT_MARKER_FALLBACK cho ph?p odometry qua c?a s? d? ki?n, ngo?i c?a s? v?n gi?i h?n reacquire 120 mm v? 5 frame t?t. STRAIGHT_ARC_APPROACH cho ph?p odometry ? cu?i ?o?n th?ng khi camera ?? nh?n th?y cung ti?p theo (t? 793,4 mm tr?n ?o?n 1 m). ?o ?o?n th?ng b?ng trung b?nh xung, gi? ph?n xung d? qua ti?p ?i?m v? yaw ?? t?ch l?y cho cung k? ti?p.

Replay c?c m?u raw encoder/vision c? s?n c?a c?ng l??t ch?y cho c? hai cua ho?n th?nh l?c 37,539 s: APPROACH [20,23], cua 1 [65,102] yaw +175,5? t?nh c? entry; ?o?n th?ng [102,95] (kho?ng 1,006 m); cua 2 [86,51] yaw -184,5? t?nh c? entry, experimental_route_complete. ??y l? replay log th?c t? c? m?u th?a, kh?ng ph?i l??t FIELD th?c ch?y. 14/14 test experimental PASS, ?? ??ng b? Pi. C?n ki?m tra tr?c ti?p b?n c?p nh?t v? hi?u chu?n motor tr??c th? FIELD.

### Hi?u chu?n motor c? t?i

L??t pbl6-loaded-cal-20261129-213252.jsonl cho th?y 173/185 c? nhi?u l?n PWM c?p nh?ng kh?ng t?ng count; 180 c? 8/8 v? 2/2 xung trong hai l?n. 190 ch? m?t episode ?n ??nh 0,0726/0,0653 m/s, 200 ch? m?t episode ?n ??nh 0,1235/0,1320 m/s. Ch?a ?? ba m?c l?p l?i, kh?ng t?o b?ng gi?.

Th?m l?a ch?n --calibration-kick-pwm 220 trong manual drive, ch? ?p d?ng khi gi? n?t ti?n v? steering=0. Kick 220 trong 400 ms t? ??u m?i l?n gi? r?i chuy?n duty c?n ?o; lease/deadman/release gi? nguy?n. Log calibration_phase ?? analyzer lo?i startup kh?i steady-state. Analyzer b?o s? l??t, median, min/max, relative MAD ri?ng hai b?nh. 6/6 test manual/analyzer PASS. Phi?n hi?u chu?n m?i ?? m?, c?n ?o l?i 185,190,200,210,220, m?i m?c ?t nh?t hai l??t gi? 3?4 gi?y. Ch?a c? LUT h?p l? v? ch?a n?p firmware ol=6.

### B?ng feed-forward c? t?i ?? ?o

Ngu?n pbl6-loaded-kick-20261129-214452.jsonl, 10 episode ?n ??nh (2/m?c), kick 220 trong 400 ms. Median m/s tr?i/ph?i: 185 = 0,0418 / 0,0364; 190 = 0,0654 / 0,0666; 200 = 0,1296 / 0,1349; 210 = 0,1865 / 0,1956; 220 = 0,2622 / 0,2672. Relative MAD l?n nh?t 7,4%. B?ng t?ng ??n ?i?u v? bao ph? c? m?c ti?u 0,0888?0,1512 m/s, ???c l?u data/usb-camera-migration/experimental-wheel-map-loaded.json v? Pi ~/experimental-wheel-map.json. N?i suy cho 0,12 m/s: PWM 198,5/197,8; trong cua 0,0888 m/s ~193,6/193,2, ngo?i 0,1512 m/s ~203,8/202,7 t?y b?n.

Experimental controller s? d?ng kick 220/400 ms ri?ng t?ng b?nh khi m?c ti?u chuy?n t? 0 sang d??ng; ti?p theo feed-forward kh?ng PI trong 200 ms ?? qua transient, r?i feedback. Kh?i t?o gain PI theo ?? d?c ?o kho?ng 0,006 m/s/PWM: Kp 100 PWM/(m/s), Ki 50 PWM/m, integral limit 25 PWM; ??y l? gain th? nghi?m c?n x?c nh?n c? t?i. Kh?ng thay firmware driver PWM ho?c profile production.

### N?p firmware experimental v? ki?m tra tr??c ARM

Ng?y 20/12/2026 ng??i v?n h?nh x?c nh?n ?? ng?t t?i motor/L298N, k? b?nh v? n?i COM8. PlatformIO n?p n8r2_pwm_experimental th?nh c?ng, COM8 CH343. C? c?nh b?o Unicode khi hi?n th? ti?n ?? tr?n Windows, k?t qu? upload SUCCESS (exit 0). Pi sau reset nh?n USB Espressif, HELLO experimental capability ??ng (ol=6, pwm_max=255, boot_id 7CEA7F65). Prearm 8 gi?y c? b?ng loaded, serial LOCKED, fault NONE, encoder valid, PWM th?c 0/0; Vision LOST v? ch?a ??t xe tr?n line n?n planner IDLE_LOCKED. Kh?ng g?i ARM t? c?ng c?. Regression 191/191 Python v? 37 vector Serial PASS. Log data/usb-camera-migration/experimental-ol6-prearm.log. Th? xe th?t t?ng cua v?i operator ARM c?n pending.

### Hai l??t FIELD ??u ti?n v? hi?u ch?nh l?c l?i ??u cua

Logs experimental-field-20261129-215851.log v? 215924.log ??u ho?n th?nh theo encoder (180?, t?m 8,7 s sau ARM, fault NONE), nh?ng Vision m?t line t? s?m v? ng??i v?n h?nh x?c nh?n l?ch xa line. L??t 215924 t?i entry th?c t? 0,121/0,133 m/s, PWM 189/196; sau kho?ng 61 mm t? ??u cung (6/6 xung), yaw v?n kh?ng t?ng. B? PI c?n mang sai s? t?ch l?y t? APPROACH, curvature correction Vision c? th? gi?m ?? cong ngay ??u cung.

B?n s?a reset integral/correction khi chuy?n ?o?n, gi? startup state. Th?m curvature boost ??u cung 2,5 m?? gi?m d?n trong 200 mm, c?ng ph?n h?i thi?u yaw 5? sai s? rad d?a tr?n ?? d?i t?m ?? ?i/radius SVG; clamp boost 0?3 m??, gi?m n?u g?c quay v??t ti?n ??. B?nh ngo?i b? t?i ?a +8 PWM, b?nh trong gi?m t?i ?a 4 PWM trong tr?ng th?i FEEDBACK; kick v? settle gi? nguy?n. ?p d?ng c? hai chi?u cua, gi? cruise body 0,12 m/s, b?n k?nh SVG v? yaw ??ch 180?, tr?n PWM 255, c?c b?o v? hi?n c?. 16/16 test experimental PASS, ?? ??ng b? Pi. ??y l? tuning th? nghi?m, c?n ?o l?i m?c l?ch line v? yaw trong FIELD.

### Hi?u ch?nh g?t h?n g?n tho?t cua

Log experimental-field-20261129-220545.log: l??t ho?n th?nh 180? trong 7,228 s, fault NONE. T?i total yaw 148,5? (entry 18?), thi?u yaw so v?i ti?n ?? t?m cung 20,43?, PWM th?c 174/220, Vision LOST. Theo ph?n h?i operator, th?m exit curvature boost t?i ?a 1,0 m??, t?ng tuy?n t?nh t? 65% ??n 85% ph?n quay th?c t? c?n l?i c?a cung, b? gi?i h?n b?i thi?u yaw; t?ng boost gi? clamp 3,0 m?? v? PWM trim/gi?i h?n 255 gi? nguy?n. Khi yaw ??t ho?c v??t ti?n ??, exit boost=0. 17/17 experimental tests PASS v? ?? ??ng b? Pi. C?n x?c nh?n th?c ??a m?c l?ch line ? cu?i cung.

### So s?nh sau hi?u ch?nh cu?i cua (20/12/2026)

| Log FIELD | G?c quay cu?i theo encoder | L?ch ngang th?c t? theo ng??i v?n h?nh |
| --- | ---: | ---: |
| 220545 | 180? | kho?ng 5 cm |
| 220822 | 175,5? | kho?ng 12 cm |
| 220855 | 175,5? | kho?ng 12 cm |

T?ch ph?n c?c m?u encoder trong log cho t?a ?? ngang cu?i l?n l??t kho?ng -0,531, -0,595 v? -0,586 m so v?i tham chi?u -0,500 m. ??y l? ??c l??ng t? encoder, ph? thu?c t?n su?t log v? ?? tr??t b?nh. Sai l?ch ti?n ?? yaw ?? xu?t hi?n tr??c v?ng t?ng l?i cu?i cua n?n ch?a ?? b?ng ch?ng quy to?n b? sai l?ch cho th?nh ph?n n?y.

Kh?i ph?c arc_exit_boost_curvature = 0,0; gi? hi?u ch?nh ??u cua. FIELD y?u c?u ??t ?? s? xung ch?nh l?ch yaw m?c ti?u, dry-run gi? tolerance m?t xung. B? sung odometry_pose_m_rad, svg_reference_pose_m_rad, odometry_position_error_m, final_encoder_counts v? post_stop_encoder_delta ?? ph?n t?ch c?c l?n ch?y ti?p theo. 142/142 unit tests edge PASS. ?? ??ng b? ba t?p runtime sang Pi v? x?c minh py_compile. Th? FIELD ?? x?c nh?n ?? l?ch th?c t? c?n HARDWARE_TEST_PENDING.

### Dieu chinh chenhlech PWM theo yaw (20/12/2026)

Ba log FIELD 221634, 221703, 221734: encoder yaw 180 deg, vi tri ngang uoc tinh lech 83.5/87.7/94.4 mm, sai so doc +74.2/+114.0/+63.7 mm. Operator bao lech 110 mm va chua thoat cua thuc te. Entry yaw 18 deg ca ba luot, trung diem truc da lech khoang 50 mm luc vao cua. Giua cua, yaw thieu khoang 24-32 deg; banh trong do 0.09-0.11 m/s trong khi muc tieu 0.04-0.06 m/s. Ca ba ket thuc Vision LOST, vi vay encoder 180 deg khong xac nhan thoat cua thuc te.

Bo sung hieu chinh PWM theo yaw deficit trong ARC: 24 PWM/rad, gioi han 12 PWM moi banh, tang banh ngoai va giam banh trong, doi xung hai huong. APPROACH hieu chinh 3 PWM/xung chenh lech, gioi han 10 PWM moi banh. Chi ap dung FEEDBACK, giu kick/settle, cruise, SVG va firmware. Them arc_yaw_pwm_adjustment vao log. 143/143 edge unit tests PASS; da dong bo Pi. FIELD_PENDING.

### Corner 1 FIELD acceptance (20/12/2026)

Logs 222230, 222301, 222332: experimental_route_complete, yaw +180 deg, fault NONE, STOP PWM 0 confirmed in all three runs. Operator reports complete exit, physical lateral errors 2-5 cm. Encoder-estimated lateral errors 49.3, 44.1, 55.7 mm; longitudinal errors 79.7, 46.1, 46.8 mm. Corner 1 accepted by operator; retain current configuration for Corner 2. Vision alignment after exit remains pending integration. Corner 2 is right-hand, radius 250 mm, 180 deg, SVG wheel distances left 0.9896 m/right 0.5812 m. Test separate approach 200 mm with same loaded wheel map and firmware, then evaluate real exit and alignment.

### Corner 2 first FIELD trials (20/12/2026)

Logs 222651/222745/222824: operator reports lateral errors 15-20 cm and approximately 20 cm short of exit. 222651 and 222824 report -180 deg encoder turn but endpoint longitudinal error +268/+137 mm. 222745 stops at -166.5 deg with arc_yaw_correction_distance_limit. Right inner wheel repeatedly measures 0.09-0.12 m/s versus target 0.04-0.07 m/s. Mid-arc yaw deficit reaches 20-33 deg.

Right-turn only: additional inside wheel trim fades from 12 PWM over first 200 mm, plus measured overspeed feedback 300 PWM/(m/s), max 28 PWM, while yaw is behind or entering arc. Applied in FEEDBACK only; preserves existing left-turn tuning and safety limits. New diagnostic right_arc_inner_trim. 144/144 edge tests PASS, deployed to Pi. Corner 2 FIELD retest pending.

### Corner 2 second FIELD trials (20/12/2026)

Logs 223142/223205/223232: all three experimental_route_complete at -180 deg with fault NONE. Operator reports lateral error and distance to exit about 100 mm each. Estimated endpoint lateral error +57/+58/+52 mm; longitudinal error +9/+118/+97 mm. Mid-arc yaw lag remains up to 26 deg, right wheel overspeed about 0.03-0.05 m/s. Increase right arc entry trim from 12 to 16 PWM, overspeed gain 300 to 450 PWM/(m/s) with max 36, add right-only yaw deficit correction 40 PWM/rad capped at 18. Left-turn and nominal speed unchanged. 144/144 edge tests PASS, deployed to Pi; physical retest pending.

### Corner 2 third FIELD trials (20/12/2026)

Logs 223729/223840/223909: operator reports correct longitudinal exit, lateral separation 50-100 mm. Two runs complete at -180 deg, one stops arc_yaw_correction_distance_limit at -166.5 deg after alternating wheel stop/restart near exit. Encoder-estimated lateral errors +61/+29/+49 mm. In 223840 and 223729 the stopped wheel re-enters KICK at PWM 220 during terminal yaw correction, producing overshoot. Increase right-only yaw trim gain 40 to 48 PWM/rad, max 18 to 20. Right-turn terminal speed ramps from 0.12 to 0.10 m/s after 80% center progress; terminal reactivation uses feedback without 220 PWM kick. Preserve initial kick, stall/lease and left-turn settings. 145/145 edge unit tests PASS, deployed to Pi. FIELD retest pending.

### Corner 2 fourth FIELD trials (20/12/2026)

Logs 224244/224313/224340: all complete at -180 deg, fault NONE. Operator accepts lateral error 50 mm but reports exit is about 100 mm ahead. Encoder-estimated lateral error +27/+53/+41 mm; projected remaining exit tangent distance 80/79/53 mm. Retain the steering tuning. For a standalone Corner 2, after exact turn completion, add EXIT_ADVANCE only if the projected remaining distance exceeds 20 mm and is within 100 mm. Quantize to encoder pulses bounded by 100 mm, follow at reacquire speed 0.06 m/s with heading correction and no restart kick. Preserve original SVG endpoint reference and log exit_advance_m. Stop if projected remaining distance exceeds cap or marker suspected; existing faults/lease remain active. Both-route behavior unchanged. 147/147 edge tests PASS; deployed to Pi. FIELD confirmation pending.

### Exit advance lateral alignment (20/12/2026)

Per operator request, EXIT_ADVANCE can now steer toward the exit straight. For a rightward target, raise left and reduce right duty by up to 8 PWM per wheel, with a maximum curvature magnitude of 2.5 1/m. Use current valid Vision curvature when available; otherwise use the lateral error projected onto the SVG exit tangent and the current odometry heading, with 150 mm alignment lookahead. Disable equal-wheel progress correction during this short steering segment to avoid opposing the desired turn. Same 100 mm advance limit and 0.06 m/s target. Debug exit_alignment_source, exit_lateral_error_m and exit_alignment_curvature. 147/147 edge tests PASS including rightward steering assertion; deployed to Pi. FIELD retest pending.

### Corner 2 outer-wheel yaw correction (20/12/2026)

Latest run 225019 uses exit alignment; older 224735/224803 are advance-only. 225019 completes with projected longitudinal error -1.4 mm and lateral error +52.5 mm. EXIT_ADVANCE changes encoder yaw by only -4.5 deg, despite steering command -2.5 1/m; prior arc remains underturned by up to 20 deg at intermediate stages. Add a right-turn-only outer-wheel PWM correction 35 PWM/rad of yaw deficit, capped at 10 PWM, while both wheels have positive target speed in the arc. The stop/terminal single-wheel correction, exit alignment, cruise setpoint and Corner 1 tuning remain unchanged. New log right_arc_outer_yaw_pwm. 147/147 edge tests PASS, deployed to Pi. FIELD retest pending.

Latest 225254 FIELD with 10 PWM outer trim completed fault-free; estimated errors +36.4 mm lateral and +4.8 mm longitudinal; peak yaw deficit 18.72 deg. Per operator request, increase Corner 2 outer yaw gain to 50 PWM/rad and cap to 15 PWM. Existing exit control and left-turn tuning preserved. 147/147 edge tests PASS, deployed to Pi; retest pending.

After additional outer-wheel gain trials 225435/225507/225609, operator reports increased deviation. Logs indicate ongoing inner-wheel overspeed and lateral odometry errors 66/56/43 mm, longitudinal errors within 6 mm. Replace the one-sided 25 PWM correction with balanced +15/-15 PWM maximum, gain 50 PWM/rad, both wheel commands positive and yaw behind. Existing right-inner overspeed controller remains active. New paired inner yaw log. 147/147 tests PASS; deployed to Pi, FIELD pending.

Per operator request, raise paired Corner 2 yaw correction to +/-20 PWM (gain 67 PWM/rad) and EXIT_ADVANCE alignment correction to +/-28 PWM (20 PWM above 8 PWM previous cap). Both remain proportional to signed steering error; overall duty clamped to 0-255. 147/147 tests PASS, Pi loaded configuration verified; FIELD retest pending.

Logs 225942/230008: operator reports lateral separation increasing in second half of turn to about 100 mm. Encoder estimated final lateral errors 33/31 mm, indicating disagreement with physical position; longitudinal errors +32/-8 mm. Mid-to-late angular lag 7-13 deg and persistent right-wheel overspeed. 225942 stopped arc_exit_marker_suspected; 230008 completed exit advance. Right-only speed ramp now begins at 50% arc progress (0.12 to 0.10 m/s); additional balanced late yaw trim starts at 45%, ramps over 15% progress, gain 60 PWM/rad capped at 12 per wheel, zero on nonpositive yaw deficit or one-wheel correction. Existing marker/lease/stall rules retained. 148/148 edge tests PASS, Pi loaded values verified; FIELD retest pending.

### Late Corner 2 vision realignment (20/12/2026)

Logs 230259/230327: operator observed about 100 mm lateral error despite encoder estimates 25.6/20.7 mm; yaw deficit reduced but odometry did not match ground position. Retrieved four actual camera images at intermediate and stop frames; they show narrow multicolor stripe on tarp edge instead of broad black line. Added late right-turn vision steering from 45% progress, and during EXIT_ADVANCE. Require valid fresh ground lookahead, target and geometry confidence >=0.60, two target support rows among at least three verified normal rows, width perpendicular to local direction 55-145% of calibration, at least 60% dark neutral samples; require three distinct consecutive frames. Real Brio straight image accepted, all four latest captured stripe images rejected in offline pipeline replay. When confirmed, actual lookahead curvature and heading determine steering (clamp +/-6 1/m; EXIT_ADVANCE clamp +/-2.5), suppress odometry arc boost/skew/PWM yaw trims for current frame. On rejected evidence retain bounded experimental encoder fallback (no cached vision steering); marker and hardware limits unchanged. Corner 1 unchanged. 149/149 tests PASS, deployed to Pi; physical field verification pending. New fields late_vision_confirmed, late_vision_frames, late_vision_rejection, late_vision_curvature and state ARC_VISION_ALIGN.

### Early right-edge line support (20/12/2026)

Logs 231104/231145: no late Vision confirmation; both stopped arc_exit_marker_suspected at -180 deg. Original images 128/163/165 show genuine 30 mm black stripe already near right edge at heading -27/-45 deg, two valid lower normal rows and partial continuation, no valid circle intersection. Stop images 288/307 show floor and tarp edge, no line. Added ARC_EDGE_ALIGN for Corner 2 when two adjacent lower full black rows have physically consistent stripe width and dark neutral samples, rightward centers with forward progression, and a genuine clipped continuation on the right edge; use measured nearest normal ground point only. Two distinct frames confirm, clamp curvature -8 to -4 1/m; paired edge correction up to 16 PWM while both wheels have positive targets. No cached or fabricated target, guard rejects marker, stale frames and invalid evidence. Actual image replay: three edge-line images accepted, two no-line floor images and four prior colored stripe images rejected. 150/150 unit tests PASS, deployed to Pi. FIELD retest pending.

### Corner 2 encoder/ground disagreement (20/12/2026)

Logs 231657/231719/231746: ARC_EDGE_ALIGN is used before losing line; peak encoder yaw deficit 9.4/10.1/12.2 deg. All three stop at -180 deg with arc_exit_marker_suspected; estimated endpoint lateral errors 9/18/28 mm and longitudinal errors 44/46/20 mm. Operator observes outward drift beginning mid-arc. Five actual captured frames with verified normal stripe rows projected into SVG coordinates using the logged pose give radial residuals about +12..14, -4..-3, 0, -3, and -29..-28 mm respectively. This discrepancy exists before the line disappears. No ground truth final heading or measured loaded midpoint pose is available yet; do not infer a new wheelbase from endpoint odometry alone. Record signed heading and actual axle midpoint displacement at the 90 and 180 deg checkpoints, then fit effective yaw/distance calibration to measured ground pose. Existing geometry and PWM settings retained pending measurements.

### Provisional loaded Corner 2 yaw calibration (20/12/2026)

Operator reports about 60 mm lateral deviation, 60 mm short of exit and roughly 30 deg heading deficit when nominal encoder heading reads 180 deg. Treat true angle 150/180 as an approximate effective yaw scale 0.8333 under load. Set right_arc_effective_wheelbase_m to 0.156 m (=0.130/0.8333), use in loaded right-arc target wheel distances, yaw integration, steering setpoints, completion and bounded EXIT_ADVANCE; physical wheelbase stays 130 mm, dry-run remains nominal. For standalone full right arc at zero entry yaw, expected pulse targets change from 97/57 to 101/53, differential 40 to 48; raw 180 deg corresponds to corrected 150 deg, raw 216 to corrected 180 deg. Add raw and corrected yaw and effective track log fields. This is a provisional estimate from operator observation, not a measured physical track dimension or validated slip model. 151/151 tests PASS, Pi confirmed 0.156. FIELD retest and measured endpoint angle pending.

Loaded calibrated Corner 2 run 232404: operator reports physically accurate turn, but LEFT_STALL is latched at corrected yaw -172.5 deg, counts 103/57, target 105/57. During terminal correction right duty was 0, left duty increased to 224 with zero encoder speed. Following sessions remain FAULT/WAIT_ARM. Introduce calibrated right-turn terminal inner creep 0.035 m/s (limited to one third of outer target) only while right wheel nominal target is reached, right turn still behind and outside target remains positive. No extra yaw trim during this terminal creep; existing distance cap, fault and lease stay active. 151/151 tests PASS, synced. Inspect wheel freedom and clear latched FAULT manually before re-arming a fresh process; physical retest pending.

### Mirrored loaded corner profile (20/12/2026)

Operator accepted Corner 2 after terminal creep change; logs 233011 and 233135 complete with fault NONE. Per request, apply same tuned parameters in both directions, with independently configurable effective track left/right both initially 0.156 m. Left effective track is a provisional transfer, pending physical verification; nominal 0.130 m remains for straights/dry-run. Direction-neutral arc settings and diagnostics; old right-specific config keys load via compatibility mapping, existing right diagnostic fields retained. Mirror inside/outside PWM, terminal creep, edge observations and alignment, and allow bounded EXIT_ADVANCE for either standalone corner. Full route still uses its predefined connecting straight. 153/153 edge tests PASS including both-corner route, mirrored left partial observations, terminal creep and exit alignment. Pi verified effective tracks [0.156, 0.130, 0.156]. Use --experimental-route corner1 for physical retest.

### Integrated route next trial (20/12/2026)

Operator reports Corner 1 physically good. Log 233523 completed the arc and entered EXIT_ADVANCE (40.8 mm), then stopped arc_exit_marker_suspected with PWM zero confirmed, fault NONE; estimated endpoint error -25 mm lateral/+2 mm longitudinal. Do not classify the marker stop as route_complete. Corner 2 logs 233011/233135 completed without fault. Current two-arc mock suite 30/30 PASS. Next operator-supervised FIELD trial selects both, approach 200 mm, SVG arc 1 then connecting straight 1 m then arc 2. Record integrated completion and segment transitions, especially marker passage and Vision reacquisition; physical verification pending.

Integrated run 233859 reached Corner 2 at corrected -174 deg then latched RIGHT_STALL at counts 96/52. Terminal inner target 0.026 m/s was below the lowest measured loaded wheel-map speed; inner PWM 129-133, both encoder counts stopped increasing. Subsequent runs remain FAULT/WAIT_ARM. In terminal creep only, if a wheel has positive target and measured speed below target, bound its PWM below by that wheel's first measured loaded map duty (185 in installed map). Existing stall, lease, manual clear and bounds remain active. 154/154 tests PASS including floor and subsequent stall, Pi synced. Retest after checking wheel movement and CLEAR_FAULT when locked.

### Combined first-corner/straight handoff correction (20/12/2026)

Logs 234207/234350/234422/234529 stopped arc_yaw_correction_distance_limit before finishing Corner 1; 234611 completed both but operator reported some runs needed hand repositioning. In several Corner 1 frames the visible exit line was straight and nearly parallel while calibrated yaw was only 150-165 deg, raw arc encoder yaw 180-198 deg. The copied 156 mm right effective track appears too large for left-turn behavior. Trial left effective track 143 mm (nominal 55/99 pulses, differential 44); right remains 156 mm. In connecting straight, confirmed real ground lookahead with lateral target offset >=15 mm, outside next-arc approach and without marker, enables STRAIGHT_VISION_ALIGN at <=0.08 m/s, curvature <=3 1/m and paired PWM up to 12 per wheel. Equal-progress skew disabled during alignment so it cannot oppose steering. Existing marker windows, bounded reacquire, and overrun limit retained. 155/155 tests PASS, Pi verified 0.143/12. Physical retest pending; manual repositioning during a run invalidates the odometry of that run.

### Combined-route stability review (20/12/2026)

Eight recent combined runs 235101, 235203, 235256, 235350, 235455, 235620, 235709, 235800: three encoder route_complete (operator reports only one satisfactory physical run), four LEFT/RIGHT_STALL on connecting straight, one arc_yaw_correction_distance_limit at Corner 2. Actual samples show low-duty straight stall around 190-200 PWM, alignment suppressing steering whenever marker was suspected, and matching nominal straight 98 pulses regardless of first-arc endpoint. In 235350 count split 17/47 is inconsistent with stable straight running (possible wheel skid or external repositioning). Actual frame replay on 11 straight captures: two real normal-stripe observations accepted (marker and line), nine insufficient or wrong observations rejected, including printed S03/text and floor/edge.

Changes: use verified contiguous normal stripe rows on connecting straight even if other rows are marker; reject color/width/line-fit failures. Keep correction from measured ground point and heading. Align at target 0.10 m/s when offset >15 mm or heading error; nominal cruise 0.12. Straight fallback also min 0.10; duty assist 210 PWM only for positive target below measured speed with no pulses for >=0.30 s, existing stall trip stays active. Derive connecting straight target and marker-relative progress from projected SVG endpoint discrepancy, capped +/-100 mm, preserve nominal SVG reference. Anchor entry yaw for next corner to a recent credible straight heading and subsequent encoder delta within 0.30 m. 157/157 unit tests PASS including marker normal evidence, offset distance, stall assist and existing stall. Pi deployed and config verified. FIELD repeatability pending.
