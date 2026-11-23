> Xe hiện hành: ../PBL6_Autonomous_Car/. Xem ../THAY_DOI_XE_MOI.md; giao thức giữ nguyên, RUN/CAP chỉ PWM90–100. Mô tả đường dẫn xe cũ bên dưới là lịch sử.

# Phân công
- TV1: giữ thuật toán xe ESP32; hiệu chỉnh encoder, tốc độ, quãng dừng/cua;
  giao tiếp Pi và HOLD/QUIET/watchdog; xác nhận dừng không thay bằng ACK.
- TV2: camera trạm/OpenCV, adapter Pi, Z/Pan/Tilt/Uno, ảnh/YOLO, outbox/server/web.
- Cả hai: thống nhất giao thức, mẫu mốc/END, nguồn/E-stop, thử một trạm rồi cả tuyến.
- Không mở thêm Serial ESP32 ở file khác hoặc để hai parser đọc tranh nhau.
- Không dùng Uno điều khiển bánh trong bản ghép này. dong_co_xe.h/PHAN_XE.md
  trong thư mục Uno là di sản gốc để đối chiếu, không phải phần xe đang chạy.
