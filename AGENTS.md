# PBL6-v2

- Kiến trúc modular monolith, event-driven, edge-first, offline-first, contract-first. Tách HAL và truyền phụ thuộc qua interface. Dùng state machine cho nghiệp vụ.
- ESP32 sở hữu chuyển động xe. Chỉ MotorCommandArbiter được gửi lệnh cuối đến MotorDriver. Uno chỉ quản lý PTZ. Pi điều phối, MissionManager sở hữu trạng thái chuyến. Backend không ghi GPIO; dashboard chỉ gọi API. Giai đoạn 3 không dùng microservices, MQTT hoặc Redis.
- Giữ nguyên pinout trong docs/hardware_pinout.md. Không tự thay GPIO. Mặc định boot/reset không chuyển động. Chỉ cho phép chạy sau khi xác minh interlock, watchdog, giới hạn và phần cứng. Xác minh driver Z và limit switch trước khi cấp tải.
- ESP32 đọc bốn mắt line và hai encoder. START/STATION/END tương ứng 1/2/3 vạch, đọc hết cụm mới phân loại. Tuyến mới không yêu cầu khai báo trạm. Camera và AI chỉ phục vụ thu ảnh và nhận diện bệnh. Thông số hiệu chuẩn đặt trong cấu hình có phiên bản.
- Tổ chức code theo trách nhiệm. Không dùng delay hoặc I/O blocking trong vòng điều khiển thời gian thực. Không ghi đè code đang hoạt động nếu thiếu lý do. Cập nhật tài liệu khi đổi kiến trúc.
- Khi cần đổi contract, ghi nhận ảnh hưởng lên cả Pi và MCU, chốt với người dùng trước, cập nhật version và vector kiểm thử tương ứng. Tách ACK tiếp nhận khỏi DONE hoàn tất.
- Chạy unit test bằng mock và kiểm thử codec dùng chung trước khi tích hợp. Không upload firmware hoặc kích hoạt cơ cấu trong test mặc định.
- Không hardcode secret. Log có cấu trúc, giới hạn tần suất, bỏ secret và payload nhạy cảm. Đặt dòng ---- giữa các khối debug trên console hoặc kênh debug riêng. UART giao thức chỉ chứa frame máy đọc.
