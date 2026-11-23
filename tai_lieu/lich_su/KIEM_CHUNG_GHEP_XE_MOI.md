# Kiểm chứng bản ghép xe module mới

- Bộ PWM hiện hành TV1, Pi mode0: PASS. Kiểm tra biên PWM90, output duty,
  ramp/đảo chiều, sync encoder, dừng mỗi bánh, bám line/khôi phục, lệnh tay và dừng.
- Bộ Pi mode1: PASS. Khởi động giữ dừng, HELLO/QUIET, parser Serial thật,
  PWM90–100, cập nhật baseSpeed theo RUN/CAP, từ chối65/45/sai tham số,
  chống ticket cũ, khóa lệnh lái cũ, STOP, mất heartbeat và gặp vật cản.
- Production main.cpp + mọi module liên kết riêng với Pi mode1: PASS C++ host.
- 30 Python tests chạy: 29 PASS, 1 SKIP thiếu OpenCV/numpy ở host.
  Bao gồm HTTP server + Pi mô phỏng, tuyến 6 trạm/END, 12 ảnh, outbox,
  điều phối dừng/lỗi, gốc Z đặt tay.
- 2 kiểm tra thêm của Pi: PASS (cấu hình100/90 hợp lệ, cấm cấu hình PWM cũ).
- Python compileall: PASS.
- Uno/camera/YOLO/web/server giữ byte so với bản tích hợp liền trước;
  không thay đổi firmware Z/Pan/Tilt trong lần ghép xe mới.

Không chạy parity lịch sử trước thay đổi PWM90 làm tiêu chí cho bản TV1 mới.
Chưa biên dịch toolchain ESP32 thật, chưa upload hoặc chạy phần cứng xe/Pi/Uno.
Cờ hiệu chỉnh xe và xác nhận phần cứng vẫn false; model ONNX phải chép riêng.
PWM90 chưa được chứng minh là đủ chậm để dừng đúng trạm trên xe thật.
