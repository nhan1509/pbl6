# Bàn giao app/backend để kiểm thử với xe thật

## Lấy code

Clone vào thư mục mới, tránh checkout/reset đè bộ code Pi đang dùng trên xe:

```bash
git clone --branch nguyen/pbl6_app https://github.com/nhan1509/pbl6.git pbl6-app-test
cd pbl6-app-test/PBL6_app
```

Nhánh này giữ code ESP32 autonomous_car ở gốc repo; app/backend nằm trong PBL6_app.
Code điều phối Pi đang dùng lấy từ nhánh quynh/motor-goc-pi hoặc bản đã xác nhận trên xe.
Không tự thay toàn bộ chương trình Pi bằng thư mục firmware ở gốc nhánh này.

## Cài đặt trên Windows

Cần Flutter hỗ trợ Dart >=3.13.7 (bản đã kiểm tra Flutter 3.47.8), Android Studio/SDK,
Docker Desktop Linux engine, uv và Python 3.12 (uv có thể quản lý Python).
Mở Android Studio bằng thư mục PBL6_app chứa pubspec.yaml, không mở riêng android.

Trong Terminal tại thư mục đó:

```powershell
.\start-pbl6.ps1 -PrepareOnly -Lan
```

Script tạo backend/.env với secret ngẫu nhiên, PostgreSQL, migration, tài khoản admin,
xe và khóa Pi mới. Tài khoản/mật khẩu của máy thử nằm ở ADMIN_EMAIL/ADMIN_PASSWORD trong .env;
không dùng thông tin đăng nhập của laptop phát triển. App điền sẵn admin nhưng có thể sửa ô tài khoản.
Nếu PowerShell chặn chạy script, mở đọc script trước rồi dùng chính sách Process cho phiên thử theo quy định máy.

Mở máy ảo trong Device Manager rồi Run lib/main.dart. Máy ảo dùng http://10.0.2.2:8000.
Lần đầu có thể cần Internet để tải Flutter/Gradle/Python/Docker dependencies.
Không chạy nhiều bản backend cùng chiếm cổng 8000 hoặc PostgreSQL 15432.

## Nếu PC chạy Linux

Từ thư mục PBL6_app/backend, với uv, Python 3.12, Docker Compose và Flutter/Android SDK đã cài:

```bash
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.lock
.venv/bin/python init_local.py
docker compose up -d --wait postgres
.venv/bin/python -m alembic upgrade head
.venv/bin/python -m app.local_setup
.venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Ở terminal khác chạy Flutter từ PBL6_app. Các lệnh Linux được cung cấp để triển khai;
môi trường đã kiểm thử ở dự án này là Windows, chưa xác nhận runtime Linux hoặc xe vật lý.

## Ghép Pi

1. PC và Pi cùng mạng; xác định IP PC bằng ipconfig (Windows) hoặc ip -4 addr (Linux).
2. Từ Pi gọi http://IP_PC:8000/health, cần trả status=ok; nếu bị chặn, kiểm tra firewall cổng 8000.
3. Sao lưu cấu hình Pi. Đổi server trong cau_hinh/camera.json sang http://IP_PC:8000.
4. Dùng api_key mới ở backend/storage/pi-connection.json trên PC thử để đặt XE_TOKEN trên Pi.
   Không dùng khóa web cũ hoặc khóa máy phát triển, không gửi khóa lên GitHub.
5. Khởi động chương trình Pi theo quy trình phần cứng nhóm đã xác nhận. Script chay_full.sh cũ
   có thể đọc xe_token.txt và ghi đè XE_TOKEN; kiểm tra script trước khi dùng khóa mới.
6. Chỉ đọc trạng thái/camera trước. Giám sát số đo chưa có phải hiện rõ thiếu dữ liệu.

Chưa cần thuê VPS. Emulator có thể truy cập backend localhost trên PC và Pi gửi về IP LAN PC.
APK debug hiện cho HTTP tới 10.0.2.2/localhost; điện thoại thật cần HTTPS endpoint phù hợp hoặc
cấu hình domain debug cụ thể trước khi build. Chỉ đổi API_BASE_URL sang IP LAN chưa đủ để bỏ chính sách Android.
Bản release yêu cầu HTTPS. Chưa có cấu hình ký bản phát hành.

## Những điểm còn chờ thử trên xe

- Pi từng báo ESP32 không hoàn tất bắt tay HOLD. Firmware autonomous_car gốc chỉ nhận A/S/F/B/L/R,
  adapter Pi cần HELLO/HOLD/RUN/STATUS/heartbeat. Phải thống nhất firmware trước khi thử chạy.
- PBL6_app/firmware/esp32_pi là bản ghép tham khảo có hướng dẫn và BUILD_STATUS.json;
  chưa xác nhận cross-build/nạp hoặc vận hành trên bo trong phiên phát triển trước.
  Không tự nạp firmware chỉ vì source đã được đưa lên GitHub.
- Kiểm tra ESP32 held=true, quiet=true, fault=false và xe_san_sang=true trước chuyển động.
- Đặt Z đúng mốc thực rồi mới bấm xác nhận Z=0; app không tự đo hoặc tự homing Z.
- Quy trình START và hiệu chỉnh ngưỡng theo nhóm phần cứng. Giữ PWM theo firmware, không đổi theo slide.
- Xem GROUP_ARCHITECTURE.md để thêm ma_chuyen vào báo cáo END bằng script có sao lưu ở backend/tools.
  Chưa chạy script này trên Pi; báo cáo thiếu mã không tự kết luận chuyến hoàn tất.
- Đến trạm riêng/Hủy và về chưa được adapter xe thật hỗ trợ; app ghi rõ và tắt nút.
- Sonar/line/PWM/RPM chưa có telemetry thực trong STATE hiện tại; app không tạo số liệu giả.

## Bài kiểm tra đề nghị

Đăng nhập → chọn xe offline → chuyển đủ 5 tab → kết nối Pi → trạng thái/encoder/camera →
xác nhận Z → đặt tư thế/chụp/quét khi xe giữ dừng → kiểm tra ảnh+bbox → thử chuyến/PAUSE/RESUME/END
theo điều kiện phần cứng. Không coi backend nhận lệnh là đã thực hiện chuyển động.

Đã kiểm thử trên môi trường phát triển: 26 test backend/PostgreSQL, 13 test Flutter,
client Dart qua HTTP thật, analyzer và build APK debug. Mọi fixture dùng dữ liệu tách biệt/rollback.
Một số test đối chiếu repo hoặc phục hồi migration cần snapshot trong build/ của máy phát triển,
không nằm trong Git: test đối chiếu source sẽ skip nếu thiếu; script phục hồi backup không dùng cho máy mới.

Khi báo lỗi gửi: commit, màn hình, bước tái hiện, log app/SSH/backend và trạng thái ESP32;
ẩn password/token. Các tài liệu chi tiết ở backend/API_AUDIT.md, APP_WEB_COVERAGE.md,
PI_INTEGRATION.md và GROUP_ARCHITECTURE.md.
