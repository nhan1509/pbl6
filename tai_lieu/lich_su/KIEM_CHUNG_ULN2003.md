> **Cập nhật: không dùng nút E-stop, A4 để trống. Giữ hai limit A2/A3, STOP phần mềm và watchdog. Ngắt đúng nguồn motor khi cần dừng bằng phần cứng.**

# Kiểm chứng bản ghép ULN2003 — 22/11/2026

## Đã chạy

| Kiểm tra | Kết quả |
|---|---|
| Python unittest | 27 test phát hiện, 26 đạt, 1 bỏ qua do thiếu OpenCV/NumPy |
| HTTP end-to-end mô phỏng | Server + Pi mô phỏng: START → 6 trạm → END, đủ 12 ảnh phải/trái; kiểm tra metadata, ảnh gốc, gửi lại không nhân đôi và preview |
| ESP32 C++ host | 4 bộ đạt: thuật toán xe, encoder, thứ tự prototype và giao thức Pi |
| Uno cấu hình mặc định | PING hoạt động, HOME/POSE bị chặn; không tự attach servo |
| Uno cấu hình giả lập đã đo | Chuỗi half-step thuận/nghịch, HOME, POSE, BUSY, STOP, Home lại sau lỗi, heartbeat timeout, limit trên và E-stop đều đạt |
| Bài thử SG90 | Không tự attach lúc boot; giới hạn 80–100°, cập nhật góc và OFF đạt trên mock |
| Bài thử stepper rời | Giới hạn số bước, BUSY, hoàn tất số bước, STOP/OFF đạt trên mock |
| Hiệu chuẩn Z | Mock đạt: khóa lúc boot, kiểm tra limit trước chạy, giới hạn 1000 bước/lệnh, tính N/mm, từ chối số sai/đảo chiều, dừng do hai limit/timeout/lệnh DUNG |
| Python compileall | Đạt cho Pi, server, kiểm thử |
| Danh mục hàm | HTML/JSON khớp; các file tham chiếu tồn tại; bỏ pulse và main.device_key đã không còn trong source |

Kiểm thử Uno dùng g++ C++17 và mock Arduino/Servo. ESP32 host dùng g++ C++11.
Cấu hình kiểm thử được tạo trong thư mục tạm, không mở khóa file cấu hình sản xuất.

## Chưa kiểm chứng

- Chưa Build Uno bằng AVR hoặc ESP32 bằng core thật tại môi trường này; chưa có báo cáo dung lượng RAM/Flash cho firmware Uno mới.
- Chưa nạp/chạy board, dây, nguồn, cơ cấu nâng/servo/hai limit thật.
- Chưa thử CSI và webcam thật, chất lượng ảnh lá, model ONNX hoặc độ trễ pipeline trên Pi.
- Chưa đo khả năng kéo tải, tốc độ nâng, chống tụt hoặc sai số vị trí dừng xe.
- Test ảnh tổng hợp của nhận mốc bị bỏ qua do thiếu OpenCV/NumPy; không tính là đạt.
- DONE chỉ xác nhận hoàn tất số bước/góc lệnh, không đo vị trí cơ cấu thực tế.

## Chạy lại

Từ gốc project:

```bash
python kiem_tra/chay_tat_ca.py
```

Chỉ kiểm tra Uno trên host:

```bash
python tests/uno_camera/run.py
```

Build/Upload thật: mở project gốc bằng PlatformIO, chọn uno → General → Build.
Chỉ nạp/thử chuyển động sau khi kiểm tra nguồn, dây và cơ cấu theo tài liệu.

## Bổ sung điều khiển tay cả cụm

Đã chạy tests/uno_camera/run.py: main Uno và 4 firmware riêng đều qua kiểm tra C++ host. Bản điều khiển tay kiểm tra đồng thời Z/Pan/Tilt, tham số sai, dừng, limit và timeout; A4 không dùng. Chưa biên dịch AVR hoặc thử phần cứng bản mới.

### Sửa bản kiểm tra trục theo phần cứng thực tế

Riêng arduino/dieu_khien_tay_cum không dùng A2/A3/A4, không homing. Giữ giới hạn số bước/lệnh và timeout. Kiểm tra host xác nhận cả ba chân HIGH vẫn nhận/chạy Z, DUNG ngừng và PAN/TILT vẫn cập nhật đồng thời. Chưa thử phần cứng bản sửa.
