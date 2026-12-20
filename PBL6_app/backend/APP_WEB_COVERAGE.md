# Giám sát và thao tác từ bản web

## Những thao tác đã đưa lên Flutter

| Thao tác web | Flutter / API |
|---|---|
| Trạng thái, nhiệm vụ, kết quả gần đây | Tổng quan / Điều khiển / Camera; GET /api/trang_thai |
| Bắt đầu, tạm dừng, tiếp tục, dừng | Điều khiển; POST /api/lenh |
| Xác nhận gốc Z đặt tay | Điều khiển và Camera; loai=home, xac_nhan_dat_tay=true |
| Đặt Z cho lần quét sau | Điều khiển; loai=DAT_Z_QUET, z |
| Đặt tư thế Z/Pan/Tilt | Camera; loai=tu_the, z, pan, tilt |
| Chụp một góc | Camera; loai=chup, giữ tư thế hiện tại như tác vụ Pi |
| Quét phải/trái | Camera; loai=quet, z; góc và tư thế nghỉ do Pi cấu hình |
| Bật/tắt xem trực tiếp | Camera; /api/live/xem, /api/live/frame; tắt không gửi yêu cầu xem tiếp |
| Ảnh, bbox, nhãn, confidence | Lịch sử / chi tiết; có tùy chọn chỉ hiện đối tượng bệnh |
| Đến trạm riêng / Hủy và về | Hiển thị chưa hỗ trợ, nút tắt vì adapter xe thật chưa có luồng này |

Không sao chép trang HTML hoặc trường XE_TOKEN của web vào app. App dùng đăng nhập hiện tại;
Pi tiếp tục dùng khóa thiết bị. Ảnh dùng API bảo vệ của app thay /api/anh trên server SQLite cũ.
Mọi lệnh chờ kết quả thật: gửi thành công chỉ là backend nhận yêu cầu, không đồng nghĩa xe đã chạy
hoặc servo đã tới góc. Ô tư thế là giá trị mục tiêu do người vận hành nhập, không là số đo.
Pan/Tilt và Z quét vẫn được Pi kiểm tra theo giới hạn cấu hình; không đổi firmware/PWM/góc quét.

## Trạng thái cảm biến hiện có

Giám sát đọc nguyên trạng esp32.l / r (số xung), held, quiet, fault và mode từ payload Pi.
Không quy đổi số xung thành RPM. Nếu không có esp32 thì mọi trường này là “Chưa được cung cấp”.
Số 0 và false có mặt trong bản tin được giữ, không coi là thiếu dữ liệu.
Trạng thái offline/lỗi hoặc bản tin cũ được đánh dấu trên màn; thời gian nhận trạng thái
không được coi là thời gian đo của từng cảm biến.

Sonar, từng mắt line, PWM, RPM và phản hồi vị trí camera hiện chưa nằm trong STATE của giao thức Pi
đã khảo sát. Các trường đó hiện rõ thiếu dữ liệu, không dùng giá trị thiết kế hoặc tính từ lệnh gửi.

## Mở rộng telemetry tùy chọn (chưa triển khai trên Pi/ESP32)

Backend /api/robot đã giữ nguyên JSON, app đọc thêm khi Pi thật sự cung cấp các trường sau
trong payload. Đây là hợp đồng mở rộng, không phải dữ liệu đã có trên xe:

- sensors.sonar.front_cm / left_cm / right_cm: số đo cm; lỗi/không có echo phải là null, không đổi thành 0.
- sensors.line.values: danh sách tín hiệu từng mắt, không mặc định số mắt.
- sensors.motor.left_pwm / right_pwm: PWM thực do firmware báo.
- sensors.encoder.left_rpm / right_rpm: RPM thực có phép đo thời gian phù hợp.
- sensors.camera_feedback.z_mm / pan_deg / tilt_deg: phản hồi đo thực tế nếu phần cứng có hỗ trợ;
  không gửi setpoint giả làm feedback.

Thiếu trường hoặc null luôn hiện “Chưa được cung cấp”. Không cần tạo API mẫu để lấp màn hình.
Muốn có số liệu sonar/line thật cần bổ sung telemetry ở ESP32 và parser Pi; chưa nằm trong lần sửa app này.

## Kiểm tra

Widget test kiểm tra missing khác 0/false, chỉ hiện dữ liệu tùy chọn đã có, payload đặt tư thế/chụp/quét,
không gửi trước xác nhận và ngừng gọi preview sau Tắt xem. Tất cả fixture nằm trong test, không gửi lên
backend sử dụng và không tạo số liệu/ảnh mô phỏng trên xe.
