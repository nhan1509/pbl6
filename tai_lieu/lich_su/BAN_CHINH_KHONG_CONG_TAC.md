# Bản chính: Pi → Uno → Z + Pan/Tilt, không công tắc

Bản chính: nạp platformio.ini ở thư mục gốc (environment uno). Các thư mục thu_servo,
thu_stepper, dieu_khien_tay_cum chỉ là bản thử phụ; không nạp chúng khi chạy với Pi.

- 28BYJ-48 5V + ULN2003: IN1/2/3/4 = D4/D7/D11/D12. Pan D2, Tilt D3.
- A2/A3/A4 để trống. Firmware chính không đọc chúng, không có nút E-stop.
- Giữ Pan 30–150°, Tilt 60–120°. Không đổi sang 0–100°.
- Giữ STOP từ Pi, heartbeat và timeout; không tự chạy lại sau lỗi.

## Trước khi chạy thật

Đo BUOC_MM = số half-step đã phát / quãng trượt đo bằng mm, đo Z_MAX an toàn.
Điền hai số trong arduino/dieu_khien_he_thong/chan_va_gioi_han.h; chỉ sau khi đo mới
đổi DA_XAC_NHAN=true. Đồng bộ z_max_mm trong cau_hinh/camera.json. Chưa có số đo nên
bản giao vẫn giữ BUOC_MM=0, Z_MAX=0, DA_XAC_NHAN=false, không giả lập số đo 350 mm.
Firmware từ chối chuyển động khi các số này chưa hợp lệ. Kiểm tra thời gian chạy thực
với timeout Uno/Pi trước khi cho đi hết hành trình. Không chỉ bật cờ xác nhận để bỏ qua đo.

Nạp lại firmware chính và cập nhật cả raspberry_pi/ lẫn web/ từ gói này. Không trộn Pi cũ
với Uno mới. Cấu hình cổng Serial Uno/ESP32, server và camera thật; đặt model yolo26.onnx
vào mo_hinh/. Các cờ mô phỏng/xác nhận phần cứng giữ nguyên, chưa tự bật chạy thật.

## Xác nhận gốc bằng tay

1. Đặt cơ cấu Z tại mốc gốc đã đánh dấu bằng cách phù hợp với cơ cấu, không cưỡng bức motor đang giữ điện.
2. Khi xe dừng, trên web bấm “Xác nhận Z = 0 (đặt tay)” rồi xác nhận đã đặt đúng mốc.
3. Web vẫn dùng loại lệnh home để giữ tương thích tên API, nhưng thêm xac_nhan_dat_tay=true.
   Pi gọi CumCamera.home(True) và gửi id SET_ZERO. Uno chỉ đặt bộ đếm Z=0, không quay Z/servo.
4. Pi gửi id POSE z pan tilt để chuyển động, HB trong lúc chờ, STOP để dừng.
5. Mỗi lần Uno/Pi khởi động lại hoặc sau STOP/lỗi vị trí không còn bảo đảm, xác nhận gốc lại.
   Không bấm xác nhận gốc khi đang ở trên cao và chưa đưa về mốc thực.

Gói đã bỏ mọi lệnh tự HOME trong luồng quét; thiếu gốc thì báo lỗi, không tự đoán đáy.
Sau xác nhận gốc, chuyến tự động vẫn dùng tuyến START → 6 trạm → END như cũ.
Không có encoder Z/công tắc nên vị trí chỉ ước tính từ bước đã phát; trượt bước hoặc kẹt
không được đo trực tiếp. Cơ cấu tự giữ không có nghĩa phần mềm tự biết vị trí.

## Kiểm tra đã thực hiện

C++ host: SET_ZERO không chuyển động, A2/A3/A4 không ảnh hưởng, giới hạn POSE/góc,
STOP, heartbeat và thứ tự pha ULN2003. Python: xác nhận tay bắt buộc, không tự HOME,
quét mất gốc bị chặn, cùng các bài kiểm tra điều phối/HTTP mô phỏng hiện có.
Chưa Build AVR hoặc thử bản chính mới trên Uno/Pi thật. Không tuyên bố đã nghiệm thu phần cứng.
