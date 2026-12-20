# GPIO ESP32-S3-DevKitC-1 N8R2 v1.1

Bảng này dùng số GPIO in trên PCB. Mã lấy chân từ [BoardPins.h](../include/config/BoardPins.h). Đã đối chiếu biến thể **ESP32-S3-WROOM-1-N8R2**, Flash Quad 8 MiB, PSRAM Quad 2 MiB. GPIO35–37 khả dụng ở bản Quad này. [Sơ đồ chân và bảng biến thể Espressif](https://docs.espressif.com/projects/esp-idf/en/v5.0.3/esp32s3/hw-reference/esp32s3/user-guide-devkitc-1.html) · [Hướng dẫn phần cứng S3](https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32s3/schematic-checklist.html)

| Khối | Tín hiệu theo thứ tự | GPIO | Sau khi HAL khởi tạo |
|---|---|---|---|
| L298N trái | ENA, IN1, IN2 | 4, 5, 6 | LOW |
| L298N phải | ENB, IN3, IN4 | 7, 8, 9 | LOW |
| Line | Trái ngoài, trái trong, phải trong, phải ngoài | 10, 11, 12, 13 | Input |
| Sonar trước | TRIG, ECHO | 14, 15 | LOW, Input |
| Sonar trái | TRIG, ECHO | 16, 17 | LOW, Input |
| Sonar phải | TRIG, ECHO | 18, 21 | LOW, Input |
| Encoder | Trái, phải | 39, 40 | PCNT riêng mỗi bánh |
| Servo | Pan, Tilt | 1, 2 | Input, LEDC chưa gắn |
| Driver Z | IN1, IN2, IN3, IN4 | 35, 36, 37, 47 | LOW |
| Hành trình Z | Z_MIN, Z_MAX | 41, 42 | Boot pull-up theo cấu hình cũ. [Phase 9.2](PHASE9_2_REPORT.md) yêu cầu xác minh NC/NO và điện trở kéo trước khi cấp quyền. |
| USB native | D−, D+ | 19, 20 | USB Serial/JTAG cho Pi |
| UART0 | TX, RX | 43, 44 | Bridge USB-to-UART, debug 115200 |
| RGB v1.1 | LED trên bo | 38 | Dành riêng |
| Dự phòng | — | 48 | Dành riêng |

Compile-time kiểm tra 26 GPIO chức năng, chân trùng, chân dành riêng, chân strap và chân không được đưa ra trên target. Giữ JTAG theo đường USB khi GPIO39–42 dùng cho encoder/limit. [JTAG Espressif](https://docs.espressif.com/projects/esp-idf/en/latest/esp32s3/api-guides/jtag-debugging/configure-other-jtag.html)

Trước khi đấu, kiểm tra nhãn N8R2 và phiên bản PCB. Hạ mức ba ECHO HC-SR04 và các ngõ ra 5 V trước khi vào ESP32-S3. Tháo jumper L298N trên ENA/ENB và dùng pull-down ngoài để giữ enable thấp trong khoảng reset trước khi firmware khởi tạo. Xác minh model driver Z và khả năng giữ tải khi cuộn mất điện trước khi đấu cấp tải. Dùng nguồn theo thông số linh kiện, chung GND tín hiệu và tránh cấp ngược USB. Kiểm tra limit COM–NC và mức điện encoder trên bench. [Hồ sơ phần cứng](HARDWARE_PROFILE.md)
