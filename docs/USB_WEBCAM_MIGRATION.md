# PBL6 – USB Webcam, mount 200 mm

## Audit và thay đổi

Entry point tự hành `scripts/phase6_autonomous.py` dùng pipeline `vision/pipeline.py`, `line_tracker.py`, `scanline.py`, `control/path_geometry`, `lookahead`, `pure_pursuit` và `control/autonomous.py`. Serial vẫn đi qua SerialService, MotionLink, DriveController và MotorCommandArbiter. GPIO, encoder, polarity, PTZ và firmware được giữ nguyên. Camera mới mặc định cho dry-run, line test (khi không chọn config CSI cũ), manual drive, corner capture và Phase 5 `--camera`. `camera_test.py` và các profile `ground-200mm`, `ground-230mm` dành cho kiểm thử CSI lịch sử; chọn rõ `--camera-height` để replay/kiểm thử tương thích. USB FIELD và LIFTED bị khóa cho đến nghiệm thu hệ tọa độ thực tế.

File mới: `camera/frames.py`, `camera/usb_webcam.py`, `camera/usb_profile.py`, `edge/config/usb_webcam.json`, `scripts/usb_camera_test.py`, `edge/tests/test_usb_camera_migration.py`, tài liệu này và ảnh minh họa. File chỉnh sửa: `camera/picamera2_manager.py` (dùng contract frame chung), `control/path_geometry/coordinates.py`, `control/path_tracking.py`, `edge/config/phase3_path_tracking.json`, `scripts/phase6_autonomous.py`, `scripts/phase5_serial.py`, `scripts/manual_drive.py`, `scripts/corner_capture.py`, `scripts/line_test.py`, `scripts/path_simulate.py`, `tests/integration/test_phase6_dry_run.py`.

USB V4L2 ưu tiên `/dev/v4l/by-id/*video-index0`; nếu nhiều thiết bị yêu cầu chọn rõ. Đọc frame kiểm tra kích thước thực, báo FPS/format thương lượng và FPS thu ảnh đo trên Pi. Khi đọc lỗi, giải phóng handle và thử kết nối lại; dry-run/USB validation không dùng frame cũ. Với manual drive, camera lỗi hoặc quá cũ sẽ STOP. OpenCV/V4L2 có thể chặn trong read tùy driver, cần đo trên webcam thật. `controls` là tên điều khiển V4L2 có trong `--list-ctrls`; chỉ áp dụng sau khi xác minh trường hỗ trợ. Ví dụ các trường có thể gồm exposure, gain, brightness, contrast, white balance, autofocus; không giả định thiết bị có đủ trường.

## 1. Kiểm tra USB camera trên Pi

```bash
cd ~/pbl6-vision-phase5
py="$HOME/pbl6-vision-phase1/.venv-vision/bin/python"
sudo apt install v4l-utils python3-opencv
ls -l /dev/v4l/by-id/
v4l2-ctl --list-devices
"$py" scripts/usb_camera_test.py --list
```

Nếu có nhiều thiết bị, chọn đường dẫn ổn định `dev=/dev/v4l/by-id/...-video-index0` từ kết quả rồi dùng `--camera-device "$dev"`. Kiểm tra các chế độ và điều khiển thực tế:

```bash
v4l2-ctl -d "$dev" --list-formats-ext
v4l2-ctl -d "$dev" --list-ctrls-menus
"$py" -u scripts/usb_camera_test.py --camera-device "$dev" --seconds 180
```

Khi chỉ có một webcam, bỏ `--camera-device "$dev"`. `edge/config/usb_webcam.json` cấu hình 320x240, 30 FPS, MJPG là chế độ yêu cầu ban đầu. Chỉnh theo chế độ V4L2 thực tế; khi thay resolution/FOV phải đo lại scale. Nền trắng/line đen dùng Otsu, Gaussian và morphology hiện có. ROI USB gồm 9 dải từ 10% đến 90% chiều cao, điểm đánh giá 50% tại tâm. Threshold mode và ROI nằm trong profile. Không dùng số đo chiều rộng cũ; trước hiệu chuẩn chiều rộng fallback chỉ dùng debug pixel.

Tunnel trên Windows:

```powershell
ssh -4 -N -o HostKeyAlias=tomato -o StrictHostKeyChecking=yes -o ExitOnForwardFailure=yes -L 127.0.0.1:18081:127.0.0.1:8081 pi@192.168.2.2
```

Mở http://127.0.0.1:18081/, dùng Download original PNG. Thử rút/cắm USB trong lúc preview; kiểm tra trạng thái camera_fault rồi streaming, FPS và số lỗi. Lưu ảnh lưới nguyên bản, line thẳng giữa/trái/phải và cua hai chiều. Lượt thử có lỗi camera phải được đánh giá riêng.

## 2. Hiệu chuẩn mặt phẳng

Đặt lưới phẳng ở đúng mặt đường, webcam vuông góc và cố định góc xoay, kiểm tra bằng mũi tên hướng xe tiến hiện ở phía trên ảnh. Đo ít nhất ba đoạn ngang và ba đoạn dọc ở các vị trí khác nhau, ghi chiều dài từng đoạn bằng pixel trên PNG gốc và số ô 10 mm (xác minh lại pitch). Tránh đo ảnh browser đã resize. Chênh lệch scale quá 5% giữa các đoạn sẽ bị công cụ từ chối; nếu có cong lưới, tilt hoặc distortion, cần hiệu chuẩn checkerboard đầy đủ và kiểm tra phần dư trước khi dùng mô hình affine. Không có distortion matrix cũ được sử dụng.

Tạo file profile mới bằng những số đo thật (thay PX_X1, CELLS_X1 ... bằng giá trị đo; lặp lại tương tự từng trục):

```bash
"$py" scripts/usb_camera_test.py --grid-image grid.png --grid-mm 10 \
  --camera-device "$dev" \
  --x-span PX_X1 CELLS_X1 --x-span PX_X2 CELLS_X2 --x-span PX_X3 CELLS_X3 \
  --y-span PX_Y1 CELLS_Y1 --y-span PX_Y2 CELLS_Y2 --y-span PX_Y3 CELLS_Y3 \
  --output-profile edge/config/usb_webcam_measured.json
```

Tâm ảnh `(width/2,height/2)`, +X phải, +Y lên. `CoordinateTransform.usb_ground` tạo phép affine từ hai scale thực đo; tọa độ camera `(x,y)` rồi chuyển sang trục bánh `(x,y+0.15)`. Tâm ảnh trong hệ trục bánh `(0,+0.15)`, trục bánh trong hệ camera `(0,-0.15)`, theo sơ đồ cập nhật của người vận hành. Camera được gá phía sau; vị trí thân camera và tâm vùng quan sát là hai tham chiếu đã được phân biệt trong sơ đồ. Đo trực tiếp hình chiếu của hai tâm trước khi dùng motion. Overlay đánh dấu trục bánh hoặc ghi outside image. Lateral error tại trục bánh chỉ báo khi Y=0 nằm trong đoạn quan sát; nếu không, giá trị null. Pure Pursuit giữ 0.190 m tham chiếu, dùng đoạn quan sát thực và khoảng cách thực từ trục bánh. Không dự đoán đường phía trước khi thiếu support. Chưa hiệu chuẩn thì metric target bị khóa.

## 3. Dry-run và xác nhận hướng lái

Dừng mọi ứng dụng đang mở webcam hoặc Serial, ngắt nguồn tải motor, rồi chạy:

```bash
cd ~/pbl6-vision-phase5
py="$HOME/pbl6-vision-phase1/.venv-vision/bin/python"
port=/dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_10:BD:A3:62:57:9C-if00
"$py" -u scripts/phase6_autonomous.py --mode AUTONOMOUS_DRY_RUN --seconds 120 \
  --usb-profile edge/config/usb_webcam_measured.json --serial-port "$port" \
  --capture-lookahead-loss "$HOME/usb-dryrun-$(date +%Y%m%d-%H%M%S)" \
  2>&1 | tee "$HOME/usb-dryrun.log"
```

Đẩy xe bằng tay, kiểm tra line trái → command curvature dương → bánh phải nhanh hơn; line phải ngược lại. Line giữa cho tốc độ hai bánh gần bằng nhau. Applied PWM phải 0/0. Log gồm device, resolution, FPS, Vision state/confidence, center pixel/camera, axle, lateral error nếu có, lookahead, steering angular velocity, wheel velocity/PWM và encoder. Capture cũ vẫn giữ nguyên. Kiểm tra camera/encoder thật, static test và dry-run thật trước khi mở chế độ motion USB. Trong lần thử đầu, ghi lại ảnh lưới, từng loại line và log.

## Kết quả phần mềm và giới hạn

PASS: tọa độ (tâm, đảo Y, giữ X, axle, inverse); line giữa/trái/phải và cua trái/phải từ hình học tổng hợp; USB reconnect với V4L2 mock; dry-run USB với camera/Serial mock không gửi ARM/PWM; toàn bộ regression `scripts/check.py` và codec chung. Hình minh họa `data/usb-camera-migration/synthetic-coordinate-overlay.png` chỉ dùng để kiểm tra cách vẽ, không phải ảnh đo. SSH Pi 192.168.2.2 timeout trong lượt triển khai. HARDWARE_TEST_PENDING: nhận diện webcam/model, FPS, reconnect thực, scale lưới, distortion, hướng gá, line trên bạt, góc cua và dry-run trên Pi. Firmware không cần nạp lại cho đổi camera. Chưa xác nhận nghiệm thu hardware.
