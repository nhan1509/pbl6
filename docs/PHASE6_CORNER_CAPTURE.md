# Ghi dữ liệu đẩy tay qua cua

`corner_capture.py` ghi đồng bộ ảnh IMX708, kết quả Vision/Path và telemetry encoder ESP32-S3 theo từng frame. Công cụ dùng Serial `SERIAL_CONNECTED_SAFE`, không ARM và không gửi lệnh tốc độ. Có thể ghi khi MCU ở `LOCKED` hoặc `FAULT` nếu telemetry mới xác nhận `armed=false` và PWM hai bánh bằng 0; nếu thấy output motor, công cụ gửi STOP và kết thúc. Fault hiện có được giữ nguyên, không tự CLEAR_FAULT.

## Trước khi ghi

- Không chạy đồng thời `phase6_autonomous.py` hoặc chương trình khác đang giữ camera/Serial.
- Giữ ESP32 nối USB với Pi để đọc encoder. Đảm bảo nguồn động cơ đã ngắt và driver không thể làm motor tự chạy.
- Đặt xe trước đoạn cua, camera ở đúng cấu hình hiệu chuẩn đang dùng. Thông số mặc định dưới đây là camera 230 mm.
- Đẩy xe chậm, đều theo đúng hướng tiến trên tuyến. Tránh nhấc bánh hoặc xoay thân xe bằng tay giữa lượt.
- Ghi đủ đoạn trước cua, toàn bộ cua và một đoạn sau cua; chạy lại 2–3 lượt nếu các encoder đọc ổn định.

## Chạy trên Pi

```bash
cd ~/pbl6-vision-phase5
py="$HOME/pbl6-vision-phase1/.venv-vision/bin/python"
port=/dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_10:BD:A3:62:57:9C-if00
out="$HOME/pbl6-corner-manual-$(date +%Y%m%d-%H%M%S)"
log="${out}.log"

"$py" -u scripts/corner_capture.py --serial-port "$port" \
  --camera-height 230mm --seconds 60 --output "$out" \
  2>&1 | tee "$log"
```

Có thể kết thúc sớm bằng Ctrl+C. Mỗi lần cần dùng thư mục output mới. Tên thư mục và log console có timestamp để không ghi đè lượt cũ.

## Dữ liệu đầu ra

- `frames/000001.png`, ...: ảnh gốc không vẽ overlay.
- `records.jsonl`: mỗi dòng nối frame với timestamp capture, metadata camera, trạng thái Vision, scanline, hình học path/lookahead, trạng thái lệnh planner, encoder trái/phải, tuổi mẫu encoder và chênh lệch encoder giữa các frame.
- `summary.json`: số frame lưu/bỏ, camera, cấu hình kích thước bánh, track width, encoder pulse/revolution và số đếm cuối.

Encoder lưu cả giá trị thô. Ước lượng yaw trong record giả định đẩy về phía trước và sử dụng chiều tăng encoder; cần kiểm tra giả định này với telemetry thực trước khi dùng để thiết kế controller. Mỗi frame gắn mẫu encoder mới nhất cùng `encoder_age_ms`; dữ liệu quá cũ hoặc sai validity không được coi là đồng bộ chính xác.

## Dùng dữ liệu để xây dựng controller

Trước tiên replay cùng ảnh qua pipeline offline để xác định frame vào cua, offset, heading, curvature, lookahead và lúc mất line. Ghép với chênh lệch encoder để ước lượng góc quay/tiến thực, rồi đề xuất profile **chỉ tiến**: điều chỉnh tốc độ hai bánh theo độ cong và mức chắc chắn của đường. Khi vision không có path/lookahead hợp lệ, dữ liệu capture chỉ dùng để tìm ngưỡng và quy luật; không dùng làm căn cứ tiếp tục cấp PWM khi không quan sát được line.

Capture này không chứng minh một chính sách điều khiển an toàn và không thay thế thử nghiệm giá kê, giới hạn PWM, watchdog, lease hoặc STOP. Không chạy recovery lùi bằng dữ liệu của công cụ này.
