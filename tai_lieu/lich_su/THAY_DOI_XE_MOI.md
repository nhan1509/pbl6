# Thay đổi để ghép ZIP xe mới

Nguồn xe: pbl6-autonomous_car (1).zip / PBL6_Autonomous_Car.

62 file gốc được giữ đủ: **54 giữ nguyên byte**, **8 chỉnh sửa**; không xóa file.

| File chỉnh | Nội dung |
|---|---|
| platformio.ini | Giữ board/core TV1; bật cờ Pi mode1 |
| src/core/RobotContext.h | Thêm cấu trúc trạng thái Pi, không sửa trường cũ |
| src/app/RobotApp.h/.cpp | Nối PiControl vào parser/vòng control, giữ thuật toán gốc |
| src/communication/SerialCommand.h/.cpp | Hai hook tùy chọn; một parser Serial; khóa lệnh lái cũ khi Pi mode1 |
| src/drivers/MotorDriver.cpp | Chặn PWM khi HOLD/fault, áp cap sau chuẩn hóa PWM90 |
| README.md | Ghi chú chế độ ghép ở đầu; nội dung gốc giữ nguyên |

Thêm src/communication/PiControl.h/.cpp và src/core/PiControlState.h.
Thêm docs/GHEP_VOI_PI.md, test/test_pi_integration/test_main.cpp và test/run_host_tests.py.

## Phía code chung

- cau_hinh/xe.json: tốc độ 100/90 thay 65/45 để khớp PWM tối thiểu90.
- raspberry_pi/phan_xe/xe_esp32.py: kiểm tra cấu hình PWM, giao thức/nhận trạm giữ nguyên.
- kiem_tra/chay_tat_ca.py: dùng bộ kiểm tra xe module mới và Uno hiện hành.
- kiem_tra/test_pwm_xe_moi.py: bắt lỗi khi dùng lại cấu hình PWM cũ.
- Uno chính, camera lá/YOLO, bộ điều phối, server/web và xác nhận gốc Z đặt tay giữ nguyên.
- esp32_line_3sensor_ultrasonic_avoid/ và tests/esp32_avoid/ là bản cũ lưu đối chiếu,
  không phải firmware ESP32 triển khai lần này.

Xem DOI_CHIEU_XE_MOI.json để đối chiếu SHA256 từng file và patches/ghep_xe_module_moi.patch.
