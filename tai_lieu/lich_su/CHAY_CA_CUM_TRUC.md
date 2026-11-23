# Điều khiển trực tiếp Z + Pan + Tilt trên Uno

Mở **arduino/dieu_khien_tay_cum** bằng VS Code → Build → Upload → Monitor (115200).
Không cần chạy Pi/server/web, không cần biết bước/mm. Bản này điều khiển phần cứng thật bằng tay,
không tự chạy lúc boot và không chạy chu trình tự động. Nạp bản này thay firmware trước trên Uno.

| Gõ rồi Enter | Tác dụng |
|---|---|
| PING | PONG DIEU_KHIEN_TAY_CUM |
| PAN 90 | Đặt Pan về góc lệnh 90° |
| TILT 90 | Đặt Tilt về góc lệnh 90° |
| LEN 100 | Z đi lên 100 half-step |
| XUONG 100 | Z đi xuống 100 half-step |
| DUNG | Dừng bước Z và dừng cập nhật đích servo, giữ pha cuối; không cắt điện |
| TRANG_THAI | In góc lệnh, bước Z còn lại; chế độ kiểm tra trục không công tắc |

100 half-step **không phải 100 mm**. Mỗi lệnh Z tối đa 1000 half-step, tốc độ danh nghĩa
200 half-step/giây; chỉ gửi đoạn mới khi thấy Z_XONG_DOAN. PAN/TILT có thể nhận lệnh trong lúc Z chạy.
Không tự chạy hết hành trình 35 cm khi chưa đo. Nếu cần chuyển động theo mm hoặc tự động từ Pi,
dùng firmware chính sau khi đã điền bước/mm/hành trình và đồng bộ timeout.

Đấu dây giữ nguyên: Pan D2, Tilt D3; ULN2003 IN1..4 = D4/D7/D11/D12.
Bản kiểm tra trục này KHÔNG dùng công tắc hành trình; A2/A3/A4 để trống, không cần nối tắt.
Không homing và không tự nhận biết đầu/cuối hành trình; đặt cụm ở xa hai đầu, chạy đoạn ngắn
và tự quan sát. DUNG ngừng cấp bước; ngắt nguồn motor nếu kẹt. LEN/XUONG là tên chiều dự kiến,
cần đối chiếu chiều thực tế; nếu ngược thì đổi DAO_CHIEU_Z trong chan_va_gioi_han.h.
Không dùng bản này để tự chạy hết hành trình. Firmware chính nhận lệnh Pi giữ nguyên.

Góc hiện lấy từ chan_va_gioi_han.h: Pan 30–150°, Tilt 60–120°, chưa phải biên cơ khí đã đo.
Không tự attach servo lúc boot; lần nhận góc đầu có thể quay ngay đến góc đó. Lắp giá/tải sau khi đã căn tâm.
Nếu Tilt vẫn kẹt/lách tách liên tục, ngắt nguồn và giải quyết kẹt/nguồn/servo trước khi chạy tiếp.
Mức độ an toàn cơ khí không được xác nhận chỉ bằng phản hồi Serial.

Đã kiểm tra logic bằng C++ host; chưa Build AVR hoặc thử phần cứng chương trình mới này.
Chạy tay dùng lệnh DUNG hoặc ngắt đúng nguồn motor khi cần; không có heartbeat Pi trong bản này.
Nếu laptop mất kết nối giữa lệnh Z, đoạn đang chạy có thể hoàn thành (tối đa khoảng 5 giây danh nghĩa).
