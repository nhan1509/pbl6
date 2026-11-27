# Serial hiện tại

Cập nhật 5 kênh: snapshot D hiển thị `LINE L5=abcde`, các log CONTROL/ENCODER
hiển thị `LINE L5: abcde`, thứ tự ngoài trái, trong trái, giữa, trong phải,
ngoài phải. Bit 1 là line đen theo BLACK_LEVEL; ví dụ `00100` là mắt giữa.
RobotSnapshot.line có đủ 5 trường. Các frame `PI ...` giữ nguyên định dạng.

115200 baud; trim và đổi lệnh thành chữ hoa. Parser tối đa 16 byte/tick,
buffer 32 byte (31 ký tự nội dung). CR/LF hoặc 20 ms không có byte mới kết
thúc lệnh. Quá dài xuất COMMAND_TOO_LONG; lệnh khác xuất UNKNOWN COMMAND.

| Lệnh | Hành vi |
| --- | --- |
| A | Dừng trước; từ chối khi ABORTED; nếu được phép khởi tạo line/phase và FOLLOW_LINE, policy sonar tiếp tục trong control |
| S / M | MANUAL và dừng motor |
| F / B | MANUAL, tiến / lùi theo baseSpeed |
| L / R | MANUAL, xoay trái / phải tại chỗ |
| D | Snapshot line, sonar, mode/action, encoder và né; tối đa một lần/250 ms |
| E | Xung, quãng đường, phase và monitor encoder |
| Z | Chỉ MANUAL với PWM hai bánh bằng 0; xóa counts, reset phase/monitor |
| 0–255 | Đổi baseSpeed, mặc định 90; 1–89 được nâng lên 90, 0 giữ nguyên; không tự phát lệnh motor |

Gửi từng lệnh riêng, ví dụ `S\n`, `D\n`, `A\n`. Sau ABORTED đọc lý do,
kiểm tra xe rồi S, A. Manual drive giữ chính sách trực tiếp của bản gốc,
kể cả khả năng F/B/L/R chuyển sang MANUAL; không thêm guard AUTO vào manual.

## Định dạng log

```text
--------------------------------------------------
[STATE CHANGE]
FROM: MANUAL
TO: FOLLOW_LINE
REASON: AUTO_COMMAND
--------------------------------------------------
```

Nội dung và framing log giữ nguyên. Logger hỗ trợ DEBUG/INFO/WARN/ERROR,
mặc định DEBUG; không thêm prefix mức log hoặc lệnh Serial mới. TX buffer
vẫn 4096 byte, rate limit/control/monitor giữ nguyên. Chưa đo latency trên bo.

Sonar phân biệt VALID/NO_ECHO/FAULT/UNINITIALIZED và NEAR/CLEAR/UNKNOWN.
RAW/MED/EMA/LAST/HELD không phải các phép đo độc lập; HELD chỉ để quan sát.
Đọc REASON, AGE, FAULT_LATCH, FAILED_STATE khi chẩn đoán. NaN không phải
0 cm hoặc clearance đã xác nhận.

Telemetry::snapshot() là API dữ liệu nội bộ fixed-size, không tự phát thêm
byte Serial. CommandActions là điểm mở rộng transport sau này; hiện chưa
có MQTT/Wi-Fi/UART thứ hai hoặc kết nối Raspberry Pi.
