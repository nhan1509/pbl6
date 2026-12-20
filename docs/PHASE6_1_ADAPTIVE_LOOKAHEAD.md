# PBL6 Phase 6.1 — Adaptive Lookahead

## Audit

Phase 3 đã có `lookahead` dùng độ cong và vận tốc, nhưng chỉ tìm giao điểm ở một bán kính. Profile `ground-200mm` của Phase 6 dùng Fixed 0,190 m. `PathTracking` gọi bộ chọn khi `PathGeometry` đã fit được đường tâm. Nếu bộ chọn trả về rỗng, nó trả `lookahead_unavailable`. Một bán kính có thể thiếu nghiệm phía trước hoặc chỉ cắt đường tâm ở chỗ rời khoảng scanline liên tục hay ra ngoài ảnh. Thiếu hiệu chuẩn, đường tâm hoặc dữ liệu mới cũng có thể yêu cầu STOP ở các bước khác của pipeline.

Log FIELD trước đây ghi frame 308 còn Vision `TRACKING` khi mất lookahead và frame 309 xác nhận `STOP`. Frame 628 trong ảnh preview ghi một đích đã hồi phục, Serial vẫn `LOCKED` và PWM thực bằng 0. Chưa có ảnh hay khoảng support của frame 308 để xác định nhánh loại đích chính xác.

Phase 5 từng giới hạn PWM 170. Phase 6 đã chốt lại PWM cơ bản 190, trần 200 và sàn 170 cho PWM dương khi bám line. PWM dự kiến 184/196 trong ảnh nằm trong dải này. Phase 6.1 giữ cấu hình PWM, quyền chuyển động và đường STOP hiện có.

## Cách chọn điểm

Profile metric `ground-200mm` dùng Adaptive mặc định. Các tham số khởi tạo nằm trong `edge/config/phase3_path_tracking.json`.

| Tham số | Giá trị |
| --- | --- |
| Fixed tham chiếu, bán kính cơ bản | 0,190 m |
| Khoảng Adaptive | 0,150–0,230 m |
| Hệ số vận tốc | 0,150 s |
| Hệ số độ cong đường tâm | 0,060 m |
| Hệ số EMA bán kính | 0,50 |
| Xét vùng quan sát / ngoại suy | Có / tắt |

Tính `L_desired = clamp((L_base + kv * abs(v)) / (1 + kc * abs(path_curvature)))`. Pi chỉ dùng trung bình độ lớn vận tốc hai bánh tính theo m/s khi hai encoder hợp lệ, không báo lỗi, hai mẫu còn mới trong 350 ms và chênh thời điểm nhận tối đa 80 ms. Khi thiếu vận tốc thì dùng độ cong. Khi độ cong thiếu hoặc ngoài giới hạn thì dùng bán kính cơ bản. Web và log ghi `velocity_used` và `curvature_used`.

`PathGeometry` dùng các scanline đủ điều kiện và khoảng nối giữa hai hàng có bằng chứng. Bộ chọn nối những khoảng có chung mút, giữ nguyên các khoảng bị ngắt, giới hạn theo vùng ảnh rồi chừa biên 0,2 mm hoặc một phần tư đoạn ngắn. Min/max bán kính được tính trên từng đoạn bằng hai đầu và các cực trị. Bộ chọn giao từng khoảng với dải cấu hình, chiếu bán kính mong muốn về khoảng gần nhất, làm mượt rồi chiếu lại trước khi tìm nghiệm trên đường tâm của frame hiện tại. `target_support_rows` ghi cặp hàng gốc của đích. Điểm phải ở trước trục bánh, có support, đủ confidence và nằm trong ảnh.

Pure Pursuit vẫn dùng `hypot(target_x, target_y)` với X dương sang phải, Y dương về trước và độ cong lệnh dương là rẽ trái. Adaptive dùng độ cong đường tâm. Log phân biệt hai giá trị. Bộ lọc chỉ giữ bán kính, reset khi STOP, dữ liệu cũ, mất line, lỗi camera, đổi hiệu chuẩn hoặc reset phiên. Khi không có đích hợp lệ, các điều kiện STOP và yêu cầu ARM lại vẫn áp dụng.

`lookahead_debug.reject_reason` phân biệt các trường hợp:

- `NO_VALID_PATH`, `INSUFFICIENT_SUPPORT`, `LOW_CONFIDENCE` khi thiếu bằng chứng từ Vision và hình học.
- `NO_OBSERVED_RADIUS_INTERVAL`, `NO_RADIUS_INTERSECTION`, `OUTSIDE_OBSERVED_PATH`, `OUTSIDE_IMAGE`, `TARGET_BEHIND_ROBOT` khi kiểm tra giao điểm và vùng quan sát.
- `INVALID_CALIBRATION`, `INVALID_GEOMETRY`, `EXCESSIVE_CURVATURE`, `STALE_FRAME` khi điều kiện đầu vào hoặc giới hạn lệnh không đạt.

## Chép bản cập nhật lên Pi

Chạy ở thư mục gốc repo trong PowerShell. Dùng bản Phase 5/6 đã có trên Pi. `camera_debug.py` là phụ thuộc preview hiện có được chép kèm.

```powershell
$piTarget = 'pi@192.168.2.2'
$piRepo = '/home/pi/pbl6-vision-phase5'
scp -4 -o HostKeyAlias=tomato scripts/phase6_autonomous.py scripts/autonomous_web.py scripts/path_simulate.py scripts/lookahead_record.py scripts/camera_debug.py "${piTarget}:${piRepo}/scripts/"
scp -4 -o HostKeyAlias=tomato edge/config/phase3_path_tracking.json "${piTarget}:${piRepo}/edge/config/"
scp -4 -o HostKeyAlias=tomato edge/src/pbl6_edge/control/path_tracking.py "${piTarget}:${piRepo}/edge/src/pbl6_edge/control/"
scp -4 -o HostKeyAlias=tomato edge/src/pbl6_edge/control/lookahead/__init__.py "${piTarget}:${piRepo}/edge/src/pbl6_edge/control/lookahead/"
scp -4 -o HostKeyAlias=tomato edge/src/pbl6_edge/control/path_geometry/__init__.py "${piTarget}:${piRepo}/edge/src/pbl6_edge/control/path_geometry/"
```

## Kiểm thử trên Raspberry Pi

Xác nhận nguồn tải motor đã ngắt và tuyến trống trước khi kiểm thử. Dừng preview cũ nếu đang giữ camera hoặc cổng 8081. Dùng `AUTONOMOUS_DRY_RUN`, đẩy xe bằng tay qua đúng đoạn cua. Giữ nguyên chiều đẩy, gá và ánh sáng giữa hai lượt Adaptive và Fixed. Nếu Serial báo đầu ra ngoài 0, dừng lượt kiểm thử và đối chiếu trạng thái ESP32.

```bash
cd ~/pbl6-vision-phase5
py="$HOME/pbl6-vision-phase1/.venv-vision/bin/python"
port=/dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_10:BD:A3:62:57:9C-if00
variant=adaptive
run="$HOME/pbl6-phase61-$variant-$(date +%Y%m%d-%H%M%S)"
set -o pipefail
"$py" -u scripts/phase6_autonomous.py --mode AUTONOMOUS_DRY_RUN --seconds 60 \
  --serial-port "$port" --lookahead-mode "$variant" \
  --capture-lookahead-loss "$run" 2>&1 | tee "$run.log"
```

Lệnh trên chạy Adaptive. Để lấy lượt đối chứng, đổi `variant=fixed` và chạy lại cả khối. Kiểm tra `"mode": "ADAPTIVE"` trong `lookahead_debug` trước khi đẩy xe ở lượt Adaptive.

Mở tunnel từ PowerShell và giữ cửa sổ đó mở. Preview được phục vụ ở `http://127.0.0.1:18081/`, JSON ở `/status.json`.

```powershell
ssh -4 -N -o HostKeyAlias=tomato -o ExitOnForwardFailure=yes -L 127.0.0.1:18081:127.0.0.1:8081 pi@192.168.2.2
```

Kiểm tra `LOCKED`, `applied_pwm=[0,0]`, vùng support và cặp hàng thật của đích. Xem lý do của frame bị loại và `last_stop_reason` sau khi ảnh đã hồi phục. Overlay hiện đường tâm trong khoảng được quan sát, vùng có thể chọn, dấu cộng cho Fixed 0,190 m khi có nghiệm và vòng tròn cho điểm được chọn.

Khi có `lookahead_unavailable`, mỗi thư mục `stop-*` ghi tối đa hai frame trước và hai frame sau, ảnh PNG gốc, mask, overlay scanline, overlay đường tâm và `metadata.json`. Metadata ghi `stop_frame_id` và vai trò từng frame. Bộ ghi chạy riêng với hàng đợi tối đa hai sự kiện, tám lần thu và 24 MiB mỗi thư mục lượt chạy. Log ghi nếu bỏ mẫu do hàng đợi đầy hoặc hết dung lượng. Trong dry run, frame `stop` là frame dẫn tới quyết định dừng khi đầu ra đã khóa.

```bash
grep -E '"stop_reason": "lookahead_unavailable"|"event": "lookahead_capture_(saved|skipped|failed)"' "$run.log"
```

Dùng cùng ảnh gốc quanh một sự kiện để so sánh trên Pi. Chọn một thư mục `stop-*` vừa tạo.

```bash
event_dir=$(find "$run" -mindepth 1 -maxdepth 1 -type d -name 'stop-*' | sort | head -n 1)
if [ -n "$event_dir" ]; then
  "$py" scripts/path_simulate.py "$event_dir/originals" --sequence --compare-lookahead \
    --output "$event_dir/replay-$(date +%Y%m%d-%H%M%S)"
fi
```

Tiêu chí xác minh gồm đích nằm trong vùng support hiện tại, log xác định được frame gây STOP, không sinh lệnh hợp lệ với `LOST`, `CAMERA_FAULT` hay `STALE`, và latency của Pi phù hợp nhịp camera. Lưu log hai lượt cùng các thư mục sự kiện. Trạng thái Raspberry Pi hiện là `HARDWARE_TEST_PENDING`.

## Bài thử FIELD cho một frame DEGRADED

Sau khi người vận hành xác nhận tuyến thử trống và công tắc cắt nguồn tải sẵn sàng, dùng cờ `--field-degraded-grace` để thử chính sách mới. Sau ARM, chính sách yêu cầu ba frame `TRACKING` liên tiếp trước khi có thể chấp nhận một frame `DEGRADED`. Frame đó cần hai hàng scanline hỗ trợ đích của chính nó. Nếu cần đưa PWM lên sàn 170, Pi nhân hai PWM với cùng hệ số. Cặp mới phải giữ trong trần 200 và có PWM lớn nhất lẫn tổng PWM không vượt cặp lệnh `TRACKING` trước đó. Đây là giới hạn duty, chưa phải kết quả đo vận tốc dưới tải. Frame tiếp theo phải trở lại `TRACKING`. Cần ba frame `TRACKING` liên tiếp trước khi dùng ngoại lệ lần nữa.

Pi giới hạn quyền của frame `DEGRADED` đến 70 ms kể từ dấu thời gian frame. Lệnh `SET_WHEEL_PWM` của frame này dùng phần thời gian còn lại làm lease, qua tham số Serial V1 hiện có. Các lệnh `TRACKING` giữ lease mặc định. ESP32 giới hạn thời gian FIELD sau mỗi ARM. Xem mục FIELD 10 giây bên dưới để dùng bản firmware mới. Khi xe đã dừng, cần ARM thủ công cho lượt mới.

Nếu Pi đã có bản Phase 6.1 Adaptive, chỉ cần chép các tệp cập nhật sau từ PowerShell ở gốc repo.

```powershell
$piTarget = 'pi@192.168.2.2'
$piRepo = '/home/pi/pbl6-vision-phase5'
scp -4 -o HostKeyAlias=tomato scripts/phase6_autonomous.py scripts/lookahead_record.py "${piTarget}:${piRepo}/scripts/"
scp -4 -o HostKeyAlias=tomato edge/src/pbl6_edge/control/autonomous.py "${piTarget}:${piRepo}/edge/src/pbl6_edge/control/"
scp -4 -o HostKeyAlias=tomato edge/src/pbl6_edge/communication/serial_service.py "${piTarget}:${piRepo}/edge/src/pbl6_edge/communication/"
```

Trên Pi, chạy trong terminal SSH tương tác.

```bash
cd ~/pbl6-vision-phase5
py="$HOME/pbl6-vision-phase1/.venv-vision/bin/python"
port=/dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_10:BD:A3:62:57:9C-if00
run="$HOME/pbl6-field-grace-$(date +%Y%m%d-%H%M%S)"
set -o pipefail
"$py" -u scripts/phase6_autonomous.py --mode AUTONOMOUS_FIELD --seconds 60 \
  --serial-port "$port" --field-degraded-grace --capture-lookahead-loss "$run" \
  2>&1 | tee "$run.log"
```

Chờ `LOCKED`, PWM thực `[0,0]`, `pwm_field=true`, Vision và Path `TRACKING`, rồi gõ `ARM PWM FIELD` trong terminal đang chạy. Dùng `E_STOP` hoặc công tắc cắt tải để dừng khẩn. Log ghi `raw_pwm` trước bước đưa PWM lên sàn, `target_pwm` sau quyết định và `field_degraded_frame_allowed` khi Pi chấp nhận frame. `field_degraded_pwm_tx` ghi frame, PWM và lease thực sự đã gửi qua Serial. `applied_pwm` ghi PWM trong telemetry nhận từ MCU. Khi bật ghi ảnh, các lần STOP theo điều kiện mới trong lúc ARM được lưu trong `stop-*` cùng lý do và các frame lân cận.

```bash
grep -E '"field_degraded_frame_allowed": true|"field_degraded_pwm_tx":|"stop_reason": "field_degraded_[^"]+"|"event": "lookahead_capture_saved"' "$run.log"
```

### Kiểm thử fit bằng scanline đầy đủ

Các lượt FIELD tại frame 387, 1323 và 1459 vẫn có Vision `TRACKING`, độ cong đường tâm và đích hợp lệ. Bộ ước lượng Path hạ xuống `DEGRADED` vì tập fit chứa ít nhất một điểm `PARTIAL_LINE`. Lượt thử một frame cho qua frame trước đó, rồi dừng đúng theo điều kiện khi frame tiếp theo vẫn `DEGRADED`.

Thêm `--normal-path-refit` khi kiểm thử `AUTONOMOUS_DRY_RUN` hoặc `AUTONOMOUS_FIELD`. Khi Vision đang `TRACKING`, bộ ước lượng thử fit lại bằng một đoạn liên tục gồm ít nhất bốn hàng `NORMAL_LINE` kẹp hàng tham chiếu. Fit này phải đạt các điều kiện hình học hiện có và có độ tin cậy ít nhất bằng fit ban đầu. Adaptive chỉ chọn đích trong đoạn được fit lại. Nếu đoạn đó thiếu đích, bộ điều khiển dùng kết quả gốc và kiện toàn các điều kiện dừng hiện có.

Log ghi `partial_path_rows` và `normal_path_refit_used`. Lấy `metadata.json` trong thư mục `stop-*` để đối chiếu trạng thái từng scanline nếu xe còn dừng ở cua. Kết quả thực địa của tùy chọn fit này đang chờ kiểm thử.

### FIELD 10 giây và kết thúc ở lần dừng đầu tiên

Firmware `n8r2_pwm_field` bản mới giới hạn mỗi lần ARM ở 10 giây. `--seconds` trên Pi giới hạn cả phiên, gồm thời gian chờ ARM. `FIELD_LIMIT` vẫn do ESP32 thực thi.

Sau khi ARM thành công, Pi kết thúc lượt khi planner yêu cầu STOP hoặc khi mất quyền điều khiển từ MCU. Log `field_run_stopped` chứa `reason`, `fault`, `stop_frame`, `stop_done` và `pwm_zero_confirmed`. `stop_done` xác nhận MCU trả `DONE`. `pwm_zero_confirmed` xác nhận Pi nhận được telemetry mới với hai PWM bằng 0. Mất Serial có thể khiến các xác nhận này vắng mặt. Phiên trả mã lỗi khác 0 khi dừng do lỗi hoặc thiếu xác nhận. Lượt hết thời gian hoặc dừng theo lệnh người vận hành trả 0 khi có đủ xác nhận.

Chép `scripts/phase6_autonomous.py` và `scripts/lookahead_record.py` lên Pi, rồi dùng lệnh FIELD ở trên với profile gá đang lắp. Khi nạp firmware, ngắt nguồn tải motor. Đọc bản ghi kết thúc bằng `grep -F '"event": "field_run_stopped"' "$run.log"`.

Chính sách cũ thử đưa frame 1171 từ PWM thô `[157,187]` lên `[170,200]` với giới hạn tổng và đỉnh PWM của frame trước. Dữ liệu ghi của lượt này kết thúc ở frame 1171.

## Cập nhật FIELD PWM 255

Firmware `6.0.4-pwm-field` yêu cầu HELLO `ol=3,pwm_max=255,field=1`. FIELD giữ PWM danh định 190 và chuyển đổi trực tiếp vận tốc từng bánh do Pure Pursuit yêu cầu. Trần 255 dành cho khả năng điều chỉnh bánh ngoài khi vào cua. Không tăng duty theo độ chênh PWM, kể cả trong DEGRADED. Ví dụ `[153,198]` giữ nguyên, `[160,220]` giữ nguyên, yêu cầu `[150,300]` được bão hòa theo tỷ lệ thành `[128,255]`. Giới hạn sàn 170 và tổng/đỉnh PWM của frame trước không còn là điều kiện STOP FIELD. PWM là duty, cần xác minh vận tốc thực tế khi có tải.

Cửa sổ DEGRADED 70 ms, hai hàng hỗ trợ đích, ba frame TRACKING phục hồi, STOP khi mất line, watchdog, lease và giới hạn thời gian FIELD vẫn áp dụng. LIFTED dùng profile `ol=2,pwm_max=200`. Regression Python, codec V1, firmware host và build FIELD đạt. Chạy thực địa với PWM mới còn chờ xác minh.

## Cập nhật điều khiển cua FIELD

Bán kính cua đo đến tâm line là 250 mm (hai mép 235 mm và 265 mm), độ cong danh định 4 m⁻¹. FIELD bổ sung hiệu chỉnh hướng `0.75 * sin(heading_error) / L_actual` vào độ cong Pure Pursuit. Vận tốc yêu cầu theo hệ số `max(0.75, 1 / (1 + 0.05 * abs(curvature)))` và giới hạn hệ số 0.80 khi DEGRADED. PWM danh định 190 và trần 255; giữ giới hạn gia tốc hiện có. Đây là tham số thử nghiệm, vận tốc thực tế cần xác minh khi có tải.

FIELD cho phép chuỗi DEGRADED tối đa 300 ms kể từ frame DEGRADED đầu tiên, mỗi frame phải có ít nhất bốn hàng NORMAL, hai hàng NORMAL hỗ trợ đích, confidence đường đi và đích từ 0.65, đích hợp lệ và frame liên tục. Mỗi lease trong chuỗi và giai đoạn phục hồi có tối đa 70 ms tính từ timestamp frame và bị chặn bởi hạn 300 ms. Ba frame TRACKING liên tiếp phục hồi lease bình thường. STOP ngay khi thiếu bằng chứng, mất line, camera fault, stale, lỗi Serial hoặc hết hạn. Không nới giới hạn 10 giây FIELD, watchdog hoặc E_STOP.

Replay metadata thực tế frame 336–338 (khởi tạo trạng thái lịch sử TRACKING từ lượt đã ghi) cho kết quả frame 337 độ cong lệnh 2.105 → 2.969 m⁻¹, PWM 139/205; frame 338 độ cong lệnh 2.118 → 4.196 m⁻¹, PWM 111/195. Cả hai frame có đích hợp lệ và không yêu cầu STOP. Kết quả mô phỏng lệnh trên dữ liệu đã thu, cần kiểm chứng quỹ đạo khi chạy thực tế. Regression 83/8/44 test và 27 vector Serial đạt.

Lượt thực địa kế tiếp dừng ở frame 263 do `field_degraded_timeout`, bánh ngoài trước đó chỉ đạt PWM 195–199 dù độ cong lệnh trên 4 m⁻¹. Điều chỉnh FIELD phục hồi dần phần tốc độ bị giảm khi độ cong lệnh từ 2.5 đến 4.0 m⁻¹ và confidence đường tâm từ 0.65 đến 0.72. Vận tốc tuyến tính yêu cầu tối đa bằng hành trình 0.12 m/s, tỷ lệ bánh theo độ cong lệnh, trần PWM 255 và giới hạn gia tốc giữ nguyên. Khi confidence giảm, mức hỗ trợ giảm tương ứng. Replay từ metadata frame 261–262, khởi tạo từ lệnh gốc frame 261, cho PWM giới hạn gia tốc 120/221 và 130/246 (gốc 107/197 và 105/199). Frame 263 chỉ còn ba NORMAL và vẫn phải dừng nếu chưa phục hồi. Kiểm thử regression đạt, hiệu quả trên xe thật còn chờ xác minh.

Lượt tiếp theo chạy 4.174 giây rồi dừng tại frame 375. Bánh ngoài ở frame 374 chỉ được yêu cầu 236/255. Tăng hệ số hướng FIELD từ 0.75 lên 1.05 và confidence đạt toàn bộ hỗ trợ từ 0.72 xuống 0.69, vẫn yêu cầu confidence tối thiểu 0.65 và bốn hàng NORMAL trong DEGRADED. Replay metadata frame 373–374, khởi tạo từ lệnh gốc frame 373, cho PWM 125/243 và 124/255 so với 126/217 và 135/236. Frame 375 có confidence đích khoảng 0.631, ba hàng NORMAL nên vẫn phải dừng nếu chưa phục hồi. PWM hành trình, trần và các giới hạn chuyển động giữ nguyên.

### Hiệu chỉnh bề rộng scanline khi line nghiêng trong FIELD

Frame 407 dừng `field_degraded_support` dù lookahead hợp lệ, confidence đích 0.674. Ảnh gốc và mask cho thấy line liên tục, nghiêng mạnh; ba hàng NORMAL và bốn WIDE_REGION. FIELD thử lại hàng WIDE_REGION bằng bề rộng ngang dự kiến `width * sqrt(1 + slope²)`, chỉ khi ba hàng NORMAL liền trước trong cùng frame có hướng nhất quán. Kết quả phải có đủ hai mép, duy nhất một ứng viên, gần vị trí dự đoán và bề rộng phù hợp. Không lấy tâm từ hàng bị cắt mép hoặc từ marker vẫn rộng sau hiệu chỉnh. Các giá trị PWM và điều kiện STOP không thay đổi.

Replay ba PNG thực tế 405–407 cho NORMAL 4/4/3 → 5/5/5; Vision và Path chuyển DEGRADED → TRACKING, confidence đích frame 407 từ 0.674 lên khoảng 0.740, có lookahead thực sự. Sáu ảnh marker của bộ 230 mm giữ nguyên trạng thái và số hàng, ảnh mất line vẫn LOST. Thêm PNG frame 407 và marker kép thật vào fixture regression để kiểm tra chế độ FIELD. Hiệu quả chạy xe thật còn chờ xác minh.

Frame 245 tiếp tục dừng `field_degraded_support` vì hàng 178 rộng 109 px vượt ngưỡng 108.9 px, chỉ còn hai hàng NORMAL để khởi tạo. FIELD mở rộng phép hiệu chỉnh từ hai hàng NORMAL liền nhau khi độ thay đổi bề rộng giữa hai hàng phù hợp. Sau khi tìm thấy cả hai mép ngang của ứng viên, đo trực tiếp dải foreground theo pháp tuyến trên mask hiện tại. Chỉ nhận chiều rộng từ 0.80 đến 1.25 lần bề rộng hiệu chuẩn, có nền ở cả hai đầu, tâm phù hợp và không vượt biên ảnh. Giữ hàng bị cắt mép ở trạng thái cũ.

Replay ba PNG 243–245 cho bốn hàng NORMAL ở cả ba frame. Frame 245 phục hồi hai hàng 178 và 157 với bề rộng ngang đo được 109 và 119 px; hàng 136 bị cắt mép vẫn WIDE_REGION. Confidence đích tăng 0.526 → 0.689, trong episode DEGRADED đã ghi nhận planner có thể tiếp tục với PWM 122/255. Không kéo dài episode 300 ms. Kiểm tra 38 PNG cua, line, marker và mất line của bộ 230 mm giữ phân bố trạng thái 15 TRACKING, 20 DEGRADED và 3 LOST; sáu marker không thay đổi số hàng. Kết quả thực địa còn chờ xác minh.

Lượt kế tiếp chạy 4.265 giây và dừng `field_degraded_support` tại frame 335. Hàng 157 đã bị cắt thực sự ở mép trái; ba hàng NORMAL gần nhất 220/199/178 có chất lượng 0.825/0.804/0.950, heading 0.836 rad, confidence đích 0.633. FIELD bổ sung điều kiện DEGRADED cho đúng ba hàng NORMAL gần nhất liên tiếp, chất lượng từng hàng từ 0.75, heading tuyệt đối từ 0.55 rad và hai hàng NORMAL hỗ trợ đích; confidence tối thiểu 0.60 chỉ áp dụng trong trường hợp này. Vẫn yêu cầu frame hiện tại, lease tối đa 70 ms, episode tối đa 300 ms. Replay metadata frame 333–335 với episode đã bắt đầu ở frame 332 cho PWM 116/255, 122/255, 110/232; frame 335 đủ bằng chứng trong khoảng thời gian này. Regression bổ sung ảnh gốc frame 335 và các trường hợp từ chối chất lượng thấp, thiếu support, heading nhỏ và confidence dưới 0.60; tất cả đạt. Kiểm thử xe thật còn chờ xác minh.

## Pivot Recovery (FIELD, opt-in)

Người vận hành xác nhận giữ gá camera 230 mm và offset dọc 210 mm, duyệt profile Serial mới và kiểm thử giá kê. Frame 395 báo LOST do chỉ còn một NORMAL dù phần line vẫn hiện trong mask. Khi bật `--field-pivot-recovery` cùng `--field-degraded-grace`, Pi có thể yêu cầu một lần pivot trong mỗi ARM trước khi phát STOP, nếu frame hiện tại có một hàng NORMAL gần nhất chất lượng ≥0.75, ba dải mask liên tục, hai dải đầu không cắt mép, độ nghiêng nhất quán, hai phép đo bề rộng vuông góc có đủ mép và hướng phù hợp với heading của frame hợp lệ liền trước. Frame 395 chọn hướng trái, PWM `[-170,180]`. Hướng phải đối xứng. Nếu bằng chứng biến mất, camera lỗi, frame stale, lease hoặc cửa sổ 300 ms hết hạn, dừng và khóa. Khi đích hợp lệ và TRACKING phục hồi, chuyển lại PWM dương, yêu cầu ba frame TRACKING liên tiếp trước khi bỏ lease ngắn. Không tự ARM sau STOP.

Serial V1 giữ khung và tên `SET_WHEEL_PWM`, profile FIELD `ol=4,pwm_max=255,field=1` thay cho `ol=3`. Chỉ FIELD có thể gửi một bánh âm tối đa 170 và một bánh dương tối đa 190, lease tối đa 100 ms mỗi lệnh, một episode tối đa 300 ms trong mỗi ARM, không đổi chiều pivot trong episode hoặc bắt đầu lần thứ hai sau khi đã chuyển sang tiến. MCU thực thi độc lập các giới hạn qua DriveController/MotorCommandArbiter, dead time đổi chiều 20 ms, watchdog, giới hạn 10 giây và E_STOP giữ nguyên. Encoder vẫn chỉ đo độ lớn tốc độ.

Trước khi dùng FIELD với pivot, kê cả hai bánh và chuẩn bị công tắc cắt tải. Chạy `scripts/phase6_pivot_bench.py --serial-port <port> --side left` rồi xác nhận `ARM PIVOT LIFTED` tại console. Lặp lại với `--side right`. Xác nhận hướng thực tế và log PWM có dấu, STOP DONE, PWM 0. Chỉ khi cả hai hướng đạt mới dùng `--field-pivot-recovery` trên tuyến thử. Build và kiểm thử host thực hiện không tải, kết quả hướng quay vật lý vẫn chờ người vận hành.

Lượt đầu với Pivot Recovery dừng ở frame 332 trước khi LOST: `field_degraded_support`, hai hàng NORMAL 220/199, confidence đích 0.540. Ảnh cho thấy một phần phản sáng làm đứt mép ngoài ở hàng 178; mép còn lại vẫn tiếp tục theo hướng cua. Bổ sung khởi tạo pivot đúng lúc planner từ chối DEGRADED do support, chỉ khi hai hàng NORMAL gần nhất có chất lượng từ 0.75, bề rộng theo góc phù hợp, hàng tiếp theo có một mép thực tiếp tục theo hướng đó, target hỗ trợ đúng hai hàng và confidence đích/lệnh từ 0.50. Heading của frame hiện tại và trước đó phải cùng hướng. Điều kiện này chỉ dùng cho pivot có lease, giữ nguyên yêu cầu của chuyển động tiến và của LOST. Replay metadata 330–332 với episode đã bắt đầu cho 332 `PIVOT_RECOVERY [-170,180]`; sáu ảnh marker và ảnh mất line hoàn toàn không cho hướng pivot. Firmware profile 4 và giới hạn 300 ms không đổi.
