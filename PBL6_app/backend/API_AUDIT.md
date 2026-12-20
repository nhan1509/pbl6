# Kết quả đối chiếu API và chức năng

Nguồn GitHub đã tải và kiểm tra: `nhan1509/pbl6`, nhánh `quynh/motor-goc-pi`,
commit `331fcb79edd50052a948f7a5562537b26ba370ef`.
Nhánh firmware `autonomous_car` hiện ở `f60f2e5c7d4a452eb213bc24adab47a0a65a4eff`.
Các file server/Pi/web được đối chiếu không thay đổi so với bản tham chiếu cũ `8b947c0…`.
Snapshot cùng SHA256 nằm ở build/api-audit-reference/reference.json.

## API từ repo

| Method/path | Kết quả đối chiếu |
|---|---|
| POST /api/lenh | Giữ đủ 11 tên lệnh; payload chuyển nguyên trạng tới Pi |
| POST /api/nhan_lenh | Giữ `{id,lenh}` hoặc null; chuyển CHO → DANG_LAM |
| POST /api/robot | Giữ JSON Pi gửi, không tạo số đo thiếu |
| GET /api/trang_thai | Giữ robot.payload/updated, jobs, payload/result dạng JSON string; thêm online |
| POST /api/ket_qua | Nhận kết quả lệnh, báo cáo độc lập và ảnh theo định dạng outbox Pi |
| POST /api/live/xem | Yêu cầu xem có hiệu lực 4 giây như web |
| POST /api/live/yeu_cau | Trả `{bat:bool}` cho Pi |
| POST /api/live/frame | Nhận JPEG base64 ≤300 KB, ≤640×480 |
| GET /api/live/frame | JPEG có no-store; quá 3 giây trả 503 |
| GET /api/anh/{name} | Không sao chép; Flutter dùng image_url có bảo vệ của API v1 |
| GET / và /lenh_chuyen.js | Không sao chép trang web; Flutter là giao diện thay thế |

11 tên lệnh: home, tu_the, chup, quet, DAT_Z_QUET, TAM_DUNG, DUNG,
HUY_VA_VE, BAT_DAU_CHUYEN, DI_DEN_TRAM, TIEP_TUC.
Adapter xe thật trong repo vẫn không hỗ trợ đường quay về hoặc nhảy trạm; hai nút tương ứng
trên app được ghi rõ chưa hỗ trợ. Việc backend chấp nhận tên lệnh không chứng minh xe thực hiện được.
Chụp một góc giữ tư thế hiện tại; quét hai bên sử dụng góc cấu hình trên Pi.

## Khác biệt chủ động với server web

- FastAPI/PostgreSQL thay server SQLite; người dùng dùng access_token, Pi dùng khóa thiết bị riêng.
  App cần vehicle_id; Pi được suy ra xe từ khóa. Các quyền xe được kiểm tra ở backend.
- API đăng nhập, quản lý xe/quyền, lịch sử chuyến, ảnh và đối tượng AI của API v1 do dự án app bổ sung.
- Chặn lệnh di chuyển khi Pi offline, kiểm tra sẵn sàng/HOLD/QUIET/gốc Z khi bắt đầu.
  Hàng đợi tối đa 20 lệnh thường, thay vì kiểm tra `>20` ở web; hết hạn CHO sau 30 giây.
- ID trùng với dữ liệu khác bị từ chối 409; không âm thầm ghi đè. Metadata và bbox được kiểm tra.
- Upload ảnh API app nhận JPEG/PNG tới 8 MiB; web cũ giới hạn ảnh 6 MB. Preview chỉ JPEG như Pi phát.
- Lỗi trả message/error_code/request_id thay trường loi của server web.
  Flutter đã dùng định dạng mới; script web cũ không được coi là client thay thế trực tiếp.
- Bổ sung mã chuyến trong báo cáo END cần script cập nhật Pi đã cung cấp ở GROUP_ARCHITECTURE.md.
  Báo cáo thiếu mã vẫn lưu nhưng không suy đoán chuyến đã hoàn tất.

## Các kiểm tra đã thực hiện

- 26 test backend/PostgreSQL: xác thực/refresh/logout, quyền xe và khóa thiết bị, 11 loại lệnh,
  lấy lệnh/ACK/hết hạn/dừng ưu tiên, điều kiện khởi hành, trạng thái/cảm biến nguyên trạng,
  camera/TTL, upload ảnh/riêng tư/phân trang/retry, đa đối tượng/bbox và kết thúc chuyến.
- Dùng đúng lớp HangDoiKetQua từ repo gửi ảnh tới API test: mất ACK sau khi lưu,
  gửi lại thành công, không trùng ảnh, chỉ xóa file tạm sau ACK.
- Client Dart gọi HTTP/backend/PostgreSQL thật bằng tài khoản, xe và ảnh kiểm thử tách biệt rồi dọn dữ liệu.
- Flutter: đăng nhập/lỗi phiên, chuyển tab offline/chờ dữ liệu/một hoặc nhiều xe, giám sát missing khác 0/false,
  xác nhận lệnh, đặt tư thế/chụp/quét, bật/tắt preview/toàn màn hình,
  lịch sử chuyến → ảnh theo trạm → chi tiết/bộ lọc bệnh, và các màn thiết kế dùng trong test.
- Phát hiện và sửa lỗi Material/ListTile trong màn chi tiết ảnh. Không đổi kiểu hiển thị CSDL hoặc firmware.
- Analyzer, Alembic check và build APK debug được chạy. Fixture chỉ dùng trong test/transaction rollback,
  không giả làm số liệu xe và không gửi lệnh di chuyển tới Pi vật lý.

## Chưa thể xác nhận bằng phần mềm

Xe đang offline nên chưa kiểm chứng chuyển động, góc servo/trục Z, chụp/AI trên thiết bị hoặc camera live
thực tế trong phiên audit này. Các kiểm thử truyền lệnh không thay thế kiểm thử phần cứng.
Lỗi HOLD cần firmware ESP32 phù hợp giao thức Pi; bản ghép trước chưa được xác nhận nạp.
Sonar, từng mắt line, PWM/RPM và phản hồi vị trí camera chưa có trong STATE đang dùng;
app ghi rõ thiếu dữ liệu. Không khẳng định có telemetry này chỉ vì màn hình đã được bổ sung.
