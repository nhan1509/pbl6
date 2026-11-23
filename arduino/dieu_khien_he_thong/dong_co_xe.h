#pragma once
// BẠN KIA triển khai trong dong_co_xe.cpp. Chưa include/gọi các hàm này trong bản bench.
// Dùng chân PWM/Timer đã thống nhất; không dùng Timer1 PWM D9/D10 với Servo.
void xeKhoiTao(); // Khởi tạo chân, bánh mặc định dừng.
void xeCapNhat(); // Cập nhật không blocking, kiểm tra watchdog và khóa camera.
void xeDatPWM(int trai, int phai); // PWM có dấu; kiểm tra phạm vi và khóa chuyển động.
void xeDung(); // Dừng theo cơ chế driver đã thử; không chỉ ACK là đứng yên vật lý.
void xeKhoaChuyenDong(bool khoa); // Khi true: từ chối PWM khác 0.
