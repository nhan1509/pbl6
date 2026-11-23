> Bản chính hiện tại không dùng A2/A3/A4 và không tự HOME. Xem [BAN_CHINH_KHONG_CONG_TAC.md](BAN_CHINH_KHONG_CONG_TAC.md); mô tả limit/homing bên dưới thuộc bản cũ hoặc bản thử phụ.

> **Cập nhật: không dùng nút E-stop, A4 để trống. Giữ hai limit A2/A3, STOP phần mềm và watchdog. Ngắt đúng nguồn motor khi cần dừng bằng phần cứng.**

> Cập nhật camera: Pi Camera CSI cố định nhận trạm; USB webcam trên Z/Pan/Tilt chụp lá. Xem CAMERA_CSI_TRAM_USB_LA.md và THAY_DOI_CODE_TV1.md; mô tả hai webcam cũ đã được thay thế.

# Bắt đầu triển khai — giữ code cũ tối đa

## 1. Hai người cùng đọc và thống nhất
TV1 phụ trách ESP32, bánh/encoder/cảm biến, tốc độ và phanh. TV2 phụ trách Pi,
nhận trạm, Uno/camera/YOLO/web. Cùng chốt giao thức và nghiệm thu.
Sao lưu firmware đã chạy. Gói này không push GitHub và không ghi đè hai ZIP gốc.

## 2. Thử mô phỏng trước
Theo README: hai terminal server + Pi, mở web, chạy 6 trạm. Kiểm tra 12 ảnh giả
đủ phải/trái và kết thúc END; thử tạm dừng giữa chụp. Các nút đi trạm/về chỉ còn
là demo trong mô phỏng; trên xe thật sẽ bị từ chối.

## 3. TV1 thử ESP32 trên bàn
Giữ header và ino cùng thư mục. Bản ghép mặc định bật PI_CONTROL_ENABLED=1:
không chạy bằng lệnh A/F cũ. Muốn thử xe cũ độc lập đặt 0, sau đó phải đặt lại 1
và nạp lại trước tích hợp. Build bằng ESP32 Arduino core phù hợp code gốc.
Đo PPR, bánh, dòng tải, quãng dừng, tốc độ; chưa lấy giá trị 20PPR/6.5cm làm số thật.
Thử HELLO/HB/STATUS, HOLD/QUIET, mất HB, legacy bị chặn, không chạy lại sau fault.
Kê bánh khi kiểm thử ban đầu. E-stop ngắt động lực bằng phần cứng.

## 4. TV2 thử hai camera, không cho xe chạy
Cài OpenCV/numpy; Pi có thể dùng apt python3-opencv và venv --system-site-packages.
Máy không có GUI có thể thử detector với ảnh:
```powershell
python -m raspberry_pi.phan_xe.hieu_chinh_tram --anh duong_dan_anh.jpg
```
Có màn hình:
```powershell
python -m raspberry_pi.phan_xe.hieu_chinh_tram --camera-num 0
```
Chương trình này KHÔNG mở Serial. --camera-num chọn Pi Camera CSI theo Picamera2, ESC thoát.
Gá camera cố định nhìn chếch xuống, giữ mốc trong hình tại điểm dừng. Chốt HSV,
ROI, kích thước/góc mốc, y_tiep_can/y_dung/y_dung_max trong xe.json. Tọa độ y
là tỷ lệ theo TOÀN ẢNH, tăng từ trên xuống; không phải centimet.
Camera trạm CSI dùng xe.json.camera.camera_num; webcam lá USB nên định danh bằng /dev/v4l/by-id.
Hai Serial dùng /dev/serial/by-id. Webcam lá dùng camera.json.camera_usb.index (int hoặc đường dẫn ổn định).
Chụp webcam là lấy frame, không có autofocus chủ động như PiCamera v3.
Thử frame cũ/buffer, chụp nét và chồng lấn thực tế. OpenCV buffer=1 chỉ là yêu cầu
backend, không bảo đảm bỏ mọi frame đệm; phải đo trễ bằng camera thật.

## 5. TV2 thử Uno/cơ cấu riêng rồi thử trên xe đang giữ dừng
Firmware Uno đã đổi cho 28BYJ-48 5V + ULN2003; giữ DA_XAC_NHAN=false cho tới khi kiểm tra
IN1–IN4, limit NC, hướng Z, half-step/mm, hành trình, nguồn và cơ cấu giữ tải.
Đọc HUONG_DAN_SUA_UNO_ULN2003.md. Thử linh kiện bằng hai project riêng trong kiem_tra_phan_cung/.
Đo bước/mm bằng project hieu_chuan_z theo HIEU_CHUAN_Z_DE_NHAT.md; cơ cấu dự kiến 350 mm, chưa phải giới hạn chạy.
Các góc 30/150 và Z=0 là mẫu. Chốt góc nhìn hai bên, tư thế di chuyển, cáp mềm.
Home hiện từ chối khi limit đang kích hoạt: phải kiểm tra trạng thái ban đầu;
không nối tắt limit để ép chạy. DONE không phải cảm biến đo chính xác tư thế.
Firmware Uno mới chỉ được kiểm tra bằng C++ host; chưa Build AVR hoặc xác minh phần cứng ở môi trường này.

## 6. Ghép MỘT trạm trên đường thẳng
- Chốt config serial ESP32, Uno, hai camera riêng, tốc độ thấp và mẫu mốc.
- Chỉ sau đo/kiểm tra mới bật xe.json.da_hieu_chinh và camera.json.phan_cung_da_xac_nhan.
- Trên Pi cài requirements, đặt XE_TOKEN và server URL máy chủ.
- Đặt xe tại START rồi chạy:
```bash
python -m raspberry_pi.main --che-do xe-that --xac-nhan-start
```
- Chờ web báo xe_san_sang=true rồi yêu cầu chuyến đủ danh sách đã cấu hình.
- HOME/camera trên web chỉ được khi xe đã HOLD/QUIET. Chốt tư thế di chuyển
  bằng thử cơ khí trước khi bấm bắt đầu; code không có cảm biến xác minh khoảng hở.
- Đi tới đỏ, giảm tốc, HOLD, encoder yên, kiểm tra mốc còn đúng vùng, quét hai bên,
  về tư thế, RUN, rời mốc. Không chỉnh góc/chân khi đang cấp động lực.
- Nếu thử tuyến 1 trạm, đổi tuyen.json, danh sách web và lịch tương ứng; kết thúc
  vẫn cần END sau trạm đó. Không sửa thuật toán đếm để giả đã đi đủ 6 trạm.

## 7. Mở rộng 6 trạm và END
Đo độ lệch dừng, hướng, nhận thiếu/nhầm/trùng, qua cua, độ nét, timeout.
Xe giữ bám line theo code cũ; góc nối phải phù hợp kích thước/gá cảm biến thật.
Dừng khi gặp vật; bản ghép không tự đi vòng giữa luống. Thử mất camera/USB,
encoder còn xung sau dừng, lỗi AI, hủy giữa quét, END sớm và sai mẫu END.
Không dùng việc mô phỏng PASS thay cho biên bản thử xe thật.

## Server ở laptop khác
XE_BIND=0.0.0.0 cho phép LAN; camera.json.server trỏ IP laptop:8080.
Không dùng 127.0.0.1 trên Pi để chỉ laptop. Token demo LAN; không đưa thẳng lên Internet.
Giữ HTTP polling hiện có; không cần thêm MQTT/WebSocket ở bước tích hợp này.
