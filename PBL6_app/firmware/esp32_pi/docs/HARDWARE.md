# Phần cứng giữ nguyên

| Thành phần | GPIO / cấu hình |
| --- | --- |
| L298N trái | ENA=25, IN1=26, IN2=27 |
| L298N phải | ENB=33, IN3=18, IN4=19 |
| Line | LEFT=16, CENTER=32, RIGHT=17, BLACK_LEVEL=HIGH |
| Encoder D0 | LEFT=21, RIGHT=4, RISING, deglitch=250 µs |
| Sonar trước | TRIG=23, ECHO=34 |
| Sonar trái | TRIG=22, ECHO=35 |
| Sonar phải | TRIG=13, ECHO=14 |
| PWM motor | LEDC Core 3.x, 1000 Hz, 8 bit |
| Serial | 115200 baud, TX buffer 4096 byte |

Board người dùng cung cấp: ESP32 DevKit V1, 38 chân. Chọn board ID
`esp32doit-devkit-v1`; không suy luận hoặc thay GPIO theo số chân.

Giữ PPR trái/phải 20, đường kính bánh 6.5 cm; đây vẫn là thông số cần hiệu
chuẩn như code gốc. Track 13 cm từ mép ngoài 16 cm và bánh rộng 3 cm. Thân dài
25 cm, sonar bên đặt ở đầu xe. Không thêm camera, servo hoặc stepper.

EncoderDriver là nơi duy nhất đăng ký ISR và đọc/xóa bộ đếm có khóa. ISR giữ
nguyên thao tác ngắn: đọc micros, khóa ISR, đếm cạnh hợp lệ, mở khóa. Con trỏ
context ISR được gắn vào đúng RobotContext của RobotApp duy nhất; không tạo
lại đối tượng driver trong loop. Không logging/cấp phát/chờ trong ISR.

RobotApp giữ nguyên thứ tự khởi tạo cũ: Serial → pin motor → pin line → pin
sonar → attach PWM/dừng motor → attach encoder → mốc phase → đọc line → READY.
