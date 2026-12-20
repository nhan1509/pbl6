# Hồ sơ phần cứng PBL6 V3

[HardwareProfile.h](../include/config/HardwareProfile.h) là nguồn hằng số danh nghĩa cho S3. [BoardPins.h](../include/config/BoardPins.h) là nguồn duy nhất cho số GPIO. Toolchain, phân vùng và pinout giữ theo Phase 1. [GPIO mapping](GPIO_MAPPING.md)

| Mức bằng chứng | Ý nghĩa | Hiện trạng |
|---|---|---|
| **NOMINAL** | Thông số thiết kế và nhãn linh kiện | Hình học xe/line, PPR, PTZ, nguồn tín hiệu và cấu hình dây bên dưới. |
| **VERIFIED** | Có log hoặc phép đo thật xác nhận | ESP32-S3, Flash 8 MiB và PSRAM 2 MiB init theo log Phase 1. Chưa có log đo cơ khí hoặc linh kiện Phase 2A. |
| **CALIBRATED** | Có phép đo lặp lại và record hiệu chuẩn hợp lệ | NVS hiện được báo `UNCALIBRATED` trong log đã cung cấp. Bench không ghi record. |

| Khối | Thông số danh nghĩa | Cần xác minh |
|---|---|---|
| MCU | ESP32-S3-DevKitC-1 N8R2, Flash 8 MiB Quad, PSRAM 2 MiB Quad | Nhãn PCB và đường USB native khi nối Pi. |
| Bánh DC và L298N | Đường kính 65 mm, bán kính 32,5 mm, khoảng cách tâm hai bánh 130 mm, chu vi 204,2035 mm | Chiều từng bánh và PWM khởi động thực tế. |
| Encoder | Một kênh mỗi bánh, 20 cạnh đếm mỗi vòng bánh, 10,2102 mm/xung danh nghĩa | Cạnh thực, PPR từng bên, mm/xung khi bánh có tải. |
| Line digital | Vị trí `[-37,5; -7,5; +7,5; +37,5]` mm, khoảng cách 30/15/30 mm, rộng 75 mm, hàng mắt phía trước trục **100 mm** | Mức đen HIGH/LOW, khoảng sáng gầm, điểm đặt thực. |
| Tuyến | Line 30 mm, cua danh nghĩa R=250 mm, đường kính 500 mm. Marker 80 × 30 mm, gap 35 mm giả định mép-mép | Đo bề rộng/gap và dung sai ở góc lệch, nhiều bề mặt. |
| Sonar | Ba HC-SR04 FRONT/LEFT/RIGHT, Echo phải hạ về mức GPIO 3,3 V | Điện áp và độ ổn định của ba nhánh. |
| Pan/Tilt | Hai servo vị trí, model chưa xác minh. [Cấu hình Phase 9.2](../include/config/PTZConfig.h) mặc định khóa. | Xác minh giới hạn góc, tần số, trung tính và dải xung từng trục. |
| Z | Mục tiêu 28BYJ-48 + ULN2003, tối đa **200 mm**. Hai limit cơ khí, cực tính chưa xác minh. | Xác minh nhãn, điện áp, sơ đồ cuộn, steps/mm, tiếp điểm và khả năng giữ tải khi mất điện. |

Bench có thể chọn polarity line trong RAM và đặt lại mốc hiển thị xung. Các thao tác này không xác nhận polarity trên xe và không chuyển trạng thái NVS sang CALIBRATED.
