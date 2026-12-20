# Kế hoạch kiểm thử
| Gate | Kiểm thử | Điều kiện đạt |
|---|---|---|
| G1 | Điện áp, pinout, motor nhấc bánh | Không quá 3.3V GPIO, boot/reset không quay |
| G2 | Line 4 mắt, encoder | 0110 tâm, 1111 ngang; đo mm/xung hai bánh |
| G3 | Cụm 1/2/3, 4 vạch, gap sai, nhiễu | Đúng loại hoặc fault, không đếm mẫu lặp |
| G4 | Cua, sonar, tránh vật cản | Không false stall khi target 0; dừng nếu clearance không rõ; marker gián đoạn fault |
| G5 | Serial mock | CRC lỗi, duplicate, reset, ACK mất, DONE timeout, event resend |
| G6 | Uno | Homing, limit, park, timeout, giữ tải Z |
| G7 | Pi mock | Hai tuyến chưa khai báo, 0/2/6 trạm, retry ảnh, offline, reset |
| G8 | Webcam/AI | Capture mới sau PTZ ổn định, metadata đúng, UNCERTAIN |
| G9 | VPS/web | Auth, TTL, duplicate, manual lease, sync checksum |
| G10 | Tích hợp | Rút USB, mất mạng, e-stop, END, không tự restart |
Đo tối thiểu 30 lượt mỗi loại marker ở nhiều tốc độ, báo confusion matrix và sai số dừng; đây là pilot, chưa đủ chứng minh 99%. Đo p95 latency AI, control jitter, quãng phanh. Không nghiệm thu nếu chưa có giới hạn an toàn đo thực tế.
