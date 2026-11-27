# Entry point dùng chung với firmware 4 mắt

Tên thư mục cũ được giữ để IDE vẫn mở được sketch. Nội dung .ino nay dùng
trực tiếp LineFollower.cpp và main.cpp của PBL6_Autonomous_Car; không còn
sonar, encoder, Pi hoặc thuật toán 3 mắt trong sketch này.

Sửa thuật toán tại `../PBL6_Autonomous_Car/src/LineFollower.cpp`, tham số tại
`../PBL6_Autonomous_Car/include/Config.h`. Vị trí mắt: -3, -1, +1, +3 cm;
GPIO16, 36, 39, 17. BLACK mặc định HIGH. Chỉ có một bản thuật toán dùng chung.

Build ESP32 đã kiểm chứng bằng PlatformIO. Sketch tương thích cần Arduino
ESP32 core 3.x; không tuyên bố đã compile bằng Arduino IDE/arduino-cli.
Source cũ đã được chuyển nguyên vẹn sang archive/legacy_sketch_20261127_075123.
