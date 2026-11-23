> Xe hiện hành: ../PBL6_Autonomous_Car/. Xem ../THAY_DOI_XE_MOI.md; giao thức giữ nguyên, RUN/CAP chỉ PWM90–100. Mô tả đường dẫn xe cũ bên dưới là lịch sử.

# Giao thức USB Serial Pi–ESP32 (115200)
Một owner Serial trên Pi, một parser ở ESP32. Camera Uno dùng cổng KHÁC.

| Dòng Pi gửi | Ý nghĩa |
|---|---|
| `PI 100 HELLO` | Một phiên sau khi reset ESP32; luôn giữ dừng |
| `PI 0 HB` | Heartbeat mỗi 200 ms khi vòng điều phối còn hoạt động |
| `PI 0 STATUS` | Hỏi trạng thái, không cho phép chạy |
| `PI 101 RUN 65` | Chạy line với trần PWM 65; chỉ nhận khi đang HOLD, QUIET |
| `PI 102 CAP 45` | Đổi trần PWM khi tiếp cận, vẫn bám line |
| `PI 103 HOLD` | Dừng/giữ, chờ encoder yên |

Các số 100–103 chỉ minh họa. Client sinh ID tăng; không tự copy ID để điều khiển.
`PI id OK tên_lệnh` xác nhận tiếp nhận; KHÔNG dùng OK HOLD làm xác nhận bánh dừng.
`PI id ERR lý_do` gây lỗi trên Pi.

Trạng thái: `PI 0 STATE ticket held quiet fault mode left_count right_count`.
- `ticket` phải khớp HOLD đang chờ trước khi phát DA_DUNG/DEN_TRAM/DEN_END.
- `quiet`: cả hai encoder không đổi >=200 ms (theo code gốc), không chứng minh hết rung.
- Quá 1500 ms encoder chưa yên: chốt lỗi.
- Không nhận HB >800 ms sau khi có phiên: HOLD + chốt lỗi. Kết nối lại không tự resume.
- Phiên mới trên cùng firmware đang chạy bị từ chối. Sau mất kết nối nghiêm trọng: kiểm tra, reset ESP32 và khởi động lại Pi tại START; không tự phát HELLO để xóa lỗi.
- ID cũ không được RUN/CAP. HOLD luôn có thể làm dừng nhưng không hạ ticket đã nhận.
- Bộ ghi Serial cũ và log vẫn được giữ; Pi chỉ đọc dòng bắt đầu `PI `.

`PI_CONTROL_ENABLED=1` mặc định trong `giao_tiep_pi.h`:
chặn lệnh tay cũ, khóa tại cửa xuất PWM, giữ chính sách bám line và bảo vệ cảm biến gốc;
gặp vật trước <=10 cm thì HOLD/lỗi thay vì thực hiện né tự động giữa luống.
Chỉ đặt 0 khi thử xe ĐỘC LẬP không kết nối pipeline camera. E-stop vẫn là phần cứng.

Trần PWM không phải vận tốc m/s. Phải đo tốc độ, quãng phanh, độ lặp lại dừng bằng tải thật.
