# Kết nối Pi theo API của bản web

Backend giữ tên endpoint và các trường lệnh của nhánh `quynh/motor-goc-pi` đã khảo sát
(commit `8b947c0bfbfb0d8ca5804ae6ce673bad2b8aed76`). Không cần chạy thêm server SQLite cổng 8080.
Firmware xe chuẩn vẫn là `autonomous_car`. Chưa thử trên phần cứng.

## Chạy ngay khi chưa có Pi

Tại `D:\PBL6_app`, chạy `powershell.exe -NoProfile -File .\start-pbl6.ps1 -PrepareOnly`,
sau đó Run `lib/main.dart` trong Android Studio. App → chọn xe → Tổng quan / Chế độ tự hành.
Pi OFFLINE và không có camera/ảnh nhận diện là trạng thái đúng khi chưa nối thiết bị.
Lệnh chạy/tiếp tục bị chặn nếu chưa nhận trạng thái mới trong 5 giây.
Lệnh dừng vẫn nhận khi offline, nhưng chỉ là yêu cầu chờ gửi, hết hạn sau 30 giây.

## Khi có Pi trên cùng mạng LAN

1. Chạy `powershell.exe -NoProfile -File .\start-pbl6.ps1 -PrepareOnly -Lan`.
2. Xem IPv4 của adapter Wi-Fi laptop bằng `ipconfig`. Backend Pi dùng `http://IP_LAPTOP:8000`,
   không phải IP Pi, `127.0.0.1` hay `10.0.2.2`. Máy ảo Android vẫn dùng `http://10.0.2.2:8000`.
3. Cho phép TCP 8000 trên mạng Private của Windows nếu firewall chặn. Không mở PostgreSQL ra LAN.
4. Lấy `api_key` từ `backend/storage/pi-connection.json` (file bí mật, không đưa lên GitHub).
   Cấu hình URL/token của lớp `KetNoi` trên Pi bằng URL laptop và khóa này. Không dùng token chung
   `XE_TOKEN` của web cũ hoặc token đăng nhập người dùng để làm khóa Pi.
5. Kiểm tra Pi gửi `/api/robot`, rồi app chuyển ONLINE. Thử lệnh khi đã bố trí xe an toàn.

Các endpoint đều yêu cầu `Authorization: Bearer TOKEN`. Pi được suy ra xe từ khóa,
không cần đổi URL thêm vehicle_id. App/web dùng access_token và `?vehicle_id=UUID`.
Mỗi xe có dữ liệu riêng, VIEWER chỉ đọc, OWNER/OPERATOR/ADMIN được gửi lệnh.

## Hợp đồng HTTP

| Method/path | Bên gọi | Dữ liệu / phản hồi |
|---|---|---|
| POST `/api/lenh` | app/web | JSON gốc `{loai, ...tham_so}` → `{id}` |
| POST `/api/nhan_lenh` | Pi | `{}` → `null` hoặc `{id, lenh}` |
| POST `/api/robot` | Pi | JSON trạng thái của Pi → `{ok:true}` |
| GET `/api/trang_thai` | app/web | `{online, robot, jobs}`; payload/result là chuỗi JSON như web cũ |
| POST `/api/ket_qua` | Pi | `{id, ket_qua, loi}` → `{ok:true}` |
| POST `/api/live/xem` | app/web | `{}` → gia hạn yêu cầu xem 4 giây |
| POST `/api/live/yeu_cau` | Pi | `{}` → `{bat:bool}` |
| POST `/api/live/frame` | Pi | `{jpeg:BASE64}` → `{ok:true}` |
| GET `/api/live/frame` | app/web | JPEG mới; 503 nếu chưa có hoặc quá 3 giây |

Lệnh nhận theo danh sách web: `home`, `tu_the`, `chup`, `quet`, `DAT_Z_QUET`,
`TAM_DUNG`, `DUNG`, `HUY_VA_VE`, `BAT_DAU_CHUYEN`, `DI_DEN_TRAM`, `TIEP_TUC`.
Pi vẫn kiểm tra tham số, trạng thái cơ khí và tuyến trước khi chạy. App hiện đưa bốn lệnh
chuyến vào Tổng quan/Tự hành. Danh sách trạm chỉnh được, mặc định tram_01..tram_06 theo web mẫu;
phải đối chiếu cấu hình thực tế trước khi bắt đầu. DUNG dừng nhiệm vụ theo Pi, không tự quay về.
Điều khiển hướng/PAN/TILT và cài đặt còn tắt vì không có hợp đồng tương đương đã xác nhận.

Trạng thái lệnh: CHO → DANG_LAM → XONG/LOI. XONG chỉ có nghĩa Pi trả kết quả cho lệnh;
`chap_nhan_chuyen` không đồng nghĩa xe hoàn thành cả tuyến. Không nhận ACK thì giữ DANG_LAM,
không tự gửi lại lệnh di chuyển. Lệnh CHO quá 30 giây thành HET_HAN; dừng/hủy hủy các lệnh CHO cũ.
Việc hủy hàng đợi không tự dừng lệnh mà Pi đã nhận. Dừng qua mạng không thay nút dừng tại xe.

## Kết quả AI và camera

Pi giữ format ảnh gốc: `ket_qua.anh` có đúng một phần tử với `anh_id` bằng `id` UUID hex,
`time` Unix seconds, `anh_goc_base64`, `doi_tuong:[{nhan,tin_cay,...}]`, cùng metadata khác.
Backend chuyển ảnh vào lịch sử nhận diện hiện có. Bản tóm tắt dùng đối tượng có tin_cay cao nhất;
toàn bộ kết quả/metadata được giữ ở kết quả lệnh (không lưu trùng base64). Không có đối tượng,
lỗi AI hoặc mô phỏng được gắn nhãn rõ, không coi là lá khỏe. Retry cùng ID/dữ liệu không tạo ảnh trùng;
ID trùng với dữ liệu khác trả 409. API upload multipart `/api/v1/.../ai-detections` vẫn hoạt động.
Kết quả không có ảnh và không có lệnh tương ứng vẫn được nhận như bản web (ví dụ báo cáo lỗi
độc lập hoặc kết quả nằm trong outbox từ trước khi đổi server). Chúng được ghi là BAO_CAO_TU_PI,
không đưa vào hàng đợi chạy và không coi là bằng chứng thực hiện một lệnh của app.
App đọc ảnh nhận diện qua image_url có bảo vệ của API v1; không dùng đường `/api/anh` của web SQLite.

Preview đúng cách của web: ảnh JPEG tối đa 640×480 / 300 KB, Pi phát khi có người xem,
chu kỳ mục tiêu 200 ms (~5 FPS tối đa). App đọc tuần tự, dừng polling khi ra màn camera hoặc app vào nền,
có toàn màn hình, bỏ ảnh khi mất kết nối. Đây không phải WebRTC/RTSP và chưa xác nhận camera nào
đang cấp preview trên Pi; cần kiểm tra có đúng webcam hành trình trước buổi demo.

## Điểm cần phối hợp phần cứng

Adapter Pi của nhánh web dùng HELLO/RUN/HOLD/heartbeat, còn firmware autonomous_car được khảo sát
dùng A/S/F/B/L/R. Không cắm rồi mặc định hai giao thức tương thích. Cần bạn làm xe ghép adapter
hoặc thống nhất firmware tích hợp trước khi thử chuyển động. Không ánh xạ TIEP_TUC sang A vì A reset
tiến trình tự hành. Phần app/backend không tự nạp hoặc sửa firmware của bạn làm xe.

Mặc định chỉ dùng local/LAN. Khi triển khai VPS cần HTTPS, cấu hình host và quản lý khóa riêng.
