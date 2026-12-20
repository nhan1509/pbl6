# Cấu trúc theo thiết kế nhóm

## Luồng hiện tại

Flutter → HTTP API FastAPI → Raspberry Pi → USB Serial → ESP32 / Uno.
CSI nhận mốc trạm; USB chụp lá, Pi chạy AI. Chu kỳ: START → xác nhận Z=0 →
nhận chuyến → WAIT_RUN → SEEK/LEAVE → APPROACH → WAIT_STOP → DEN_TRAM →
chụp phải/trái → trạm tiếp theo → END. App chỉ gửi ý định và quan sát phản hồi;
Pi vẫn kiểm tra tuyến, tư thế, encoder, camera và điều phối. PWM do firmware/Pi quyết định.
Các góc chụp vẫn lấy cấu hình Pi, không ghi đè bằng số trên slide.
VPS là nơi triển khai backend sau này; HTTP hiện chạy local, HTTPS khi đưa lên Internet.
MQTT trên sơ đồ tổng thể là phương án sau, chưa thay HTTP đã tích hợp.

## Bảng và dữ liệu cũ

| Bảng | Vai trò |
|---|---|
| users | username, mật khẩu băm, vai trò; trường email cũ đổi tên, giữ giá trị |
| vehicles / vehicle_users | xe, trạng thái cuối và quyền truy cập |
| missions | chuyến, người khởi tạo, tuyến trạm, trạng thái và thời gian |
| commands / command_results | ý định điều khiển và kết quả Pi trả về |
| cameras | nguồn hình theo xe |
| media_files | ảnh, storage_key, chuyến/trạm/bên, metadata nguyên gốc |
| ai_models | danh tính/phiên bản model khi Pi thực sự cung cấp |
| ai_inference_runs | camera/model/ảnh và thời gian suy luận |
| ai_detections | từng đối tượng: class_name, confidence, bounding_box XYXY pixel |

Giữ thêm devices, refresh_tokens, robot_status và alembic_version để vận hành xác thực,
phiên đăng nhập, trạng thái/preview và migration. Đây là các bảng kỹ thuật bổ trợ sơ đồ nhóm.
devices là danh tính Pi, cameras là nguồn ảnh, không thay thế nhau.

Migration đổi ai_detections cũ → media_files; robot_jobs → commands; image_name → storage_key;
users.email → username. ID ảnh, path, hash, quyền và khóa Pi giữ nguyên.
Các cột tóm tắt cũ được giữ trong media_files; payload/result cũ giữ trong commands để tương thích
API và bảo toàn dữ liệu. Bảng ai_detections mới có một hàng cho mỗi đối tượng.
Ảnh cũ chỉ có nhãn tóm tắt được chuyển thành một đối tượng không có bbox.
Nếu có metadata đầy đủ trong báo cáo Pi cũ, migration phục hồi các đối tượng/trạm/bên/chuyến.
Không suy đoán model, bbox, thời gian hoặc chuyến đã hoàn tất khi dữ liệu cũ không chứng minh.
UNKNOWN/IMPORTED/LEGACY mô tả dữ liệu chưa đủ bằng chứng.

Bản sao lưu trước migration: `D:\PBL6_app\build\pbl6-before-group.dump`.
Không chạy downgrade xóa các bảng mới: phục hồi backup vào DB riêng và đối chiếu khi cần quay lại.

## API tương thích

- Các endpoint /api/lenh, /api/nhan_lenh, /api/robot, /api/ket_qua và /api/live/* giữ nguyên.
- Bắt đầu chuyến yêu cầu trạng thái Pi mới, SAN_SANG, xe_san_sang, ESP32 held/quiet và gốc Z đã xác nhận.
  Không tự đổi cờ phần cứng/hiệu chỉnh. Chuyến liên kết với ID lệnh BAT_DAU_CHUYEN đúng như Pi đang dùng.
- home + xac_nhan_dat_tay:true là xác nhận mốc Z đặt tay (Pi gửi SET_ZERO tới Uno), không chạy homing tự động.
  DAT_Z_QUET + z chỉ đặt chiều cao quét lần tiếp theo theo logic Pi, không tự di chuyển trục.
- GET /api/v1/vehicles/{id}/missions đọc tối đa 100 chuyến gần nhất.
- GET /api/v1/vehicles/{id}/ai-detections vẫn trả danh sách ảnh và cursor; thêm bộ lọc
  mission_id, station_code, side. Chi tiết ảnh có objects[], mission_id, station_code, side,
  inference_ms và model (có thể null). objects gồm class_name, confidence, bounding_box.
- Body /api/ket_qua có thể thêm ma_chuyen. Kết quả nhận chuyến chỉ xác nhận lệnh;
  chỉ báo cáo ket_thuc_chuyen có mã chuyến khớp mới hoàn thành chuyến. Không đoán chuyến từ thời gian nhận.
- API đăng nhập cũ vẫn dùng khóa email để tương thích client; dữ liệu trả về có thêm username.

## Cập nhật nhỏ trên Pi

`tools/patch_pi_mission_reports.py` thêm ma_chuyen vào báo cáo điều phối, đặc biệt sự kiện END.
Script có kiểm tra đúng đoạn nguồn, sao lưu và kiểm tra cú pháp trước khi ghi; không mở phần cứng.
Nó chưa được chạy trên Pi. Khi SSH hoạt động lại, sao chép script sang máy Pi rồi thực hiện:

```bash
cd ~/PBL6_cap_nhat
python3 /duong/dan/patch_pi_mission_reports.py
```

Khi chương trình Pi đang dừng hãy cập nhật, rồi khởi động lại theo quy trình đã xác nhận phần cứng.
Nếu chưa cập nhật, các báo cáo thiếu mã chuyến vẫn lưu được nhưng không tự xác nhận kết thúc chuyến.
Việc này không sửa lỗi giao thức HOLD giữa Pi và ESP32; firmware ghép vẫn cần build/nạp/kiểm tra riêng.

## Kiểm thử

Backend pytest chạy PostgreSQL thật với rollback từng test. verify_group_migration phục hồi backup
vào database tạm, thêm fixture ảnh cũ chỉ ở DB tạm, chạy migration và đối chiếu mọi trường cũ,
chuyến/trạm/bên và hai bbox. Không tạo kết quả mô phỏng trong dữ liệu sử dụng.
Flutter kiểm tra luồng đăng nhập, trạng thái offline/online, xác nhận gửi lệnh và giao diện mẫu.
Kiểm thử trực tiếp trên xe vẫn cần làm sau khi ghép Pi và đúng firmware ESP32.
