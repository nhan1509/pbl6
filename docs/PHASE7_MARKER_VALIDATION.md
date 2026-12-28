# Phase 7 – Kiểm thử marker độc lập

## Kết quả nghiệm thu và bàn giao (21/12/2026)

**Trạng thái Phase 7: PASS trong phạm vi kiểm thử đã thực hiện. Đủ điều kiện chuyển sang Phase 8 – Mission Management.**

| ID | Bài kiểm thử | Bằng chứng | Kết quả |
|---|---|---|---|
| P7-01 | Phân loại START (1 vạch) | Replay ảnh thật, frame 186 | PASS |
| P7-02 | Phân loại STATION (2 vạch) | Replay ảnh thật, frame 249 | PASS |
| P7-03 | Phân loại END (3 vạch) | Replay ảnh thật, frame 387 | PASS |
| P7-04 | START cho phép tiếp tục chạy | Xác nhận chức năng và kiểm thử chương trình | PASS |
| P7-05 | Dừng tại STATION trên đoạn thẳng | Log `pbl6-marker-field-20261130-004042.log`, sai số encoder +6,1 mm | PASS |
| P7-06 | Dừng tại END sau khi sửa đồng bộ encoder | Log `pbl6-marker-field-20261130-004853.log`, sai số encoder +7,4 mm và xác nhận người vận hành | PASS |
| P7-07 | Qua cua 1, bám line và dừng tại STATION | Log `pbl6-marker-corner1-20261130-005203.log`, sai số encoder +6,2 mm và xác nhận người vận hành | PASS |
| P7-08 | Regression phần mềm | 165/165 unit test PASS, bao gồm mẫu encoder cập nhật cách nhau 200 ms | PASS |

### Xác minh lần thử tích hợp cuối

- Marker STATION, đủ 2 vạch, frame 494.
- Tâm vạch theo encoder 292,8 mm và 356,3 mm, khoảng cách 63,5 mm (danh định 65 mm).
- Sai số dừng ước lượng +6,2 mm, `within_tolerance=true` (dung sai 25 mm).
- `reason=marker_stop`, `stop_done=true`, `pwm_zero_confirmed=true`, `fault=NONE`.
- Người vận hành xác nhận bài tích hợp PASS. Log đã được đọc trực tiếp từ Pi.

### Phạm vi bàn giao

- Phase 8 tiếp tục quản lý hành trình, dừng tại trạm, xác nhận hoàn thành tác vụ trước khi tiếp tục di chuyển và kết thúc tại END.
- Kiểm chứng độ lặp lại toàn tuyến và sai số dừng đo bằng thước trong các lượt tích hợp tiếp theo. Các số sai số trong bảng là ước lượng encoder.
- Các mục chờ kiểm thử ở phần lịch sử bên dưới được cập nhật bằng kết quả nghiệm thu này.

Người vận hành xác nhận tiếp tục sau thử tuyến kết hợp. Bốn log gần nhất ngày 30/11 theo đồng hồ Pi (001147, 001257, 001346, 001412) vẫn ghi nhận RIGHT_STALL, arc_yaw_correction_distance_limit hoặc local_interlock. Chưa nghiệm thu độ ổn định toàn tuyến. Giữ cấu hình vận hành hiện tại và kiểm thử marker độc lập.

## Phương pháp

- Camera Brio 100, profile `usb_webcam_measured_130mm.json`, 320×240. Line rộng 30 mm, vạch ngang 80×30 mm, hở 35 mm.
- Phát hiện vạch ngang đầy đủ dựa trên kích thước hiệu chuẩn, màu tối ít bão hòa và bằng chứng line liên tục lân cận. Frame có vạch bị cắt không đủ để tính một vạch hoàn chỉnh.
- Dùng encoder nối vị trí vạch qua nhiều frame, xác nhận mỗi vạch ít nhất hai frame, kiểm tra khoảng cách tâm 65 mm, chờ vùng line trống đã đi qua trước khi phân loại 1/2/3 vạch. Không dùng tọa độ trạm SVG hay số lượng trạm cố định.
- Chỉ ghi nhận kết quả quan sát và vị trí khoảng cách ước tính. Công cụ replay không điều khiển động cơ hoặc gửi lệnh serial.

## Thu ảnh thực tế trên Pi

Ngắt nguồn tải động cơ, giữ USB ESP32 để đọc encoder, đặt xe trên đoạn thẳng trước cụm marker khoảng 250–300 mm. Đẩy xe chậm theo đường line, tiến qua toàn bộ cụm rồi thêm khoảng 150 mm sau vạch cuối. Không nhấc xe trong lượt ghi.

```bash
cd ~/pbl6-vision-phase5
py="$HOME/pbl6-vision-phase1/.venv-vision/bin/python"
port=/dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_10:BD:A3:62:57:9C-if00
out="$HOME/pbl6-marker-$(date +%Y%m%d-%H%M%S)"
"$py" -u scripts/corner_capture.py --usb-profile edge/config/usb_webcam_measured_130mm.json \
  --serial-port "$port" --seconds 30 --output "$out"
"$py" -u scripts/marker_replay.py --recording "$out" | tee "$out/marker-results.log"
```

Lặp lại riêng cho START, STATION và END. So sánh `marker_observed.kind`, số vạch, `marker_rejected` với nhãn thực địa. Nếu không có sự kiện hoặc có lỗi dữ liệu, lưu lại bản ghi để điều chỉnh.

## Kết quả bước đầu

- Unit tests 160/160 PASS, bao gồm logic gộp 1/2/3 vạch, tránh đếm lại cùng vạch, loại chuỗi sai khoảng cách và mẫu mất đồng bộ. Dữ liệu mô phỏng chỉ dùng kiểm thử logic.
- Replay 11 ảnh Brio trong lượt FIELD: bốn ảnh có một vạch ngang đầy đủ được nhận, còn ảnh chữ, mép bạt và không có vạch đầy đủ không được báo vạch. Ảnh line thẳng được báo trống marker.
- Nhận diện đầy đủ chuỗi bằng hình ảnh/encoder thực tế: HARDWARE_TEST_PENDING. Dừng chính xác tại marker và tích hợp điều khiển xe: chưa thực hiện.

## Kết quả replay ba lượt thực tế

| Bản ghi Pi | Nhãn thực địa | Frame lưu | Phân loại | Tâm vạch theo encoder (mm) | Kết quả |
|---|---|---:|---|---|---|
| `pbl6-marker-20261130-002252` | START | 313 | START (1) tại frame 188 | 162,5 | PASS |
| `pbl6-marker-20261130-002318` | STATION | 416 | STATION (2) tại frame 248 | 178,7 / 245,4 | PASS |
| `pbl6-marker-20261130-002400` | END | 538 | END (3) tại frame 387 | 190,7 / 258,1 / 323,2 | PASS |

Cả ba bản ghi đều có PWM bằng 0 và không rơi frame. Phiên bản ban đầu chưa phân loại được vì đã bắt đầu ghi khi vạch nằm trong ảnh, vận tốc chưa hợp lệ khi đẩy rất chậm và END kết thúc bằng nền trống. Sau audit firmware, cờ `vl/vr` là độ hợp lệ của ước lượng tốc độ; replay vị trí dùng số đếm thô còn mới, đơn điệu và giới hạn bước di chuyển. Thêm xác nhận khoảng trống phía sau vạch đầu, cho phép xác nhận nền trống sau cụm ba vạch đầy đủ. Replay lại toàn bộ 1.267 ảnh thực tế, không bỏ frame, mỗi bản ghi có 12 frame chưa ước lượng được vận tốc. Lượt START còn một vạch của cụm tiếp theo đi vào ảnh trước khi kết thúc ghi, bị loại do chuỗi chưa đủ dữ liệu; không phát phân loại thứ hai.

Khoảng cách tâm trong STATION là 66,7 mm; END là 67,4 và 65,2 mm, so với danh nghĩa 65 mm. Tại thời điểm phân loại, khoảng cách từ trục bánh tới tâm vạch cuối theo encoder lần lượt là 4,3 / 10,6 / 11,8 mm. Đây là ước lượng vị trí trong lượt đẩy tay, chưa bao gồm quãng phanh thực tế. 161/161 unit tests PASS; đã đồng bộ phiên bản sửa lên Pi. Nhận diện trên ba lượt đã cung cấp PASS; độ lặp lại qua nhiều tốc độ, tình huống ánh sáng, và điều khiển dừng trên xe thật vẫn cần kiểm thử.

## Kiểm thử STOP tại marker trên xe thật

`--marker-stop` bật monitor camera/encoder trên đoạn thẳng của chương trình tự hành thử nghiệm. Sau khi phân loại đủ cụm, Pi phát `STOP` qua Serial V1 hiện có, khóa lượt chạy và ghi `marker_stop_result`. Mục tiêu ban đầu là trục bánh tại tâm vạch ngang cuối của cụm. Sai số trong log tính từ encoder trước và sau STOP, với 0,5 giây chờ quãng trôi sau khi PWM đã về 0. Dung sai thử nghiệm 25 mm, cần đo trực tiếp trên mặt đường để nghiệm thu.

Chế độ `marker` là lượt thử thẳng độc lập, giới hạn 600 mm trong lệnh dưới đây. Nếu đến giới hạn mà chưa tìm được STATION hoặc END, kết thúc với `marker_not_found`. Tốc độ mục tiêu 0,08 m/s. Theo yêu cầu mới, START ghi nhận `marker_start_continue` và xe tiếp tục chạy nếu đã ARM. Chế độ `both` với `--marker-stop` dừng tại STATION hoặc END đầu tiên xác nhận được; mỗi lần chạy cần ARM thủ công. Không tự động tiếp tục hành trình qua trạm.

Đặt xe thẳng hàng với line, cách vạch đầu khoảng 200–250 mm. Đảm bảo camera thấy line đầy đủ hoặc vạch đầu có biên trước được xác nhận, khu vực chạy trống, nguồn motor và công tắc STOP sẵn sàng. Thử riêng START, STATION, END. Trước hết có thể thay `AUTONOMOUS_FIELD` bằng `AUTONOMOUS_DRY_RUN` và đẩy tay với nguồn tải ngắt để xác nhận monitor thời gian thực.

```bash
cd ~/pbl6-vision-phase5
py="$HOME/pbl6-vision-phase1/.venv-vision/bin/python"
port=/dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_10:BD:A3:62:57:9C-if00
run="$HOME/pbl6-marker-field-$(date +%Y%m%d-%H%M%S)"

"$py" -u scripts/phase6_autonomous.py \
  --mode AUTONOMOUS_FIELD --experimental-corner --marker-stop \
  --experimental-route marker --experimental-approach-mm 600 \
  --experimental-wheel-map "$HOME/experimental-wheel-map.json" \
  --usb-profile edge/config/usb_webcam_measured_130mm.json \
  --serial-port "$port" --seconds 60 --capture-lookahead-loss "$run" \
  2>&1 | tee "$run.log"
```

Khi READY và LOCKED, nhập `ARM PWM FIELD`. Sau khi chạy:

```bash
grep -E '"event": "(marker_observed|marker_stop_result|field_run_stopped)"' "$run.log"
```

Đạt bước dừng khi đúng loại STATION hoặc END, `stop_done=true`, `pwm_zero_confirmed=true`, fault NONE và độ lệch đo bằng thước đạt dung sai. START đạt kiểm tra khi phân loại đúng và có `marker_start_continue`. 164/164 unit test PASS. Monitor thời gian thực replay đủ ba lượt ảnh thực đã nhận đúng START, STATION, END ở frame 188, 248, 387. Khi marker guard báo nghi ngờ, READY có thể sử dụng bằng chứng line đen thật từ các hàng scanline và ground lookahead hợp lệ. Bổ sung hiệu chỉnh line trong đoạn thử marker. Tích hợp chương trình và cấu hình trên Pi đã được xác minh, chạy xe thật và sai số phanh vẫn HARDWARE_TEST_PENDING.
## FIELD – cập nhật đồng bộ camera và encoder

- STATION, log `pbl6-marker-field-20261130-004042.log`: STOP được xác nhận, PWM bằng 0, fault NONE, sai số ước lượng encoder +6,1 mm.
- Hai lượt END `004123` và `004202`: FAIL, `marker_not_found` khi đạt giới hạn quãng đường 600 mm. Các bước cập nhật encoder lớn hơn 25 mm làm reset bộ gộp vạch.
- Giảm PWM khởi động riêng lượt marker từ 220 xuống 200, thời gian từ 0,4 xuống 0,2 giây. Đồng bộ quan sát theo timestamp camera và nội suy giữa hai mẫu encoder, giữ giới hạn khoảng cách và độ mới dữ liệu.
- Replay monitor trên ba bản ghi thực: START frame 186, STATION frame 249, END frame 387, PASS. Unit test 165/165 PASS, gồm trường hợp encoder cập nhật mỗi 200 ms.
- Đã đồng bộ mã và cấu hình lên Pi, xác minh compile và thông số. END trên xe thật: HARDWARE_TEST_PENDING. Cần đo vị trí dừng thực tế và thử lại STATION.

## Xác nhận END và thử tích hợp cua 1 – STATION

Người vận hành xác nhận xe đã dừng đúng END. Log Pi `pbl6-marker-field-20261130-004853.log` ghi END đủ ba vạch tại frame 230, sai số encoder +7,4 mm, `within_tolerance=true`, STOP xác nhận, PWM 0/0 và fault NONE. Bài dừng END độc lập PASS theo xác nhận người vận hành và log; số đo bằng thước chưa được cung cấp.

Bước tiếp theo dùng chế độ `both` đã có để xác minh xe qua cua 1, nhận line lại và dừng tại STATION S03 đầu tiên trên đoạn thẳng giữa hai cua. Đặt trung điểm trục bánh đúng tiếp điểm vào cua 1, hướng theo line. Dùng nguồn tải và công tắc dừng theo điều kiện đã kiểm tra. Mỗi lượt ARM thủ công khi READY và LOCKED.

```bash
cd ~/pbl6-vision-phase5
py="$HOME/pbl6-vision-phase1/.venv-vision/bin/python"
port=/dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_10:BD:A3:62:57:9C-if00
run="$HOME/pbl6-marker-corner1-$(date +%Y%m%d-%H%M%S)"
"$py" -u scripts/phase6_autonomous.py \
  --mode AUTONOMOUS_FIELD --experimental-corner --marker-stop \
  --experimental-route both --experimental-approach-mm 0 \
  --experimental-wheel-map "$HOME/experimental-wheel-map.json" \
  --usb-profile edge/config/usb_webcam_measured_130mm.json \
  --serial-port "$port" --seconds 60 --capture-lookahead-loss "$run" \
  2>&1 | tee "$run.log"
```

Tiêu chí đạt: qua cua 1 và nhận line lại, phân loại STATION đủ hai vạch, dừng tại vạch cuối với sai số thực tế trong 25 mm, STOP xác nhận, PWM 0/0 và fault NONE. Bài tích hợp HARDWARE_TEST_PENDING. Lượt thử kết thúc tại trạm, cần xác minh bước tiếp tục có chủ đích sau trạm trước khi thử toàn tuyến.
