> Bản chính hiện tại không dùng A2/A3/A4 và không tự HOME. Xem [BAN_CHINH_KHONG_CONG_TAC.md](BAN_CHINH_KHONG_CONG_TAC.md); mô tả limit/homing bên dưới thuộc bản cũ hoặc bản thử phụ.

# Cấu hình hiện tại: không dùng E-stop

Theo yêu cầu người dùng: bỏ nút E-stop và đầu vào A4 khỏi firmware chính Uno và chương trình hiệu chuẩn Z.
A4 để trống, không nối tắt về GND và không cấp 5V/12V vào chân này.
Hai limit A2/A3, lệnh STOP, heartbeat timeout và timeout chuyển động vẫn hoạt động.
Bài hiệu chuẩn vẫn cần hai limit, nhưng không bị chặn bởi A4 chưa đấu.

Khi cần cắt điện, ngắt đúng nguồn đang cấp cho ULN2003/servo. Nút trên pin dự phòng
có thể chỉ hiển thị dung lượng: kiểm tra nguồn thực sự đã tắt. USB laptop vẫn có thể cấp điện cho Uno.
Cắt nguồn Pi đột ngột có thể làm mất dữ liệu; tắt hệ điều hành trước khi ngắt nguồn khi vận hành bình thường.

Motor không còn lực giữ do cấp điện khi mất điện, nhưng cơ cấu cơ khí vẫn có thể tự giữ tải.
Không kết luận trục này sẽ tụt; khả năng giữ tải được xác nhận bằng thử thực tế trên cơ cấu của người dùng.

Sau cập nhật, mở lại project cần dùng và Upload lại. Bản đang nằm trong Uno không tự thay theo file ZIP.
Bản thu_servo không thay đổi. Bản chính vẫn chờ bước/mm, hành trình và giới hạn cơ khí thực đo.
