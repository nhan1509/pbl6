# Kiểm thử Brio 100 — hiệu chuẩn và dry-run

## Camera và hiệu chuẩn

Logitech Brio 100, đường dẫn ổn định `/dev/v4l/by-id/usb-046d_Brio_100_2443APP9EZ18-video-index0`. Webcam Jieli cũng xuất hiện trên Pi, vì vậy chọn thiết bị cụ thể. V4L2 hỗ trợ 320×240 30 FPS; phiên live thương lượng MJPG 30 FPS, đo 29,57 FPS ở frame 4024, 0 lỗi. Ảnh lưới gốc `data/usb-camera-migration/brio100-live-check.png`; người vận hành xác nhận ô 10 mm và mũi tên theo hướng PWM dương.

| Trục | Ba span 10 ô (px) | Scale trung bình (mm/px) | Sai lệch cực đại |
|---|---|---:|---:|
| X | 208, 212, 215 | 0,47253 | 1,74% |
| Y | 213, 211, 212 | 0,47171 | 0,47% |

Profile `edge/config/usb_webcam_measured.json` được dùng cho dry-run. Line 30 mm trên ảnh thẳng cho 62–64 px, 9/9 scanline NORMAL, confidence 0,972 khi replay PNG. Tâm line ở x=153, lookahead [-0,00484; 0,18994] m, command curvature dương và bánh phải nhanh hơn. Hình chiếu trục bánh theo công thức đã chốt ở x=160, y≈438, ngoài ảnh. Vùng nhìn thực theo mô hình affine khoảng 151×113 mm; xác nhận vật lý vị trí trục bánh và distortion toàn ảnh vẫn cần trước khi mở FIELD.

## Lượt dry-run thật 130 mm chưa được áp dụng (baseline 150 mm)

Serial chỉ đọc, thời lượng cấu hình 180 s; log hoàn tất ở 183,354 s (gồm khởi tạo/dọn tài nguyên), 900 telemetry, 0 disconnect bất thường. 231 mẫu vision theo tần suất log (không phải toàn bộ frame): 189 TRACKING, 42 DEGRADED; 25 mẫu lookahead_unavailable, 30 mẫu degraded_pwm_below_floor, 175 mẫu không stop reason, 1 mẫu disconnected lúc khởi tạo. 0 mẫu applied PWM != 0. Encoder cuối [353,1905] so với đầu ổn định [214,1801], chứng minh bánh được đẩy bằng tay. Tám sự kiện lookahead được lưu, mỗi sự kiện 5 ảnh thật.

File log: `data/usb-camera-migration/brio100-dryrun.log`. Ảnh và metadata ở `data/usb-camera-migration/dryrun-events`. Frame 803 đường thẳng vẫn nhìn thấy rõ nhưng các hàng giữa bị phân loại không hợp lệ, đoạn dưới còn support. Frame 1687 ở cua, line rời mép trái phần trên, còn các hàng gần camera. Cả hai có `NO_OBSERVED_RADIUS_INTERVAL` vì đoạn có support nằm dưới bán kính tối thiểu 150 mm của profile cũ. PWM dưới sàn là gate riêng trong planner; chưa sửa motor.

## Replay A/B — 40 PNG ảnh thật quanh tám sự kiện

Mỗi nhóm 5 ảnh replay theo thứ tự với bước thời gian 1/30 s, reset pipeline giữa nhóm. Giữ reference 190 mm, max 230 mm, không ngoại suy. Chỉ thử min distance và Otsu/adaptive. Chỉ số là lệnh hình học hợp lệ, không phải tỷ lệ xe qua cua và không đánh giá đủ false tracking toàn tuyến.

| Threshold | Min distance | Lệnh hợp lệ | Curvature tuyệt đối max (1/m) |
|---|---:|---:|---:|
| Otsu | 150 mm | 19/40 | 4,69 |
| Otsu | 130 mm | 40/40 | 4,91 |
| Adaptive | 150 mm | 21/40 | 4,69 |
| Adaptive | 130 mm | 40/40 | 4,99 |

File chi tiết `data/usb-camera-migration/brio100-lookahead-ab.json`. Candidate `edge/config/usb_webcam_measured_130mm.json` dùng Otsu và min 130 mm, base 190 mm giữ nguyên. `usb_profile.py` hỗ trợ override riêng cho profile USB. Baseline giữ nguyên để so sánh. Host test USB migration PASS sau thay đổi.

## Lượt dry-run candidate 130 mm (đã hoàn thành chương trình)

Pi báo `run_complete` sau 183,220 s, 899 mẫu telemetry, 0 disconnect bất thường, 0 mẫu applied PWM khác 0. Encoder đổi từ [353,1905] đến [481,1997]. Có 202 mẫu log vision, 175 TRACKING, 24 DEGRADED, 3 LOST. Toàn phiên có 1 mẫu lookahead_unavailable (frame 2492, encoder vẫn [353,1905], ảnh line nghiêng gần ngang có vật tối mảnh cắt qua), 30 degraded_pwm_below_floor, 3 line_lost, 1 insufficient_observations. Log và ảnh sự kiện được lưu trong `data/usb-camera-migration/brio100-dryrun-130mm.log` và `dryrun-events-130mm/`.

So sánh riêng khoảng mẫu từ lúc encoder bắt đầu thay đổi đến lần thay đổi cuối (encoder một kênh không xác nhận chiều/chính xác tuyến, tần suất ghi thay đổi theo sự kiện):

| Profile | Số mẫu log khi encoder thay đổi | lookahead_unavailable | degraded_pwm_below_floor | Không lý do dừng |
|---|---:|---:|---:|---:|
| 150 mm | 82 | 22 | 27 | 33 |
| 130 mm | 38 | 0 | 20 | 18 |

Đây là bằng chứng cải thiện lookahead trong lượt đẩy tay quan sát được, không phải tỷ lệ trên tất cả frame hoặc xác nhận hai lượt đi chính xác cùng quỹ đạo. Người vận hành báo đang thử, chưa xác nhận đã vượt hết cua. Planner dry-run mặc định sử dụng giới hạn PWM của nhánh non-FIELD; khi DEGRADED, raw PWM thấp hơn sàn sẽ xuất zero và reset trạng thái ramp của Pure Pursuit. Ví dụ frame 3162: TRACKING/DEGRADED, lookahead hợp lệ, curvature 3,285 m⁻¹, raw PWM [130,200], applied [0,0]. Cần hiệu chuẩn PWM với tốc độ đo từ encoder và đánh giá gate theo support hiện tại trước khi thay đổi logic FIELD. Không mở FIELD khi chưa xác nhận dấu/hình học trên xe và điều khiển động cơ.

Để lặp lại lượt candidate trên Pi sau khi phiên trước kết thúc:

```bash
cd ~/pbl6-vision-phase5
py="$HOME/pbl6-vision-phase1/.venv-vision/bin/python"
port=/dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_10:BD:A3:62:57:9C-if00
run="$HOME/usb-dryrun-brio100-130-$(date +%Y%m%d-%H%M%S)"
"$py" -u scripts/phase6_autonomous.py --mode AUTONOMOUS_DRY_RUN --seconds 180 \
  --usb-profile edge/config/usb_webcam_measured_130mm.json --serial-port "$port" \
  --capture-lookahead-loss "$run" 2>&1 | tee "$run.log"
```
