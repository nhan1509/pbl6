# Ghép xe module mới với Pi

Giữ nguyên cấu trúc và thuật toán từ ZIP xe mới. Thêm PiControl riêng, nối qua
RobotApp/SerialCommand/RobotContext và chặn đầu ra ở MotorDriver. MIN_MOVE_PWM=90,
PinConfig, LineController, MotionController, ObstacleAvoidance, EncoderDriver,
UltrasonicSensor giữ nguyên byte so với ZIP đối chiếu. SafetyManager chỉ thêm báo nguyên nhân ABORT qua Serial; thuật toán kiểm tra an toàn được giữ.

## Nạp đúng project

Mở folder PBL6_Autonomous_Car trong VS Code → PlatformIO environment esp32devkit_v1.
platformio.ini giữ nguyên board/core của TV1, thêm -DPBL6_PI_CONTROL_ENABLED=1.
platformio.ini ở GỐC toàn project vẫn là Uno; không dùng nó để nạp ESP32.

Mặc định ESP32 giữ dừng khi khởi động. Pi phải HELLO, chờ HOLD/QUIET rồi RUN.
Không nhập A/F để chạy khi Pi mode đang bật. S/M vẫn dừng và chốt lỗi; D/E để xem.
Muốn thử xe độc lập theo tài liệu TV1, đổi cờ build thành 0 và Build/Upload lại;
không dùng firmware độc lập đó cho chuyến có Pi.

## Giao thức giữ nguyên với adapter Pi

PI id HELLO → PI id OK HELLO
PI id HOLD → PI id OK HOLD
PI id RUN pwm → PI id OK RUN
PI id CAP pwm → PI id OK CAP
PI 0 HB (không ACK)
PI 0 STATUS → PI 0 STATE ticket held quiet fault mode left_count right_count

RUN/CAP chỉ nhận số nguyên 90..100, ticket mới. RUN cần HELLO và giữ yên encoder.
Heartbeat mất hơn 800 ms thì chốt lỗi, giữ dừng; HELLO mới không tự xóa lỗi.
Trong chế độ Pi: vật cản thông thường được xử lý bằng thuật toán né cũ. Pi tạm ngừng nhận trạm ở mode 2..11, đợi ảnh mới khi quay lại FOLLOW_LINE rồi tiếp tục. Va chạm khẩn cấp, không đủ khoảng trống và lỗi encoder vẫn có thể gây ABORT theo code cũ.

## PWM và tốc độ thật

TV1 đã đổi MIN_MOVE_PWM=90. Giữ 65/45 sẽ không có hành vi như bản cũ. Gói ghép đặt
pwm_chay=90, pwm_tiep_can=90, pwm_min=90, pwm_max=100; Pi từ chối cấu hình thấp hơn.
RUN/CAP cũng cập nhật baseSpeed để giảm tốc từ 100 xuống 90 có tác dụng trên đường thẳng.
Không giả định PWM90 là đủ chậm để dừng tại trạm. Phải đo quãng dừng và hiệu chỉnh mốc;
xe.json.da_hieu_chinh vẫn false. Nếu PWM90 còn quá nhanh, cần trao đổi TV1 về phần điều
khiển/truyền động, không chỉ nhập PWM45 vì module chuẩn hóa nó về mức90.

## Kiểm tra

python test/run_host_tests.py

Chạy bộ PWM hiện hành của TV1 với Pi mode0; bộ Pi integration với mode1;
liên kết src/main.cpp và mọi module như các translation unit riêng.
Runner PowerShell gốc được giữ; runner Python mới bổ sung bài ghép Pi.
Các bài parity cũ so với firmware trước thay đổi PWM90 không phải tiêu chí của bản này.
Chưa biên dịch ESP32 core thật, chưa upload hoặc thử xe vật lý trong môi trường này.

Bản đầy đủ có launcher ở thư mục gốc: 1_NAP_UNO.bat, 2_NAP_ESP32.bat, 3_CAP_NHAT_PI.bat, 4_CHAY_SERVER.bat. Pi chạy bằng bash chay_full.sh. Xem README.md ở gốc để triển khai.
