> **Cập nhật: không dùng nút E-stop, A4 để trống. Giữ hai limit A2/A3, STOP phần mềm và watchdog. Ngắt đúng nguồn motor khi cần dừng bằng phần cứng.**

# Phần cứng hiện hành — CSI nhận trạm, USB chụp lá, Uno ULN2003

| Thiết bị | Nhiệm vụ | Phần mềm / người |
|---|---|---|
| ESP32 + driver bánh + motor bánh 12V | Cảm biến bám line, encoder, vật cản, giữ dừng | Firmware ESP32; TV1 |
| Raspberry Pi 4 | Điều phối, ảnh trạm, YOLO lá và giao tiếp server | raspberry_pi/; TV2, tích hợp cùng TV1 |
| Pi Camera CSI | Gá cố định nhìn mặt đường, nhận trạm/END | Picamera2; TV2 |
| USB webcam | Gắn Z/Pan/Tilt, chụp lá phải/trái và preview | OpenCV; TV2 |
| Uno R3 | Điều khiển Z và hai SG90 | arduino/dieu_khien_he_thong/; TV2 |
| 28BYJ-48 5V + ULN2003 | Nâng/hạ camera qua cơ cấu Z | IN1–IN4; không dùng STEP/DIR/EN |
| Hai SG90 180° | Pan trái/phải, Tilt ngẩng/cúi | D2/D3 Uno, nguồn ngoài |
| Hai công tắc limit cơ NC | Giới hạn dưới/trên | A2/A3; COM về GND, NC về chân đọc |

Nguồn motor bánh 12V khác nguồn 5V của 28BYJ-48/SG90. Không cấp 12V vào Uno GPIO,
servo SG90 hoặc motor Z 5V. Nguồn thực tế chưa được xác nhận đủ dòng cho toàn cụm.

## Đấu dây Uno

| Tín hiệu | Chân Uno |
|---|---|
| Pan / Tilt | D2 / D3 |
| ULN2003 IN1 / IN2 / IN3 / IN4 | D4 / D7 / D11 / D12 |
| Limit dưới NC / trên NC | A2 / A3 |

Uno nhận điện qua USB. ULN2003 và hai servo lấy nguồn 5V ngoài đủ dòng;
GND Uno, GND nguồn ngoài và các module nối chung. Khi dùng USB, không đưa dương nguồn ngoài
vào chân 5V Uno. Không suy vị trí chân theo hình: tìm nhãn in trên board.

Xem hình trong `tai_lieu/so_do_dau_day/` và quy trình ở `HUONG_DAN_SUA_UNO_ULN2003.md`.
Sơ đồ limit áp dụng công tắc cơ COM/NC/NO, không áp dụng trực tiếp module VCC/GND/OUT.

## Hiệu chuẩn trước khi dùng firmware chính

- Mặc định `DA_XAC_NHAN=false`, `BUOC_MM=0`, `Z_MAX=0` để không dùng nhầm thông số cũ.
- Đo half-step/mm, chiều tăng Z, hành trình an toàn và khoảng lùi nhả limit.
  Z=0 nằm tại vị trí đã lùi nhả limit dưới, không phải đang đè công tắc.
- Góc Pan 30–150°, Tilt 60–120° và khởi tạo 90° là giá trị thử, chưa có số đo cơ khí.
  Tháo camera/tải/gá để thử linh kiện; kiểm tra vướng cáp và giới hạn trước khi lắp.
- Giữ cuộn stepper khi dừng/timeout không bảo đảm chống tụt. Cần cơ cấu chống rơi khi mất điện.
- Limit ban đầu HIGH bị từ chối HOME; kiểm tra dây và giải phóng bằng thao tác cơ khí an toàn,
  không nối tắt bảo vệ. Limit NC đơn lẻ không phân biệt mọi trường hợp chạm và đứt dây.
- Đồng bộ số đo vào `cau_hinh/camera.json`; `z_max_mm=100` hiện chỉ phục vụ demo mô phỏng.
- Timer servo được thư viện Servo quản lý; module Z đổi pha theo micros(), không có vòng chờ
  dài. Không dùng delay() hoặc while chờ motor chạy xong trong vòng điều khiển.
- Uno timeout lệnh 120 giây và heartbeat 800 ms; Pi gửi HB khoảng 200 ms khi chờ.
  Kiểm tra thời gian nâng thật. Nếu cần đổi timeout phải đồng bộ Pi và bộ điều phối.

## Kết nối và chạy Pi thật

- CSI chỉ do NguonCameraTram/Picamera2 sở hữu. USB webcam lá do CameraUSB sở hữu.
  Xem CAMERA_CSI_TRAM_USB_LA.md cho cách cài Picamera2.
- Một USB Serial cho ESP32, một USB Serial riêng cho Uno; cấu hình by-id đúng thiết bị.
- Chép model thật vào mo_hinh/yolo26.onnx; ZIP này không chứa trọng số YOLO của người dùng.
- mo_phong, phan_cung_da_xac_nhan và xe.json.da_hieu_chinh chỉ đổi sau khi đã thử/đo.
- camera.json.server trỏ máy server thực; 127.0.0.1 trên Pi nghĩa là chính Pi, không phải laptop.
  Token lấy từ XE_TOKEN, không ghi vào Git. Chỉ mở LAN tin cậy; truy cập Internet cần cấu hình HTTPS.
- Chưa đo lại độ trễ YOLO hoặc tổng chu kỳ trên Pi; không suy pipeline đủ nhanh chỉ từ 12 ms inference.
