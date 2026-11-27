# Phần cứng hiện tại — BFD-1000, 5 kênh line

| Thành phần | GPIO / cấu hình |
| --- | --- |
| L298N trái | ENA=25, IN1=26, IN2=27 |
| L298N phải | ENB=33, IN3=18, IN4=19 |
| Line ngoài trái | GPIO16 |
| Line trong trái | GPIO36 / VP |
| Line giữa | GPIO32 |
| Line trong phải | GPIO39 / VN |
| Line ngoài phải | GPIO17 |
| BFD-1000 NEAR / CLP | Không nối, không khai báo GPIO |
| Encoder D0 | LEFT=21, RIGHT=4, RISING, deglitch=250 µs |
| Sonar trước | TRIG=23, ECHO=34 |
| Sonar trái | TRIG=22, ECHO=35 |
| Sonar phải | TRIG=13, ECHO=14 |
| PWM motor | LEDC Core 3.x, 1000 Hz, 8 bit |
| Serial | 115200 baud, TX buffer 4096 byte |

Board người dùng cung cấp: ESP32 DevKit V1, 38 chân. Chọn board ID
`esp32doit-devkit-v1`; không suy luận hoặc thay GPIO theo số chân.

Thứ tự line được tính từ trái sang phải theo hướng xe chạy tiến. Xác định
S1–S5 thực tế theo cách lắp, không mặc định S1 luôn là ngoài trái.
Cấp BFD-1000 từ 3V3, GND chung; không đưa đầu ra 5V vào ESP32.
GPIO36/39 dùng INPUT, không có pull-up/pull-down nội. Nếu đầu ra module hở
collector cần kéo lên ngoài về 3V3 theo mạch module, không để tín hiệu thả nổi.
Motor, encoder, sonar và kênh USB Serial/Pi giữ nguyên chân.

`BLACK_LEVEL` trong include/PinConfig.h hiện giữ HIGH như firmware cũ. Trước
khi chạy, dùng D xác minh bit 1 tương ứng mắt trên line đen: nền trắng 00000,
line ở giữa 00100. Nếu module xuất LOW khi thấy đen, đổi BLACK_LEVEL thành LOW
rồi build/nạp lại. Không suy luận mức kích hoạt chỉ từ đèn LED trên module.

Giữ PPR trái/phải 20, đường kính bánh 6.5 cm; đây vẫn là thông số cần hiệu
chuẩn như code gốc. Track 13 cm từ mép ngoài 16 cm và bánh rộng 3 cm. Thân dài
25 cm, sonar bên đặt ở đầu xe. Không thêm camera, servo hoặc stepper.

EncoderDriver là nơi duy nhất đăng ký ISR và đọc/xóa bộ đếm có khóa. ISR giữ
nguyên thao tác ngắn: đọc micros, khóa ISR, đếm cạnh hợp lệ, mở khóa. Con trỏ
context ISR được gắn vào đúng RobotContext của RobotApp duy nhất; không tạo
lại đối tượng driver trong loop. Không logging/cấp phát/chờ trong ISR.

RobotApp giữ nguyên thứ tự khởi tạo cũ: Serial → pin motor → pin line → pin
sonar → attach PWM/dừng motor → attach encoder → mốc phase → đọc line → READY.
