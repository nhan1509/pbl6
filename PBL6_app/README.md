# PBL 6 · Xe kiểm tra vườn cây

App Flutter đã kết nối backend FastAPI và PostgreSQL cho đăng nhập, danh sách xe,
thêm xe (quản trị), lịch sử nhận diện, chi tiết và ảnh được bảo vệ bằng token.
Raspberry Pi chạy AI và gửi ảnh lá cùng kết quả bệnh lên backend.
Đã ghép API nhiệm vụ, trạng thái và preview JPEG theo bản web của nhóm Pi.
Điều khiển hướng, PAN/TILT và cấu hình phần cứng còn chờ hợp đồng tương ứng.
Hướng dẫn ghép Pi: [backend/PI_INTEGRATION.md](backend/PI_INTEGRATION.md).
Thiết kế CSDL/chuyến theo nhóm và hướng dẫn cập nhật Pi: [backend/GROUP_ARCHITECTURE.md](backend/GROUP_ARCHITECTURE.md).

## Chạy bằng một thao tác

Mở thư mục D:\PBL6_app và nhấp đúp start-pbl6.cmd.
Hoặc chạy trong Terminal Android Studio từ thư mục dự án.

```powershell
.\start-pbl6.ps1
```

Script tự bật Docker Desktop, PostgreSQL, chạy migration, tạo tài khoản/xe local
nếu chưa có, khởi động backend, máy ảo Android và Flutter.
Giữ cửa sổ Terminal mở khi sử dụng app. Lần đầu có thể cần tải dependency.
Đăng nhập bằng ADMIN_EMAIL và ADMIN_PASSWORD trong backend/.env.
Nút MENU mở danh sách xe, tổng quan, điều khiển nhiệm vụ, giám sát cảm biến,
camera, lịch sử nhận diện và tài khoản. Trang đăng nhập không có lối vào dữ liệu mẫu.
Giám sát chỉ hiển thị dữ liệu Pi cung cấp; số đo thiếu được ghi rõ.
Chi tiết đối chiếu bản web và dữ liệu còn thiếu: [backend/APP_WEB_COVERAGE.md](backend/APP_WEB_COVERAGE.md).
Tab Điều khiển mở nhiệm vụ tự hành; các màn chỉ có placeholder đã được bỏ khỏi giao diện.
Ở chế độ kết nối, app tải dữ liệu từ server và hiện trạng thái chờ khi chưa có dữ liệu xe.

Xe khởi tạo mặc định mang mã PBL6-01 và tên Xe PBL6 nếu database chưa có xe.
Đây là bản ghi cấu hình để gắn Pi, chưa xác nhận phần cứng online.
Khóa Pi nằm riêng trong backend/storage/pi-connection.json, được Git bỏ qua.
Script chạy lại giữ nguyên tài khoản, xe và khóa thiết bị đang có hiệu lực.
API chỉ lắng nghe localhost, máy ảo dùng http://10.0.2.2:8000.
Phiên đăng nhập chỉ giữ trong bộ nhớ app, đóng và mở lại app cần đăng nhập lại.
Khi gặp lỗi, xem build/backend-error.log hoặc build/emulator-error.log.
Script dùng cold boot, tự chọn chế độ đồ họa, không gửi metrics/báo cáo lỗi trong phiên
máy ảo do script mở để tránh hộp thoại báo cáo làm chặn khởi động.

Có thể khởi động riêng database/backend bằng .\start-pbl6.ps1 -PrepareOnly.
Chi tiết API và hướng dẫn cho nhóm Pi có trong [backend/README.md](backend/README.md).

## Các lựa chọn hiện tại

- Bộ điều khiển xe dùng ESP32 theo DOCX.
- Raspberry Pi 4 chạy AI và gửi ảnh lá cùng kết quả bệnh lên backend.
- Preview camera dùng JPEG qua HTTP theo bản web; cần xác nhận nguồn hình trên Pi đúng webcam hành trình.
- Đã có ảnh tham chiếu cho Đăng nhập, Danh sách xe, Dashboard, Điều khiển thủ công,
  Tự hành, Camera PTZ, Cảm biến, Telemetry, Lịch sử, Cảnh báo, Cài đặt và Tài khoản.
- Nhãn WebRTC chỉ thuộc thiết kế mẫu; phần kết nối hiện tại dùng JPEG qua HTTP.
- Khung xanh và đường viền chấm chọn layer của Figma được bỏ khi dựng giao diện.

## Chạy Flutter thủ công

Trong Android Studio, mở thư mục `D:\PBL6_app` (thư mục chứa `pubspec.yaml`).
Mở Terminal và khởi động backend:

```powershell
.\start-pbl6.ps1 -PrepareOnly
```

Vào **Tools → Device Manager**, bấm ▶ cạnh `Small_Phone`, chờ vào màn hình chính.
Chọn thiết bị ở thanh công cụ, mở `lib/main.dart` và bấm **Run ▶**.
Backend tiếp tục chạy sau khi lệnh PrepareOnly hoàn tất.
Nếu app đang chạy từ terminal Flutter khác, bấm `q` ở terminal đó trước khi Run trong IDE.

```powershell
flutter pub get
flutter run
```

## Thông tin tích hợp cần bổ sung

- **Điều khiển xe.** Xác định app gửi lệnh trực tiếp tới Pi, tới bộ điều khiển xe hay qua server. Cần giao thức, bốn lệnh, phản hồi xác nhận và cách lấy trạng thái hoạt động của xe.
- **Lịch sử.** API đã sẵn sàng, cần nhóm Pi gửi ảnh và kết quả AI thật để kiểm tra đầu-cuối với phần cứng.
- **Camera.** Cần biết thiết bị nào phát video từ webcam, cách mở luồng, giao thức và yêu cầu xác thực.
- **Wi-Fi.** Cần biết điện thoại và xe kết nối qua cùng router hay xe tự phát Wi-Fi, và cách điện thoại truy cập server từ mạng đó.
