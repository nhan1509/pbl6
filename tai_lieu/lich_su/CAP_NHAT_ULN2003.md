> Bản chính hiện tại không dùng A2/A3/A4 và không tự HOME. Xem [BAN_CHINH_KHONG_CONG_TAC.md](BAN_CHINH_KHONG_CONG_TAC.md); mô tả limit/homing bên dưới thuộc bản cũ hoặc bản thử phụ.

> **Cập nhật: không dùng nút E-stop, A4 để trống. Giữ hai limit A2/A3, STOP phần mềm và watchdog. Ngắt đúng nguồn motor khi cần dừng bằng phần cứng.**

# Cập nhật toàn bộ project — 22/11/2026

Gói này đã ghép bản Uno mới vào **toàn bộ project người dùng gửi**. Không phải bản vá rời.
Giải nén vào thư mục mới để tránh lẫn với bản cũ. Không cần chép thêm BanSua_Uno_ULN2003.zip.

## Phần đã cập nhật

| Nhóm | Thay đổi |
|---|---|
| Uno | 28BYJ-48 5V + ULN2003 thay driver STEP/DIR; hai SG90 giữ D2/D3 |
| Module Z | Thêm dong_co_z.h/.cpp, chuỗi 8 half-step, D4/D7/D11/D12 tới IN1–IN4 |
| Bảo vệ | Giữ heartbeat/limit/timeout; chốt lỗi sau STOP/lỗi, cần kiểm tra và HOME lại |
| Thử phần cứng | Hai project PlatformIO riêng: thu_servo và thu_stepper rời |
| Kiểm thử | Thêm tests/uno_camera; tích hợp vào kiem_tra/chay_tat_ca.py |
| Tài liệu | Sơ đồ dây, hướng dẫn phần cứng, bắt đầu triển khai và tra file/hàm/trạng thái |
| Bảng hàm | HTML/Markdown/CSV/JSON đồng bộ 251 dòng, 39 nhóm file; bỏ pulse/STEP-DIR cũ |

Toàn bộ source ESP32, Pi, server/web, cấu hình tuyến/lịch/camera/model đã được giữ nguyên byte
so với ZIP người dùng gửi. Thay đổi ngoài Uno thuộc tài liệu và công cụ kiểm thử.
Xem DOI_CHIEU_BAN_CAP_NHAT.json để đối chiếu file bằng SHA-256.
Các .patch cũ được giữ như lịch sử, không áp lại lên source đã ghép.

## Mở đúng nơi

| Muốn làm gì | Folder mở / nơi chạy |
|---|---|
| Build/Upload bản chính Uno | Mở PBL6_GhepTram có platformio.ini ở gốc |
| Chỉ thử SG90 rời | Mở PBL6_GhepTram/kiem_tra_phan_cung/thu_servo |
| Đo bước/mm trên cơ cấu không tải | Mở PBL6_GhepTram/kiem_tra_phan_cung/hieu_chuan_z; đọc HIEU_CHUAN_Z_DE_NHAT.md |
| Chỉ thử stepper rời | Mở PBL6_GhepTram/kiem_tra_phan_cung/thu_stepper |
| Chạy Pi | Terminal ở PBL6_GhepTram, python -m raspberry_pi.main ... |
| Chạy server/web | Terminal ở PBL6_GhepTram, python -m may_chu.chay_server |
| Đọc luồng hệ thống | 00_DOC_TRUOC_BAN_DO_CODE.md |
| Tra hàm | BANG_HAM_TRA_CUU.html (mở bằng Chrome), DANH_MUC_FILE_HAM_STATUS.md |

Chương trình thử linh kiện có giao thức tay riêng, không dùng để ghép Pi.
Sau thử, mở lại gốc project và nạp bản chính Uno. Mỗi lần Upload thay firmware trước trên Uno.

## Còn phải làm trước chạy thật

- Chép model YOLO thật vào mo_hinh/yolo26.onnx: ZIP gốc chưa chứa trọng số này.
- Xác nhận nguồn đủ dòng và đúng điện áp. Motor Z/servo dùng 5V, không dùng nguồn bánh 12V.
- Đo half-step/mm, chiều Z, hành trình, góc và cáp; cấu hình Uno mặc định khóa với bước/mm và Z_MAX bằng 0.
- camera.json vẫn ở chế độ mô phỏng/khóa phần cứng. Giới hạn Z=100 mm trong JSON là demo, phải đồng bộ số đo trước khi bật phần cứng.
- Hiệu chỉnh CSI nhận trạm, mốc END, cảm biến xe và quãng dừng trước khi thử toàn tuyến.
- Build thật bằng toolchain của laptop; bản giao này mới kiểm chứng logic host, chưa kiểm thử cơ khí/camera/model thật.

Chi tiết từng bước nằm trong HUONG_DAN_SUA_UNO_ULN2003.md và BAT_DAU_TRIEN_KHAI.md.

### Bổ sung sau khi biết Z dự kiến 35 cm

Thêm project hiệu chuẩn Z theo đoạn ngắn, tính half-step/mm từ thước đo.
Không coi 350 mm là hành trình an toàn đã đo; chưa mở khóa firmware chính.
Có kiểm tra hai limit, giới hạn số bước/lệnh, timeout và chặn kết quả đo sau đảo chiều/lỗi.
