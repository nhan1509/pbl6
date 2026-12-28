# Phase 9 – Tích hợp PTZ với Mission Phase 8

Hai lượt chạy toàn tuyến Phase 8 gần nhất đã đạt theo xác nhận người vận hành ngày 21/12/2026. Phase 9 sử dụng ESP32-S3 điều khiển cả bánh xe và đầu camera theo quyết định triển khai của người vận hành. Giữ profile Mission cũ và bổ sung profile `n8r2_mission_ptz`. Pinout S3 hiện có giữ nguyên.

## Hành trình và trình tự

### Xe dùng Jieli dò đường và Brio 100 chụp cây

Đặt xe trên line thẳng trước START. Sau khi người vận hành xác nhận START trên ứng dụng, xe tìm cụm một vạch. Mission dừng báo lỗi `missing_start_marker` nếu gặp trạm hoặc END trước khi nhận START. Mỗi cụm hai vạch tạo một trạm. Sau khi xác nhận xe đã dừng, camera chụp tại 0° rồi 180° ở cả trạm lẻ và trạm chẵn. Cụm ba vạch kết thúc hành trình. Xe giữ dừng khi thu camera về vị trí đỗ.

Profile `edge/config/usb_webcam_jieli.json` dùng ảnh 240×320 đã xoay, tâm ảnh trước trục bánh 165 mm, cao 250 mm. Phase 8 dùng khoảng cách gá và hệ số phối cảnh của profile để tính vị trí vạch. Cờ `field_verified` ghi nhận kết quả kiểm tra chạy thực tế riêng với hiệu chuẩn lưới tĩnh.

### Cấu hình PTZ có trục Z

- Z tối đa 150 mm, 72 half-step/mm, tương ứng 10800 half-step cho toàn hành trình. Hệ số chuyển đổi giữ nguyên từ phép đo 6480 full-step trên 180 mm. Giới hạn CYCLE 21600 half-step; công tắc vật lý vẫn ưu tiên. Người vận hành đã xác nhận driver, giới hạn, chiều, giữ tải và thông số Pan/Tilt/Z.
- Tại mỗi STATION, MissionManager chờ STOP DONE, PWM 0/0 và encoder đứng yên. Tiếp theo HOME, chụp năm preset FRONT, LEFT, CENTER, RIGHT, HIGH theo `edge/config/phase9_station_ptz.json`.
- Camera chụp cây là webcam USB riêng, được chọn bằng `--ptz-camera-device`. Ảnh PNG và metadata được lưu trong `station-images/Sxx/<session>/`. Tọa độ PTZ là ước tính từ lệnh và số bước, `verified_physical=false`.
- Kết thúc bằng preset Pan 90°, Tilt 90°, Z 0 mm và PTZ_STOP đã xác nhận. Mission tự ARM lại để đến trạm kế tiếp. END kết thúc chuyến như Phase 8.
- MCU kiểm tra liên động ở cả hai chiều bằng các hook MotionLink/PTZ hiện có. E_STOP, watchdog, lease và ngắt USB giữ hiệu lực. Không cho phép chạy bánh nếu đầu chụp chưa park hoặc Z_MIN mất ổn định. Khi bắt đầu lượt thử, người vận hành đưa Z về MIN và Pan/Tilt 90°.

## Build và triển khai

Build offline (không flash):

```powershell
pio run -d firmware/esp32s3 -e n8r2_mission_ptz
```

Sau khi xác minh lại pinout, ngắt nguồn tải và kê bánh, nạp profile mới bằng cổng nạp thực tế (ví dụ COM8). Giữ profile `n8r2_pwm_mission` để quay về quy trình Phase 8.

```powershell
pio run -d firmware/esp32s3 -e n8r2_mission_ptz -t upload --upload-port COM8
scp -4 -o HostKeyAlias=tomato releases/pbl6-phase9-mission-ptz.tar.gz pi@192.168.137.144:/home/pi/
```

Trên Pi:

```bash
cd ~/pbl6-vision-phase5
tar -xzf ~/pbl6-phase9-mission-ptz.tar.gz -C .
v4l2-ctl --list-devices
ls -l /dev/v4l/by-id/
```

Đặt `plant` bằng đường dẫn by-id của webcam chụp cây, chọn endpoint video-index0; kiểm tra khác thiết bị Brio trong cấu hình USB. Trước khi START, xác nhận vùng chuyển động PTZ và bánh xe đã được chuẩn bị.

```bash
py="$HOME/pbl6-vision-phase1/.venv-vision/bin/python"
port=/dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_10:BD:A3:62:57:9C-if00
plant=/dev/v4l/by-id/THAY_BANG_WEBCAM_CHUP_CAY-video-index0
run="$HOME/pbl6-mission-ptz-$(date +%Y%m%d-%H%M%S)"
"$py" -u scripts/phase8_mission.py --mode AUTONOMOUS_FIELD --serial-port "$port" \
  --experimental-wheel-map "$HOME/experimental-wheel-map.json" \
  --usb-profile edge/config/usb_webcam_measured_130mm.json \
  --ptz-camera-device "$plant" --output "$run" --no-web
```

Gõ `START` để bắt đầu. `PAUSE`, `ABORT`, `E_STOP` vẫn có tác dụng. Ngay tại trạm đầu, kiểm tra thứ tự HOME, đủ ảnh, PARK và xe tiếp tục. Khi test hoàn tất:

```bash
grep -E '"event": "(mission_marker|marker_stop_confirmed|station_ptz_start|station_ptz_capture|station_ptz_complete|station_ptz_failed|station_task_end|mission_summary)"' "$run/mission.jsonl"
find "$run/station-images" -name '*.png' | sort
cat "$run/summary.json"
```

## Nghiệm thu

PASS offline: 195 edge unit tests, 8 contract tests, 47 integration tests, 38 vector Serial chung và toàn bộ suite native ESP32-S3. Build thành công `n8r2_mission_ptz`, `n8r2_ptz` và `n8r2_pwm_mission`. Kiểm thử mới xác nhận trình tự HOME–capture–PARK–STOP, hủy khi xe mất xác nhận đứng yên, xử lý STATUS bị ARM ghi đè và khóa liên động trên MCU.

HARDWARE_TEST_PENDING cho profile tích hợp. Cần xác minh camera cây mở được đồng thời Brio, dừng ở mỗi trạm, ảnh ở đúng preset, PARK về MIN, tiếp tục hành trình, dừng END và dừng khẩn trong cả hai giai đoạn. Chưa nạp firmware hoặc cấp lệnh chuyển động trong lần build offline.

## Mission Pan/Tilt khi trục Z được tháo hoặc cố định

Profile `n8r2_mission_pan_tilt` công bố PTZ JSONL minor 3. Pi dùng
`--pan-tilt-only` và chỉ gửi PAIR, PAN, HOLD và các lệnh quản lý trạng thái.
Ở START, PAIR đặt Pan 0° và Tilt đã xác nhận. Ở trạm, xe dừng rồi chụp hai góc
Pan 0° rồi 180° tại mỗi trạm. Ở END hoặc khi reset, PAIR đưa hai servo về
90° và PTZ_STOP xác nhận đã dừng. Firmware khóa quyền phát xung Z, giữ chân
stepper ở mức an toàn và từ chối HOME/Z/PRESET/STEPS/CYCLE.
Profile chỉ dùng khi cụm nâng đã được cố định cơ khí và nguồn tải Z đã ngắt.
Liên động bánh xe với Pan/Tilt, watchdog, STOP và E-STOP vẫn hoạt động.

Pi gửi `ptz_axes: ["pan", "tilt"]` cho backend. App hiển thị Tilt trong xác
nhận START và Pan/Tilt trong mục tư thế. START vẫn cần xác nhận vùng chuyển
động trống. Các profile cũ tiếp tục dùng các bước xác nhận tương ứng với Z.

Để build firmware offline trên laptop:

```powershell
pio run -d firmware/esp32s3 -e n8r2_mission_pan_tilt
```

Khi ESP32 đã chạy profile mới, kiểm thử trên Pi với nguồn bánh xe tắt:

```bash
cd ~/pbl6-vision-phase5
py="$HOME/pbl6-vision-phase1/.venv-vision/bin/python"
out="$HOME/pan-tilt-dry-$(date +%Y%m%d-%H%M%S)"
"$py" -u scripts/mission_ptz_dry_run.py --pan-tilt-only --tilt 90 \
  --serial-port /dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_10:BD:A3:62:57:9C-if00 \
  --camera-device /dev/v4l/by-id/usb-Jieli_Technology_USB_Composite_Device-video-index0 \
  --output "$out" 2>&1 | tee "$out.log"
```

### Vận hành app khi trục Z bị vô hiệu hóa

Chạy Mission Phase 8 với `--pan-tilt-only` và firmware `n8r2_mission_pan_tilt`
(PTZ JSONL minor 3). Profile này không phát bước Z, không gọi HOME/Z, và không
dùng Z_MIN/Z_MAX làm điều kiện READY. App chỉ yêu cầu Tilt cùng xác nhận vùng
chuyển động; trường Z không được gửi lên Pi. Lệnh RESET đặt Pan/Tilt về 90° rồi
xác nhận PTZ_STOP. Việc này phù hợp khi trục Z đã tháo hoặc bị khóa cơ khí; không
dùng profile này để vận hành trục nâng.

The app launcher described below has been retired. The active field launcher is
`scripts/run_vehicle_web_pi.sh`; the web UI serves mission control on port 8081
and preserves MissionManager and PTZ interlocks.

Chạy web control sau khi xác nhận cấu hình phần cứng và PTZ:

```bash
cd ~/pbl6-vision-phase5
bash scripts/run_vehicle_web_pi.sh
```
