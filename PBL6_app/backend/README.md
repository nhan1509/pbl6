# Backend PBL6

Backend FastAPI và PostgreSQL nhận ảnh cùng kết quả bệnh từ Raspberry Pi,
lưu lịch sử và cung cấp API cho app Flutter. AI chạy trên Pi.
Đây là hợp đồng API v1 mới xây dựng theo DOCX để nhóm Pi tích hợp.
Firmware và Pi thực tế chưa được kiểm thử với backend này.

## Chạy cục bộ trên Windows

Cách nhanh là chạy start-pbl6.cmd từ thư mục dự án để mở cả backend và app.
Nếu chỉ phát triển backend, dùng các lệnh thủ công dưới đây.

```powershell
cd D:\PBL6_app\backend
uv venv --python 3.12 .venv
uv pip install --python .venv/Scripts/python.exe -r requirements.lock
.\.venv\Scripts\python.exe init_local.py
docker compose up -d postgres
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\python.exe -m app.manage bootstrap-admin
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
```

Môi trường và tài khoản local đã được tạo khi phát triển. Lệnh init chạy lại
sẽ giữ nguyên file .env. Email và mật khẩu quản trị nằm tại ADMIN_EMAIL và
ADMIN_PASSWORD trong .env, file được Git bỏ qua.

- Swagger UI tại http://127.0.0.1:8000/docs.
- OpenAPI tại http://127.0.0.1:8000/openapi.json.
- Healthcheck tại http://127.0.0.1:8000/health.
- PostgreSQL Docker dùng cổng 15432 trên localhost.
- Máy ảo Android truy cập máy tính bằng http://10.0.2.2:8000.
- Flutter đã kết nối API đăng nhập, xe và lịch sử nhận diện. Có thể xem thiết kế demo riêng từ trang đăng nhập.

Có thể chạy cả API và PostgreSQL bằng `docker compose up -d --build`.
Khi chạy theo cách này, tạo quản trị bằng
`docker compose exec api python -m app.manage bootstrap-admin`.
Tắt API chạy trực tiếp trước để tránh trùng cổng 8000.
Ảnh của bản Docker được lưu trong volume media_data, bản chạy Python lưu trong storage.
Các volume giữ dữ liệu khi container dừng.

Script start-pbl6 tạo xe cấu hình đầu tiên và cấp khóa riêng cho Pi khi chưa có,
lưu tại storage/pi-connection.json. Chỉ bàn giao file này cho người phụ trách Pi,
điền backend_url theo mạng hoặc VPS thực tế. File .env dành cho người quản trị backend.

## Đăng nhập và quản lý xe

POST /api/v1/auth/login nhận JSON email và password, trả access_token,
refresh_token, token_type và expires_in. Trong Swagger, gọi login rồi bấm
Authorize và nhập access_token. Thời hạn access token mặc định 15 phút,
refresh token 7 ngày. Refresh tạo token mới và vô hiệu hóa phiên cũ.
Logout thu hồi toàn bộ phiên của tài khoản.

Quản trị có thể tạo xe bằng POST /api/v1/vehicles với JSON gồm code và name,
sau đó tạo khóa Pi bằng POST /api/v1/vehicles/{id}/devices với JSON name.
api_key chỉ trả lúc tạo, database lưu hash của khóa.
DELETE /api/v1/devices/{id} thu hồi khóa, giữ lịch sử.

Tạo người dùng bằng `python -m app.manage create-user --email EMAIL --role VIEWER`.
Lệnh hỏi mật khẩu trực tiếp, tối thiểu 12 ký tự.
Quản trị cấp quyền xe qua PUT /api/v1/vehicles/{id}/users với user_id và
permission OWNER, OPERATOR hoặc VIEWER. Người dùng chỉ đọc xe được cấp quyền,
quản trị đọc được toàn bộ xe. Bản v1 chưa có API tự đăng ký tài khoản.
Danh sách xe hỗ trợ limit từ 1 đến 100 và offset.

## Raspberry Pi gửi kết quả AI

POST /api/v1/vehicles/{vehicle_id}/ai-detections dùng multipart/form-data.
Header Authorization chứa Bearer và api_key đã cấp riêng cho Pi.
Khóa Pi chỉ ghi kết quả cho xe được gắn với thiết bị.

Hai field cần gửi là image và metadata. image là file JPEG hoặc PNG, tối đa
8 MiB, tối đa 20 triệu pixel. metadata là chuỗi JSON theo cấu trúc sau.

```json
{
  "message_id": "c084da93-944d-4f14-9498-d83a084da276",
  "disease_name": "Tên bệnh từ AI trên Pi",
  "confidence": 0.95,
  "captured_at": "2026-11-23T08:00:00Z"
}
```

Đây là dữ liệu minh họa cách gửi. Confidence là số từ 0 đến 1, có thể bỏ qua
hoặc gửi null nếu AI chưa cung cấp. captured_at là thời điểm chụp có múi giờ,
được chuẩn hóa UTC. Server tự ghi received_at khi nhận.

Pi cần lưu message_id UUID cho mỗi kết quả trong hàng đợi, gửi lại cùng ID,
metadata và ảnh nếu mất mạng. Gửi lại cùng dữ liệu trả cùng ID kết quả,
gửi cùng message_id với nội dung khác trả 409 MESSAGE_CONFLICT.
Sắp xếp lịch sử theo received_at và ID để tránh phụ thuộc đồng hồ Pi.
Ảnh ghi vào file tên ngẫu nhiên, database lưu metadata và đường dẫn.
File .tmp hoặc file mồ côi có thể còn nếu tiến trình dừng đột ngột giữa ghi file và commit,
cần đối chiếu database trước khi dọn storage. Chưa có chính sách retention tự động.

Có script ví dụ `examples/send_detection.py` dùng httpx, nhận đường dẫn ảnh,
tên bệnh và thời gian từ chương trình AI hiện có.
Đặt PBL6_DEVICE_KEY trong môi trường của Pi, rồi gọi script với --url,
--vehicle-id, --message-id, --image, --disease và --captured-at.
Thêm --confidence khi có giá trị.
Server local mặc định chỉ lắng nghe localhost. Khi thử Pi trong LAN,
người quản trị cần chọn địa chỉ bind và cấu hình firewall theo mạng thực tế.

## App đọc lịch sử

- GET /api/v1/vehicles/{id}/ai-detections trả items và next_cursor.
- GET /api/v1/vehicles/{id}/ai-detections/{detection_id} trả chi tiết.
- GET /api/v1/vehicles/{id}/ai-detections/{detection_id}/image trả ảnh gốc.

Danh sách mặc định 20 bản ghi, giới hạn tối đa 100. Gửi next_cursor của
trang trước vào query cursor để đọc tiếp. image_url trong kết quả là đường
dẫn tương đối. App ghép với base URL, gửi Bearer access_token cả khi tải ảnh.
Ảnh có kiểm tra quyền và không được phục vụ công khai.
Mỗi lỗi có error_code, message và request_id.

## Kiểm thử và giới hạn hiện tại

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\alembic.exe check
```

Kiểm thử dùng PostgreSQL thật, mỗi test có transaction riêng và rollback khi kết thúc.
Ảnh kiểm thử được tạo trong thư mục tạm. Các test bao phủ đăng nhập, refresh,
thu hồi phiên, phân quyền xe, khóa Pi bị thu hồi, gửi trùng, xung đột bản tin,
phân trang, ảnh riêng tư, ảnh lỗi/quá lớn và metadata không hợp lệ.

Kiểm thử tích hợp client Dart với HTTP và database thật bằng lệnh
`python -m tests.run_app_integration` từ thư mục backend khi API đang chạy.
Lệnh tạo tài khoản, xe và ảnh kiểm thử riêng, chạy test/live_backend_test.dart,
sau đó dọn đúng các bản ghi và ảnh kiểm thử. Cấu hình tạm nằm trong thư mục build được Git bỏ qua.
Mật khẩu và token của app chỉ tồn tại trong bộ nhớ, chưa lưu phiên qua lần mở app.
Trong bản APK release, client yêu cầu API_BASE_URL dùng HTTPS.

Đã có API HTTP nhiệm vụ, trạng thái, nhận kết quả và camera JPEG theo bản web.
Xem [PI_INTEGRATION.md](PI_INTEGRATION.md) để cấu hình và biết các giới hạn khi ghép firmware.
Chưa có MQTT/WebSocket, điều khiển hướng hoặc PAN/TILT trực tiếp.
VPS sẽ cần HTTPS, quản lý secret, giới hạn tốc độ đăng nhập/upload,
backup database và ảnh trước khi mở dịch vụ trên Internet.

Tài liệu nền tảng được tham khảo gồm
[FastAPI authentication](https://fastapi.tiangolo.com/tutorial/security/oauth2-jwt/),
[SQLAlchemy sessions](https://docs.sqlalchemy.org/en/20/orm/session_basics.html)
và [Alembic migrations](https://alembic.sqlalchemy.org/en/latest/tutorial.html).
