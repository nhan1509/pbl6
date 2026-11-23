# Kết quả kiểm tra bản đầy đủ

- Python: 45 bài, PASS; gồm full 6 trạm, 12 ảnh, END; HTTP/web; các trạng thái né và serial phân mảnh.
- ESP32 native C++: PASS giao thức, watchdog, HOLD/RUN, né vật cản bằng FSM gốc và dừng khẩn cấp.
- Uno native C++: PASS; kiểm tra riêng profile triển khai 25 half-step/mm, giới hạn 20 mm.
- Triển khai: PASS sao lưu, giữ model/ảnh/camera, đồng bộ token, cài lặp và chọn cổng/project theo USB.
- Hash source khớp manifest; goi_pi.zip khớp source trong bộ này.
- ObstacleAvoidance.cpp, LineController.cpp, MotionController.cpp, RobotApp.cpp, MotorDriver.cpp giống từng byte so với ZIP gốc người dùng cung cấp.

Các kiểm tra dùng camera, GPIO, serial và AI mô phỏng trên máy phát triển. Chưa chạy xác nhận trên xe thật; không suy ra đã đo quãng phanh hay hành trình cơ khí. Các launcher Windows được kiểm tra logic Python/lệnh tạo ra, chưa thực thi trên máy Windows của người dùng.
