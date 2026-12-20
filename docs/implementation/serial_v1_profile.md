# Quy ước Serial V1 cho mã nền tảng

Quy ước này dùng để triển khai codec và mock tại giai đoạn 3. [Baseline Serial](../serial_protocol.md) và các contract YAML tiếp tục là tài liệu thiết kế. Các chi tiết cần chốt trước khi tích hợp MCU được ghi trong [báo cáo](phase_03_report.md).

## Frame và giới hạn

- USB Serial 115200 8N1. ASCII, kết thúc đúng một LF. Tối đa 192 byte tính cả LF.
- Thứ tự `V1|SESSION|ID|KIND|NAME|PAYLOAD|CRC16`. SESSION gồm 16 ký tự hex và được so sánh đúng chuỗi. ID là uint32 thập phân tối đa 10 chữ số. NAME bắt đầu bằng chữ hoa ASCII, các ký tự tiếp theo có thể là chữ hoa, số hoặc dấu gạch dưới.
- Payload trống hoặc danh sách `key=value` phân cách bằng dấu phẩy. Key bắt đầu bằng chữ hoặc dấu gạch dưới, phần còn lại có thể thêm chữ số. Value dài ít nhất một ký tự thuộc tập chữ ASCII, chữ số, gạch dưới, chấm và gạch ngang. Key trùng và dấu phẩy cuối bị loại. Codec kiểm tra cú pháp. Kiểu dữ liệu và miền giá trị thuộc từng lệnh.
- CRC-16/CCITT-FALSE, poly `0x1021`, init `0xFFFF`, xorout `0x0000`, không phản chiếu bit. Tính trên phần trước dấu `|` cuối cùng. Mã hóa thành bốn số hex viết hoa. `123456789` cho `29B1`. HELLO mẫu là `V1|0123456789abcdef|1|CMD|HELLO||7F54` theo sau bởi LF.
- Giữ frame dở trong bộ đệm đến LF. Frame sai CRC/cấu trúc bị bỏ. Frame quá dài bị bỏ tới LF. Timeout giao dịch do tầng lệnh xử lý bằng đồng hồ monotonic. Log console tách khỏi UART giao thức.

## Phiên, xác nhận và thời hạn

- Pi tạo SESSION mới cho từng cổng, bắt đầu bằng `CMD|HELLO`. MCU chỉ chấp nhận phiên mới khi dừng. Phiên mới hủy permit, cache cũ và quyền chuyển động. Kết nối lại luôn cần kiểm tra checkpoint trước khi cân nhắc resume. Phiên cũ và ID cũ bị từ chối. Không wrap ID. Mock lưu tập phiên đã nghỉ trong RAM host để kiểm tra replay trong cùng lần chạy.
- KIND thuộc CMD, ACK, DONE, ERR hoặc EVENT. Ở mock, ACK/DONE/ERR phản chiếu SESSION, ID và NAME của lệnh, kèm `command_id`. HELLO DONE thêm `boot_id`. ACK đánh dấu tiếp nhận. DONE xác nhận hoàn tất theo từng lệnh. ERR là kết quả lỗi, gồm `code`. Quy ước NAME và các field bổ sung này cần thống nhất trước khi firmware phát frame.
- Chờ ACK 300 ms, thử lại tối đa hai lần với cùng toàn bộ frame. Chờ DONE theo loại và hành trình. Mock dùng thêm 300 ms cho HELLO DONE. Khi timeout DONE của lệnh nghiệp vụ, thiết kế yêu cầu STOP và khóa lỗi, không tự gửi MOVE mới. Một lệnh nghiệp vụ đang chạy trên mỗi MCU, heartbeat và STOP/E_STOP được ưu tiên riêng.
- Lệnh trùng trong tám bản ghi gần nhất trả lại phản hồi đã lưu. Lệnh cùng ID và khác nội dung bị từ chối. High-water mark giữ chống lặp cho ID đã rời cache. Các lệnh điều khiển có tham số cần được giới hạn theo schema để lưu được tham số đã chuẩn hóa trên Uno.
- EVENT có ID riêng trong phiên. Pi lưu bền vững và dedup trước khi gửi `CMD|EVENT_ACK|event_id=...`. MCU giữ và gửi lại sự kiện nghiệp vụ chưa ACK. MCU giữ xe ở trạm tới khi ACK sự kiện và điều kiện RESUME đều hợp lệ. Mock mô phỏng gửi lại theo lệnh gọi test, với hàng đợi trong bộ nhớ.
- Heartbeat mỗi 500 ms. Watchdog MCU dự kiến 1500 ms. Heartbeat gia hạn permit còn hợp lệ. Khi lease hết hạn hoặc mất điều kiện an toàn, chuyển động phải bị khóa. Manual lease mặc định 300 ms và refresh 100 ms. Các timer an toàn và liên động này thuộc tích hợp giai đoạn 4, chưa chạy trên firmware.

## RAM Uno

Codec C++ dùng bộ đệm 192 byte, trả kết quả bằng cờ và dùng span trỏ vào dữ liệu để xác thực. Không dùng heap hay Arduino String. Khi triển khai có trạng thái, dùng giá trị số hoặc enum có kích thước cố định cho cache tám kết quả và một trạng thái sự kiện cần giữ. Tránh nhân tám buffer 192 byte. Đo lại stack high-water và RAM dư cùng UART, scheduler và logic PTZ trước khi chốt kích thước cache hoặc chính sách hàng đợi.
