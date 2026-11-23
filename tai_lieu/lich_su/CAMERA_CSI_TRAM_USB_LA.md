# Kiến trúc đã chốt: CSI nhận trạm, USB chụp lá

| Thiết bị | Vị trí / nhiệm vụ | Code sở hữu |
|---|---|---|
| Pi Camera qua CSI | Gá cố định nhìn mặt đường; nhận vạch đỏ trạm và mốc END xanh | CameraTram → NguonCameraTram → Picamera2 |
| USB webcam | Gắn cụm Z/Pan/Tilt; chụp lá phải/trái, YOLO và preview web | CameraUSB; cấu hình camera.json |
| ESP32 | Cảm biến bám line, motor bánh, encoder, vật cản | Firmware xe giữ thuật toán cũ |
| Uno | Z + Pan/Tilt | Firmware camera |

## Kịch bản

1. Đặt xe ở START, xác nhận START khi khởi chạy. Chưa tự nhận diện START bằng camera.
2. Lệnh web hoặc lịch Pi yêu cầu bắt đầu toàn tuyến.
3. ESP32 bám line bằng cảm biến. CSI chỉ nhận mốc, không dùng để thay thuật toán bám line.
4. CSI thấy vạch đỏ: Pi yêu cầu giảm tốc, HOLD, kiểm tra encoder yên và mốc trong vùng cho phép.
5. Giữ bánh dừng; Uno đưa USB webcam nhìn phải → chụp → YOLO; nhìn trái → chụp → YOLO; về tư thế di chuyển.
6. Ảnh/kết quả nằm trong hàng đợi Pi và gửi nền lên server. Tác vụ camera xong mới cho xe đi tiếp.
7. Rời hẳn vạch cũ rồi mới đếm trạm mới. Đủ 6 trạm thì tới END xanh và dừng.
8. Lỗi, mất camera/phản hồi hoặc quá hạn: giữ dừng, không tự đoán trạm hoặc tự chạy lại.

## Cài Pi Camera

Tắt nguồn trước khi lắp cáp CSI. Pi Camera phải cố định; chỉ USB webcam di chuyển trên cụm Z/Pan/Tilt.

```bash
sudo apt install python3-picamera2 python3-opencv python3-venv
python3 -m venv --system-site-packages .venv
source .venv/bin/activate
rpicam-hello --list-cameras
python -m raspberry_pi.phan_xe.hieu_chinh_tram --camera-num 0
```

Chạy các lệnh Python từ thư mục gốc project. Nếu môi trường cũ không nhìn thấy Picamera2 apt, tạo venv mới với --system-site-packages. Không cài Picamera2 bằng pip vào môi trường khác rồi mặc định hoạt động. Bản OpenCV phải tương thích NumPy trong môi trường đang dùng.

xe.json dùng camera.loai=picamera2, camera_num=0, 640×480, 15 FPS đề xuất. Picamera2 main RGB888 tạo ndarray BGR phù hợp OpenCV; queue=False tránh dùng frame đã giữ lại. Các tham số không bảo đảm tốc độ/độ trễ phần cứng thực tế.

Sau đổi camera hoặc góc gá phải hiệu chỉnh lại HSV đỏ/xanh, ROI, ngưỡng y, tốc độ/quãng dừng. da_hieu_chinh vẫn false. Không bật cờ xác nhận chỉ để bỏ qua kiểm tra.

## Kiểm chứng

Test host chỉ kiểm tra logic, lifecycle và cấu hình bằng mock. Chưa thử CSI thật, USB thật, YOLO trên Pi, quãng dừng hoặc nạp firmware. Bảng HTML/Markdown/CSV trong project đã đồng bộ NguonCameraTram.__init__/doc/close và loại main.device_key cũ; Excel ở các bản ZIP trước không tự cập nhật.

## Nguồn API

- https://datasheets.raspberrypi.com/camera/picamera2-manual.pdf
- https://github.com/raspberrypi/picamera2/blob/main/picamera2/request.py

Nếu tài liệu cũ nói hai webcam hoặc USB nhận trạm, dùng tài liệu này làm cấu hình hiện hành.

Kết quả kiểm tra lần đổi camera: 27 test Python được phát hiện, 26 đạt, 1 bỏ qua vì môi trường thiếu OpenCV/NumPy; 4 bộ C++ host đạt. CSI được thử bằng mock, chưa có camera CSI thật.
