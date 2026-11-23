# Chạy thử camera USB rời trên Raspberry Pi
Cắm webcam vào cổng USB của Pi. Pi chạy YOLO thật; xe và Z/Pan/Tilt
được mô phỏng trong chế độ webcam. Laptop chỉ mở web qua mạng hoặc
dùng SSH để mở terminal trên Pi. Cắm cáp không thay cho việc kết nối mạng.

Các lệnh sau chạy **trên Pi**, tại thư mục chứa README.md.
Chép ONNX cà chua đã train 10 lớp vào `mo_hinh/yolo26.onnx`.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
hostname -I
```

Terminal 1 (nếu phục vụ web ngay trên Pi):
```bash
export XE_TOKEN='demo-only-change-me-1234567890'
export XE_BIND=0.0.0.0
.venv/bin/python -m may_chu.chay_server
```

Terminal 2 (camera + AI trên Pi):
```bash
export XE_TOKEN='demo-only-change-me-1234567890'
.venv/bin/python -m raspberry_pi.main --che-do webcam --camera-index 0
```

Nếu Pi có nhiều camera, 0 chỉ là ví dụ; đổi chỉ số và kiểm tra preview.
Laptop/điện thoại cùng mạng mở `http://IP_CUA_PI:8080`, nhập token,
bấm Kết nối → Bật xem → Chụp 1 góc. Có thể lưu Z và thử Quét phải → trái;
chưa có cơ cấu thì camera không tự đổi góc, hai lượt chỉ mang nhãn phải/trái.

Pi gửi JPEG và dữ liệu bbox/tên bệnh đã suy luận qua API cũ; web vẽ bbox.
Nếu server web chạy trên máy khác, chạy tiến trình web ở máy đó và đổi
`server` trong `cau_hinh/camera.json` sang URL của máy đó, cùng token.
YOLO vẫn trên Pi. Web/API mặc định cùng Pi dùng `http://127.0.0.1:8080`.
Laptop chỉ xem web thì không cần cài Python hoặc model.

Khi ghép xe thật: xác nhận cổng Uno, giới hạn cơ khí và khóa bánh;
ghép adapter điều hướng thay XeChuaGhep, bật phan_cung_da_xac_nhan,
rồi dùng `--che-do xe-that`. Module camera USB, YOLO và API giữ nguyên.
