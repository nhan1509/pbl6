# USB Brio 100 — PWM mapping và đo vận tốc bánh

## Căn cứ thực nghiệm

Phiên dry-run 130 mm ghi 30 mẫu `degraded_pwm_below_floor`; tỷ lệ vận tốc yêu cầu lớn nhất 2,52. 18/30 mẫu có tỷ lệ phù hợp với dải duty 180–255 nếu giả định tuyến tính. Với cua tâm line R=250 mm, B=130 mm, tỷ lệ vận tốc ngoài/trong theo động học vi sai là (250+65)/(250-65)=1,70, lớn hơn 255/180=1,42. Vì vậy cần đo đường đặc tính riêng của hai bánh, không coi tỷ lệ PWM là tỷ lệ vận tốc thật.

Đã tải bản ghi manual cũ từ Pi. File lớn nhất chứa 772 `drive_sample`, PWM 190/190 thường chỉ xuất hiện 1–2 mẫu liên tục. Bộ phân tích yêu cầu PWM áp dụng khớp lệnh, tiến thẳng, encoder hợp lệ, tuổi mẫu <=0,25 s, loại 0,4 s đầu, cửa sổ ít nhất 1 s và mỗi bánh ít nhất 5 xung. Không có episode đủ tiêu chí trong log cũ. Không tạo LUT giả từ log này.

## Thay đổi phần mềm

`control/wheel_pwm.py` dùng cùng một hệ số scale cho hai vận tốc yêu cầu, sau đó đảo hàm LUT riêng cho từng bánh. Nếu không có LUT, `DUTY_RATIO_PREVIEW` chỉ mô phỏng tỷ lệ duty. Trường hợp tỷ lệ không thể thực hiện trong giới hạn được báo `wheel_ratio_unreachable`; không tự cắt một bánh hoặc dùng duty dưới ngưỡng. Mode chỉ mở bằng `--pwm-preview` trong USB AUTONOMOUS_DRY_RUN, Serial phải LOCKED. Với DEGRADED require ít nhất ba hàng bình thường, hai hàng hỗ trợ target thật, confidence >=0,60. Không thay đổi planner mặc định hoặc firmware. LUT đo thật chỉ dùng preview trong giai đoạn này.

Replay 40 PNG sự kiện thực nghiệm với profile 130 mm, reset mỗi nhóm 5 frame:

| Planner | PWM dự kiến hợp lệ | Dừng vì floor | Tỷ lệ vượt dải | Support thiếu |
|---|---:|---:|---:|---:|
| Legacy dry-run | 12 | 28 | 0 | 0 |
| DUTY_RATIO_PREVIEW | 25 | 0 | 12 | 3 |

Chi tiết `data/usb-camera-migration/brio100-pwm-preview-ab.json`. Đây là 40 ảnh được chọn quanh lỗi, không phải toàn tuyến. Preview thực trên Pi 20 s, 100 telemetry, không mất kết nối, mọi PWM áp dụng 0/0. File `brio100-pwm-preview.log` trong cùng thư mục.

## Bài đo có người vận hành

Firmware FIELD 6.2.1-drive-polarity đảo polarity hai motor và hoán đổi cặp motor–encoder logic theo đầu xe mới. Bánh trái mới dùng motor GPIO 7/8/9 và encoder GPIO 40; bánh phải mới dùng motor GPIO 4/5/6 và encoder GPIO 39. Phần cứng/pinout không đổi. Telemetry, stall monitor và số đếm đều dùng thứ tự logic mới. Kiểm tra hướng tiến/lùi, trái/phải và encoder tương ứng trên giá kê trước khi thu bảng mới; dữ liệu chiều cũ không được dùng để hiệu chuẩn cho hướng mới.

Kê chắc hai bánh và bảo đảm dây không vướng. Chạy manual drive USB qua UI, điều khiển hoàn toàn do người vận hành, không phát lệnh tự động. Chọn hướng TIẾN, steering 0, nhấn giữ **3 giây**, nhả nút và chờ bánh đứng yên. Thử PWM 180, 200, 220, 240, 250, mỗi mức hai lần. Nếu bánh không quay ở mức thấp hoặc có lỗi, STOP và ghi nhận mức đó. Một lượt chạy trên giá kê chỉ cho đặc tính không tải. Bài đo có tải cần xác nhận riêng trên đường trống với tốc độ phù hợp; không dùng đường đặc tính không tải như calibration thực tế trên bạt.

```bash
cd ~/pbl6-vision-phase5
py="$HOME/pbl6-vision-phase1/.venv-vision/bin/python"
port=/dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_10:BD:A3:62:57:9C-if00
out="$HOME/pbl6-pwm-calibration-$(date +%Y%m%d-%H%M%S)"
"$py" -u scripts/manual_drive.py --usb-profile edge/config/usb_webcam_measured_130mm.json \
  --serial-port "$port" --port 8082 --output "$out"
```

Từ Windows, tunnel `ssh -4 -N -o HostKeyAlias=tomato -o StrictHostKeyChecking=yes -o ExitOnForwardFailure=yes -L 127.0.0.1:18082:127.0.0.1:8082 pi@192.168.2.2`. Mở `http://127.0.0.1:18082/`, nhập token terminal Pi, ARM thủ công. Sau bài đo STOP rồi thoát Ctrl+C. Phân tích log:

```bash
"$py" scripts/manual_pwm_calibration.py "$out/events.jsonl" \
  --load-condition lifted --output "$out/wheel-map.json"
```

Nếu có ít nhất ba mức PWM đo hai lần, vận tốc tăng đơn điệu, analyzer tạo bảng 2 bánh. Nếu thiếu thì báo `INSUFFICIENT_STEADY_STATE_DATA`. Đường đặc tính có thể đưa vào dry-run qua `--pwm-preview --wheel-map "$out/wheel-map.json"`. Không mở FIELD khi chưa hoàn thành hiệu chuẩn và kiểm tra điều kiện thực địa.

## Lượt FIELD thử nghiệm có giới hạn theo yêu cầu người vận hành

Sau khi đổi mapping motor–encoder, người vận hành đã xác nhận chiều chạy đúng và yêu cầu thử trên mặt đường. Log manual mới có các lệnh tiến 173, 185, 190, 200, 213 PWM, nhưng chỉ PWM 190 có cửa sổ ổn định đủ tiêu chí. Năm episode 190 có vận tốc biến thiên lớn, do đó chưa đủ LUT và không xác nhận tốc độ thực từ PWM. Đã thêm opt-in `--usb-field-trial` cho profile USB đo thực tế. Chế độ này dùng duty ratio thử nghiệm (không phải LUT vận tốc), 180–255, hai bánh chỉ tiến, giữ 190 mm tham chiếu và 130 mm minimum theo kết quả replay. Không có auto ARM. Cần support thật, encoder mới/hợp lệ, không nghi ngờ marker, không line LOST; DEGRADED sử dụng lease ngắn và giới hạn episode hiện có. Tỷ lệ vượt dải vẫn STOP. Giới hạn FIELD 10 giây của firmware còn hiệu lực. Chạy trên tuyến trống, người vận hành giữ quyền dừng vật lý.

```bash
cd ~/pbl6-vision-phase5
py="$HOME/pbl6-vision-phase1/.venv-vision/bin/python"
port=/dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_10:BD:A3:62:57:9C-if00
run="$HOME/usb-field-trial-$(date +%Y%m%d-%H%M%S)"
"$py" -u scripts/phase6_autonomous.py --mode AUTONOMOUS_FIELD --usb-field-trial \
  --seconds 180 --usb-profile edge/config/usb_webcam_measured_130mm.json \
  --serial-port "$port" --capture-lookahead-loss "$run" 2>&1 | tee "$run.log"
```

Kiểm tra status TRACKING/LOCKED, PWM áp dụng 0/0, encoder valid. Gõ `ARM PWM FIELD` trong terminal đang chạy khi đã đặt xe trên đường trống. Một lượt ARM tối đa 10 giây; STOP hoặc E_STOP từ terminal thu hồi quyền. Khi dừng, đọc `grep -F '"event": "field_run_stopped"' "$run.log"`. Lượt thử này nhằm đo phản hồi xe, chưa xác nhận hoàn thành cua hoặc LUT động cơ.

## Khắc phục encoder tại frame 309

Lượt FIELD đầu dừng 330 ms sau ARM, PWM 193/187, Vision/Path TRACKING, lookahead 172,5 mm. Count trước ARM [4303,3817], tại STOP [4304,3819]; tốc độ trái invalid vì mới có một xung. Tám mẫu LOCKED khác có tuổi encoder âm do race đọc clock và tuple từ Serial worker. Đã snapshot các tuple trước clock, dùng cùng mẫu trong planner/log. `FieldTrialEncoderGate` yêu cầu mẫu mới <=350 ms, count nguyên không âm và không giảm; lúc ARM ban đầu yêu cầu cả hai speed valid. Trong startup, cho tối đa 500 ms để cả hai bánh có tiến triển xung, tốc độ phải valid cả hai không quá 800 ms. Khi đã ổn định, invalid speed dẫn đến STOP ngay. Mất mẫu, counter giảm, LOST, fault và lease vẫn dừng. Không thay đổi firmware, PWM, lookahead hoặc giới hạn FIELD. Host test tái hiện [4303,3817] → [4304,3819] với validity [false,true], xác minh hồi phục, no progress, stale và timeout. Pi đã đồng bộ bản sửa.

## FIELD trial ? ph?n h?i encoder v? th?i h?n l?nh

Ba l??t th? 18:50?18:53 cho th?y encoder ?? qua startup v? m?u t?i STOP h?p l? c? hai b?nh. Frame 311 y?u c?u t?c ?? 0.09875/0.14125 m/s (t? l? 1.430), PWM tr??c STOP 180/235 v? t?c ?? ?o 0.114/0.172 m/s (t? l? 1.509). Frame 1493 y?u c?u t? l? 1.419 nh?ng t?c ?? ?o 0.125/0.222 m/s (t? l? 1.776). Gi?i h?n t? l? duty 255/180 = 1.417 g?y t? ch?i d? ??p ?ng ??ng c? th?c t? c? th? ??t t? l? c?n thi?t.

Khi ?nh x? duty danh ??nh kh?ng kh? thi, USB FIELD trial th? ?nh x? theo ??p ?ng c?c b? t? PWM v? v?n t?c ?o c?a t?ng b?nh. Ch? s? d?ng telemetry m?i, valid, ?? qua startup, ARM, kh?ng fault v? d?u ch?nh l?ch b?nh ph? h?p; hi?u ch?nh t?i ?a 12 PWM m?i b?nh so v?i m?u ?? ?p d?ng, gi? d?i 180?255. Kh?ng coi ??y l? LUT ?? hi?u chu?n. N?u thi?u b?ng ch?ng ho?c kh?ng c? ?nh x? kh? thi, v?n STOP.

Frame 91 c?p lease ch? 30 ms, ng?n h?n chu k? ?nh kho?ng 33 ms; frame 92 ?? TRACKING nh?ng ph?t sinh timeout v? LEASE_EXPIRED. USB trial t?ng ng?n s?ch m?i frame DEGRADED t? 70 l?n 150 ms, gi? gi?i h?n episode 300 ms t?i Pi, lease MCU h?u h?n, STOP, watchdog, encoder gate v? gi?i h?n FIELD. Ba frame TRACKING li?n ti?p v?n c?n ?? k?t th?c episode. Kh?ng thay firmware/Serial contract.

Regression host PASS, g?m t?i hi?n t? l? th?c t?, feedback stale v? chuy?n DEGRADED ? TRACKING. Ba file runtime ?? ??ng b? Pi v? py_compile PASS. Th? ch?y th?t b?n n?y c?n HARDWARE_TEST_PENDING.

## USB FIELD trial PWM 210 v? k?t qu? l??t 20:14?20:16

PWM h?nh tr?nh 210, gi?i h?n 180?255. Frame 188 v? 111 h?t episode DEGRADED 300 ms d? ??ch c?n h?p l?; frame 129 v? 115 y?u c?u t? l? kho?ng 1.439 v? 1.449, v??t 255/180 kho?ng 1.6?2.3%. USB trial t?ng episode l?n 800 ms, lease m?i frame gi? 150 ms. Khi ratio danh ??nh v??t kh?ng qu? 3% v? ?nh x? quan s?t ch?a kh? thi, s? d?ng m?u encoder/PWM m?i h?p l? v? ??ng h??ng ?? hi?u ch?nh b?nh ngo?i t?i ?a 12 PWM, gi? d?i 180?255. C?c tr??ng h?p thi?u support, LOST, stale, marker v? fault v?n STOP. C?c m?c n?y l? c?u h?nh th? nghi?m, ch?a x?c nh?n ho?n th?nh cua.

Frame 109 (20:20:22): ratio y?u c?u 1.426, PWM th?c t? 230/190, v?n t?c 0.212/0.219 m/s. Tr??ng h?p t? l? g?n gi?i h?n, PWM ?? ??ng h??ng, v?n t?c t?c th?i g?n b?ng nhau (b?nh ngo?i ??t ?t nh?t 90% t?c ?? b?nh trong), cho ti?p c?n gi?i h?n duty v?i b??c t?i ?a 12 PWM m?i b?nh. M?u log cho k?t qu? 242/180. V?n y?u c?u telemetry h?p l?, kh?ng ??i h??ng b?nh v? STOP khi ph?n h?i sai h??ng ??ng k?. Test host PASS, th? th?c t? pending.

## USB FIELD trial ? ?u ti?n b?m line theo Vision

Frame 165 y?u c?u t? l? 1.494, duty danh ??nh 252/168, feedback 242/180 v? t?c ?? 0.275/0.227 m/s. Ph?n ki?m tra t? l? danh ??nh v?n ch?n chuy?n ??ng d? vision/path TRACKING. B?n th? m?i thay ri?ng ?nh x? USB FIELD khi t? l? v??t d?i b?ng b?o h?a b?nh ngo?i t?i ?a 255, b?nh trong t?i thi?u 150; c?c t? l? v?a d?i v?n d?ng mapper hi?n c? v? h?nh tr?nh 210. Frame 165 cho duty 255/171. Kh?ng ph? thu?c hi?u ch?nh t?c ?? encoder ch?a hi?u chu?n ?? cho ph?p t? l? duty. N?u Vision TRACKING, Path DEGRADED nh?ng v?n ?? support hi?n t?i, ti?p t?c v?i lease frame 150 ms m? kh?ng ?p timeout episode 800 ms; Vision DEGRADED th?c s? v?n c? gi?i h?n episode, LOST/fault/stale/marker/m?t encoder v?n STOP. Gi? firmware, interlock, watchdog v? gi?i h?n FIELD. C?u h?nh 150 l? ng??ng th? khi cua, kh? n?ng quay c? t?i c?n pending.
