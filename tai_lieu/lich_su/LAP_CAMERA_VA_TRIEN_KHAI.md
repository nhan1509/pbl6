> Bản xe mới: nạp ESP32 từ PBL6_Autonomous_Car/, dùng PWM100/90; đọc THAY_DOI_XE_MOI.md. Cổng, camera và quãng dừng phải hiệu chỉnh lại. Uno giữ nguyên, A2/A3/A4 để trống.

# Lắp camera và triển khai đúng bản chính

## Hai camera theo phương án đang chốt

- Pi Camera Module 3: CSI trên Pi 4, gá cố định nhìn đường/mốc trạm. Không đặt lên Pan/Tilt.
- Webcam USB: cắm USB Pi, đặt trên Z/Pan/Tilt để chụp lá, chạy YOLO trên Pi.
- Tắt nguồn Pi trước khi cắm/rút cáp CSI; dây CSI không đi qua cơ cấu quay.
- Uno và ESP32 nối hai cổng USB riêng với Pi; Uno lo cụm camera, ESP32 lo bánh xe.
- Nguồn 5V motor/servo theo sơ đồ, GND chung tín hiệu; không lấy nguồn động cơ từ GPIO Pi.

## Bước đầu trên Pi

Các lệnh dưới dùng Raspberry Pi OS với camera stack hiện hành. Chưa chạy xe.

```bash
uname -m
cat /etc/os-release
rpicam-hello --list-cameras
rpicam-still --nopreview -t 2000 -o kiem_tra_csi.jpg
```

Danh sách CSI phải thấy camera Module 3 (IMX708), ảnh phải nhìn rõ vùng mốc trạm.
Nếu v4l2-ctl chưa có, cài v4l-utils bằng apt. Xem webcam:

```bash
v4l2-ctl --list-devices
ls -l /dev/serial/by-id/
hostname -I
```

Webcam có thể tạo nhiều /dev/video*, không chọn bừa thiết bị. Ghi lại cổng Uno và ESP32
bằng cách cắm từng board, quan sát by-id; cổng hai board phải khác nhau.
Đóng preview rpicam trước khi chương trình Pi dùng CSI.

## Cấu hình trước chế độ xe thật

1. Đo BUOC_MM và Z_MAX trong arduino/dieu_khien_he_thong/chan_va_gioi_han.h,
   rồi xác nhận DA_XAC_NHAN=true. Giữ giới hạn Pan/Tilt cũ.
2. camera.json: server=URL laptop thật nếu server ở laptop; serial=cổng Uno;
   z_max_mm=Z_MAX đã đo; camera_usb.index=đúng webcam; model=mo_hinh/yolo26.onnx.
3. Chép model ONNX đã train vào mo_hinh/yolo26.onnx (ZIP không có model thật).
4. xe.json: serial=cổng ESP32; camera.loai=picamera2; hiệu chỉnh ROI, màu mốc và ngưỡng
   giảm tốc/dừng theo ảnh thực tế. Chỉ sau hiệu chỉnh mới đặt da_hieu_chinh=true.
5. camera.json: phan_cung_da_xac_nhan=true sau khi các phần trên đúng.
   Cờ mo_phong mặc định true để tránh nhầm; chọn chế độ xe-that tường minh khi chạy thật.

## Môi trường và chạy chương trình

Cần Python >=3.10, Picamera2/libcamera và OpenCV tương thích hệ điều hành Pi.
Picamera2 dùng bản hệ thống qua apt; tạo venv với --system-site-packages.
requirements.txt chứa phụ thuộc AI/Serial/web. Kiểm tra import picamera2, cv2,
ultralytics, onnxruntime trong cùng venv sau khi cài; chưa kiểm chứng bộ phụ thuộc
trên Pi thật của người dùng. Không coi môi trường host mô phỏng là đã cài trên Pi.

Server trên laptop: cài Pillow và tzdata vào môi trường Python riêng. PowerShell:

```powershell
$env:XE_TOKEN="thay-bang-token-chung-it-nhat-24-ky-tu"
$env:XE_BIND="0.0.0.0"
python -m may_chu.chay_server
```

Pi đặt cùng XE_TOKEN. Từ thư mục gốc dự án, trong venv:

```bash
export XE_TOKEN='thay-bang-token-chung-it-nhat-24-ky-tu'
python -m raspberry_pi.main --che-do xe-that --xac-nhan-start
```

Lệnh trên chỉ chạy sau khi đã hoàn thành cấu hình và đặt xe đúng START.
Web trên máy cùng mạng: http://IP_LAPTOP:8080. Địa chỉ server trong camera.json
phải trỏ tới laptop, không để 127.0.0.1 nếu server không nằm trên Pi.
Đóng Serial Monitor VS Code trước khi Pi mở cổng Uno.

Trên web: nhập token → Kết nối → xác nhận Z = 0 đã đặt tay → Đặt tư thế → Chụp 1 góc.
Sau đó mới chạy chuyến START → 6 trạm → END. Xe thật vẫn phải xác nhận giữ dừng mới đổi góc.
Lịch chạy đang tắt; chưa có đường tự về START, không tự chạy chuyến ngày sau từ END.

## Trạng thái kiểm chứng

Đã kiểm tra mã nguồn ZIP, C++ host Uno/ESP32, Python điều phối và HTTP mô phỏng;
chưa Build AVR bản mới hoặc chạy toàn phần cứng trên Pi/Uno/xe của người dùng.
Khóa số đo Z, cờ phần cứng và hiệu chỉnh trạm không được tự bật để coi là đã nghiệm thu.

Nguồn hướng dẫn camera: https://www.raspberrypi.com/documentation/accessories/camera-software.html
Nguồn venv: https://www.raspberrypi.com/documentation/computers/os.html
