# PBL6-V2 · Nghiệm thu Phase 6

## Phase 6B · Camera thật và Serial ở chế độ khóa

**PASS** cho tracking, preview trên trình duyệt và Serial ở chế độ khóa. Đã thấy trạng thái mất line trả PWM dự kiến và thực tế về 0. Chuỗi che và mở line có chủ đích vẫn chờ log đầy đủ. Giữ nguồn động cơ ngắt và dừng preview khác đang dùng camera/cổng 8081. Dùng firmware Phase 5 đã qua bài thử USB. Kiểm tra đường dẫn by-id trên bộ phần cứng đang dùng.

Nếu banner UART0 vẫn là `4.0.4-motor-encoder-bench`, ESP32 đang chạy console Phase 4. Đóng monitor trên laptop và dùng cấu hình Phase 5 đã kiểm tra cho USB native. Với nguồn tải tắt, lệnh nạp thủ công từ PowerShell là:

```powershell
pio run -d firmware/esp32s3 -e n8r2_serial_bench -t upload --upload-port COM8
```

Nếu Pi còn ở bản Phase 5, chạy PowerShell từ thư mục dự án để bổ sung các file mới:

```powershell
$piTarget = "pi@192.168.2.2"
scp -4 -o HostKeyAlias=tomato scripts/phase6_autonomous.py scripts/autonomous_web.py scripts/camera_debug.py scripts/path_simulate.py "${piTarget}:/home/pi/pbl6-vision-phase5/scripts/"
scp -4 -o HostKeyAlias=tomato edge/src/pbl6_edge/control/autonomous.py "${piTarget}:/home/pi/pbl6-vision-phase5/edge/src/pbl6_edge/control/"
```

```bash
cd ~/pbl6-vision-phase5
set -o pipefail
log="$HOME/pbl6-phase6-dry-run-$(date +%Y%m%d-%H%M%S).log"
~/pbl6-vision-phase1/.venv-vision/bin/python -u scripts/phase6_autonomous.py \
  --mode AUTONOMOUS_DRY_RUN --seconds 60 \
  --serial-port /dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_10:BD:A3:62:57:9C-if00 \
  2>&1 | tee "$log"
```

Nếu chỉ kiểm tra log trên Pi, thêm `--no-web` vào lệnh chạy. Lượt `AUTONOMOUS_DRY_RUN` này không import các script preview.

Mở PowerShell riêng để tunnel tới preview:

```powershell
ssh -4 -N -o HostKeyAlias=tomato -o ExitOnForwardFailure=yes -L 127.0.0.1:18081:127.0.0.1:8081 pi@192.168.2.2
```

Khởi động CLI có web và đợi dòng `preview_started`. Mở `http://127.0.0.1:18081/` trên máy tính trong lúc CLI còn chạy. CLI đóng cả HTTP server khi báo `run_complete`. Nếu kiểm tra thủ công cần thêm thời gian, có thể dùng `--seconds 300`.

Lần lượt đặt line thẳng, lệch trái/phải, cua trái/phải, marker ngang và line sát biên. Che line rồi mở lại. Log phải cho thấy mất line đưa PWM dự kiến về 0, khi thấy lại line có thể tính PWM mới và PWM áp dụng vẫn bằng 0. Chốt một lượt ổn định khi `telemetry_samples` lớn hơn 0, `serial_disconnects=0` và kết thúc `run_complete`. Lượt thử chủ động ngắt/reset USB được đánh giá riêng theo transition và đầu ra 0. Với Pi restart, kiểm tra hệ thống vẫn khóa và cần chạy lại CLI bằng tay.

## Phase 6C · Thử trên giá kê

Firmware và CLI giá kê đã được kiểm tra trên xe. Dùng công tắc cắt nguồn tải độc lập và ghi log/đo ENA, ENB. Thử trên mặt đất dùng firmware riêng theo phần cuối tài liệu.

Chép bản Pi đồng bộ từ PowerShell. Ba script preview cùng bộ lập PWM cần có sẵn theo hướng dẫn Phase 6B.

```powershell
$piTarget = "pi@192.168.2.2"
scp -4 -o HostKeyAlias=tomato scripts/phase6_autonomous.py "${piTarget}:/home/pi/pbl6-vision-phase5/scripts/"
scp -4 -o HostKeyAlias=tomato edge/src/pbl6_edge/control/autonomous.py "${piTarget}:/home/pi/pbl6-vision-phase5/edge/src/pbl6_edge/control/"
scp -4 -o HostKeyAlias=tomato edge/src/pbl6_edge/communication/serial_service.py edge/src/pbl6_edge/communication/motion_mock.py "${piTarget}:/home/pi/pbl6-vision-phase5/edge/src/pbl6_edge/communication/"
```

Với tải motor ngắt và monitor UART đã đóng, người vận hành có thể nạp bản giá kê qua cầu USB–UART COM8:

```powershell
pio run -d firmware/esp32s3 -e n8r2_pwm_lifted -t upload --upload-port COM8
```

Dừng dry-run đang dùng cổng USB và camera trước khi chạy. Từ terminal tương tác trên Pi:

```bash
cd ~/pbl6-vision-phase5
log="$HOME/pbl6-phase6-lifted-$(date +%Y%m%d-%H%M%S).log"
~/pbl6-vision-phase1/.venv-vision/bin/python -u scripts/phase6_autonomous.py \
  --mode AUTONOMOUS_LIFTED --seconds 90 \
  --serial-port /dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_10:BD:A3:62:57:9C-if00 \
  2>&1 | tee "$log"
```

Ở lượt đầu, giữ tải ngắt, kiểm tra `pwm_capable=true`, `pwm_max="200"`, `LOCKED` và PWM áp dụng bằng 0. Dùng firmware 6.0.2 cùng bản Pi cập nhật. Khi các điều kiện giá kê đã xác minh, người vận hành nhập `ARM PWM LIFTED` trong lúc bàn thử thấy line và có lookahead. Xác nhận PWM thực không vượt 200 và đối chiếu riêng encoder trái. `STOP` hoặc `E_STOP` dừng. `CLEAR_FAULT` xóa lỗi và vẫn cần xác nhận ARM mới.

1. Boot với tải ngắt. Kiểm tra HELLO capability, `LOCKED`, PWM 0 và từ chối lệnh PWM trước ARM. Xác minh lease và watchdog, cùng đường dừng cục bộ.
2. Sau khi xác minh phần điện, kê hai bánh và kiểm tra chiều. ARM thủ công, cho camera thấy line thẳng rồi thử lệch trái và phải. Đối chiếu PWM và encoder theo đúng kênh, kiểm tra bánh trong cua có thể quay chậm hơn. Trường hợp PWM một bánh bằng 0 được kiểm tra trong firmware host test; trên xe chỉ chốt nếu có mẫu thực tế. Lưu duty và xung từng bánh.
3. Khi bánh đang quay, xác minh dừng bằng E_STOP và công tắc tải riêng. Thử hết lease, mất heartbeat, ngắt USB, reset ESP32, restart Pi, lỗi encoder, frame stale và mất line. Chụp lại trạng thái PWM, fault và thời điểm dừng. Mỗi sự kiện phải thu hồi quyền. Kết nối/line quay lại vẫn khóa hoặc giữ FAULT cho đến thao tác của người vận hành.
4. Sau khi các bài trên giá kê đạt và người vận hành xác nhận mở `AUTONOMOUS_FIELD`, dùng quy trình thử ngắn trên tuyến trống ở phần cuối tài liệu.

### Đối chứng USB khi bánh quay

Với firmware từ `6.0.1-pwm-lifted`, dùng CLI có dấu thời gian và chạy `sudo dmesg --follow-new --time-format iso` trên Pi trước khi ARM. Giữ ENA/ENB trong tầm đo nếu có thiết bị. Trước tiên kiểm tra liên kết ở chế độ khóa, sau đó chạy line thẳng trên giá kê ít nhất 30 giây. Đạt khi motor quay, encoder tăng, `serial_disconnects=0` và không xuất hiện `USB_LOST` ngoài dự kiến. UART0 có thể ghi `armed_recovered` tăng nếu tín hiệu SOF phục hồi trong cửa sổ lọc. Nếu thử rút cáp có chủ đích, xác nhận bánh ngừng và PWM về 0. Sau khi cắm lại, hệ thống phải giữ khóa đến khi người vận hành ARM mới.

### Bài 5 · Vi sai và bánh đích 0

Trên giá kê, chạy `AUTONOMOUS_LIFTED` và dùng line lệch hoặc cua trái/phải. Với mục tiêu nằm bên trái robot, kỳ vọng PWM phải lớn hơn PWM trái. Đổi phía và kiểm tra dấu ngược lại. So sánh xung hai bánh trong cùng khoảng thời gian ở từng cảnh. Đọc `target_pwm` và `applied_pwm` riêng vì telemetry lấy mẫu chậm hơn Vision. Dùng `STOP` để khóa trước khi đổi sang bài một bánh.

Dừng CLI Vision để nhường cổng Serial. Chép `scripts/phase6_wheel_test.py` vào thư mục `scripts` trên Pi. Dùng firmware giá kê 6.0.2 và bản Serial Pi có trần 200. Tool yêu cầu cả hai bánh kê khỏi sàn và xác nhận `ARM PWM LIFTED` trong terminal cho mỗi lượt. Nó gửi PWM trong tối đa 3 giây với lease 200 ms, rồi gửi STOP và kiểm tra telemetry mới. Dùng Ctrl+C hoặc công tắc cắt tải nếu cần dừng sớm.

```bash
cd ~/pbl6-vision-phase5
serial_port=/dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_10:BD:A3:62:57:9C-if00

~/pbl6-vision-phase1/.venv-vision/bin/python -u scripts/phase6_wheel_test.py \
  --wheel LEFT --pwm 190 --serial-port "$serial_port"

# Chỉ chạy lượt phải sau khi hai bánh dừng hẳn và đã kiểm tra lượt trái.
~/pbl6-vision-phase1/.venv-vision/bin/python -u scripts/phase6_wheel_test.py \
  --wheel RIGHT --pwm 190 --serial-port "$serial_port"
```

Đạt khi bánh được chọn quay, encoder cùng bên tăng, bánh còn lại đứng yên, PWM bên đó luôn 0, không có stall giả và PWM hai bánh về 0 sau STOP. Lưu dòng `wheel_test_result` cho từng lượt. Nếu MCU đang có FAULT, tool từ chối ARM. Dùng console Phase 6C để chẩn đoán và xóa lỗi khi xe đã dừng.

### Thử mặt đất · AUTONOMOUS_FIELD

**HARDWARE_TEST_PENDING.** Người vận hành đã xác nhận mở chế độ thử. Đầu ra là duty vòng hở. Tốc độ thực trên mặt đất chưa được đo, nên chọn đoạn thẳng trống, đủ khoảng dừng và có người giữ công tắc cắt tải. Thử đoạn thẳng trước, tiếp theo mới thử cua trái/phải và mất line.

Chép bản Pi mới từ PowerShell ở thư mục dự án:

```powershell
$piTarget = "pi@192.168.2.2"
scp -4 -o HostKeyAlias=tomato scripts/phase6_autonomous.py "${piTarget}:/home/pi/pbl6-vision-phase5/scripts/"
scp -4 -o HostKeyAlias=tomato edge/src/pbl6_edge/communication/serial_service.py edge/src/pbl6_edge/communication/motion_mock.py "${piTarget}:/home/pi/pbl6-vision-phase5/edge/src/pbl6_edge/communication/"
```

Ngắt nguồn motor và đóng monitor UART. Nạp thủ công bản thực địa qua USB–UART:

```powershell
pio run -d firmware/esp32s3 -e n8r2_pwm_field -t upload --upload-port COM8
```

Dừng chương trình camera/Serial cũ. Chạy ở terminal Pi tương tác:

```bash
cd ~/pbl6-vision-phase5
log="$HOME/pbl6-phase6-field-$(date +%Y%m%d-%H%M%S).log"
~/pbl6-vision-phase1/.venv-vision/bin/python -u scripts/phase6_autonomous.py \
  --mode AUTONOMOUS_FIELD --seconds 60 \
  --serial-port /dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_10:BD:A3:62:57:9C-if00 \
  2>&1 | tee "$log"
```

Trong lượt đầu vẫn tắt tải. Đợi `pwm_capable=true`, `pwm_field=true`, `pwm_max="200"`, `LOCKED` và PWM 0. Đặt xe đúng hướng trên đoạn thẳng. Khi khu vực chạy trống và công tắc cắt tải sẵn sàng, cấp tải rồi nhập `ARM PWM FIELD`. Lượt kết thúc khi hết 2 giây từ ARM hoặc khi mất đường bám. Dùng `E_STOP` hoặc công tắc cắt tải nếu xe lệch hoặc tiến quá nhanh. Sau khi xe đứng hẳn, `CLEAR_FAULT` xóa `FIELD_LIMIT` để chuẩn bị lượt khác. Lưu PWM, encoder và hướng/độ lệch thực. Lượt đầu đạt khi xe tiến đúng hướng, giữ gần line, dừng và đứng yên sau khi hết hạn.

### Đối chứng lookahead tại đoạn cua

Giữ tải ngắt và chạy `AUTONOMOUS_DRY_RUN` cùng `--lookahead-m 0.190`, rồi lặp lại với `--lookahead-m 0.200`. Đẩy xe bằng tay qua cùng đoạn cua, giữ nguyên gá camera, góc bắt đầu và ánh sáng. Đối chiếu các đoạn liên tiếp có `lookahead_unavailable`, vị trí mất và khả năng chọn lại đích. Nếu điểm ở 0,200 m rời vùng quan sát phía xa, thử thêm 0,185 m. Chỉ chọn tham số cho xe chạy sau khi có bằng chứng trên cả đường thẳng và hai hướng cua. Tùy chọn này chỉ có trong MOCK và DRY_RUN. Profile chạy trên giá kê và chạy mặt đất đang dùng 0,190 m.
