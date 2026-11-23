# PBL6 — bộ đầy đủ: START → 6 trạm → END

Bản: **2026-11-23-full-avoid-z20**. Mở chính thư mục này trong VS Code.
Đây là source đầy đủ, không phải một file vá.

| Phần | Nơi chứa |
|---|---|
| Uno: Z/Pan/Tilt | `arduino/dieu_khien_he_thong/`; `platformio.ini` ở gốc |
| ESP32: xe, dò line, né vật cản | `PBL6_Autonomous_Car/`; env `esp32devkit_v1` |
| Pi: CSI, USB, YOLO, điều phối | `raspberry_pi/`, `cau_hinh/` |
| Server và web | `may_chu/`, `web/` |
| Gói gửi sang Pi | `goi_pi.zip`, `cai_dat_pi.py` |
| Kiểm tra | `kiem_tra/`, `tests/`, `PBL6_Autonomous_Car/test/` |
| Tài liệu cũ | `tai_lieu/lich_su/`, chỉ tham khảo lịch sử |

`esp32_line_3sensor_ultrasonic_avoid/` là code cũ để đối chiếu. Project ESP32
đang dùng để nạp là **PBL6_Autonomous_Car**.

## Cấu hình đã điền

| Thông số | Giá trị |
|---|---|
| Pi | `pi@192.168.137.65` |
| Server PC | `http://192.168.137.1:8080` |
| Uno trên Pi | `/dev/serial/by-id/usb-FIREPHX_USB_SER_FX2348N-if00` |
| ESP32 trên Pi | `/dev/serial/by-id/usb-Silicon_Labs_CP2102_USB_to_UART_Bridge_Controller_0001-if00-port0` |
| Camera lá | USB Jieli `video-index0`, MJPG 640×480 |
| Camera trạm | CSI IMX708, Picamera2 số 0, 640×480 |
| Model | `mo_hinh/yolo26.onnx` |
| Uno | `DA_XAC_NHAN=true`, `BUOC_MM=25`, `Z_MAX=20 mm` |
| Góc | Pan 30–150°, Tilt 60–120° |
| PWM | Chạy/tiếp cận 90/90, giới hạn Pi 90–100 |

Z theo số đo người dùng: **500 half-step = 20 mm**. Cửa sổ 0–20 mm không phải
chiều dài thanh trục 350 mm. Không tự HOME xuống dưới, không có công tắc hành
trình. Mỗi lần khởi động, đặt Z tại mốc gốc bằng tay và xác nhận Z=0 trên web.
Xác nhận không làm trục chạy. Sau khi quét giữ Z đã chọn, trả Pan/Tilt về góc nghỉ.

Ngưỡng trạm là giá trị ban đầu theo ảnh đã gửi; `da_hieu_chinh` vẫn **false**.
`chay_full.sh` cho phép lượt chạy thật với các ngưỡng hiện có bằng tùy chọn rõ
ràng; không tự đánh dấu đã đo quãng phanh. Giá trị ngưỡng đã hiệu chỉnh trên Pi
được giữ khi cập nhật.

## Triển khai: làm đúng 7 bước

**1. Giải nén vào thư mục mới trên PC**, ví dụ `D:\PBL6_FULL\PBL6_GhepTram`.
Không cần sửa đường dẫn code: các launcher lấy thư mục của chính chúng.
PC dùng PlatformIO đã có. Pi dùng lại venv đã chạy được tại
`/home/pi/Quynh_CameraBenhLa/Quynh_CameraBenhLa/.venv`.

**2. Nạp Uno:** tắt nguồn động cơ, chuyển USB Uno sang PC, mở **1_NAP_UNO.bat**.
Công cụ tự chọn FIREPHX; nếu không có lựa chọn duy nhất sẽ hiện danh sách và hỏi
cổng. Chờ `[SUCCESS]`. Bộ này đã điền thông số Z ở bảng trên.

**3. Nạp ESP32:** chuyển USB ESP32 sang PC, đóng Serial Monitor, mở
**2_NAP_ESP32.bat**. Công cụ tự chọn CP2102. Chờ `[SUCCESS]`.
Uno và ESP32 là hai project/firmware riêng.

**4. Gửi Pi:** trên Pi dừng chương trình robot đang chạy bằng Ctrl+C.
Trên PC mở **3_CAP_NHAT_PI.bat**, nhập mật khẩu SSH khi được hỏi.
Công cụ gửi toàn bộ phần Pi và tự cài tại `/home/pi/PBL6_cap_nhat`.
Nó sao lưu file bị thay tại `/home/pi/PBL6_backup_full_...`, giữ model, venv,
ảnh/dữ liệu, và giữ file camera USB hiện có nếu đã có chỉnh MJPG. Cấu hình được
hợp nhất, không tự đổi cờ hiệu chỉnh false thành true.

Token cũ được lấy từ project trước tại
`D:\Videos\PBL6_GhepTram_START_6Tram_END_ULN2003\PBL6_GhepTram` nếu tìm thấy.
Nếu không có thì tạo token cho bộ mới một lần, rồi dùng cùng token trên PC/Pi.
Token được gửi qua SSH, không in ra log. Xem file `xe_token.txt` của bộ mới để
nhập lên web.

ZIP không kèm token cá nhân, venv hay trọng số YOLO riêng. Trên Pi, model đang có
được giữ nguyên; nếu thiếu sẽ thử lấy từ project camera cũ đã biết. Nếu chuyển
sang Pi hoàn toàn mới, cần cung cấp `mo_hinh/yolo26.onnx` và cài dependencies.

**5. Mở server:** đóng server cũ nếu còn chiếm cổng 8080. Trên PC mở
**4_CHAY_SERVER.bat**, giữ cửa sổ đó mở. Nó dùng lại `.venv_server` cũ; nếu không
có thì tạo venv và cài Pillow/tzdata. Mở `http://localhost:8080`.

**6. Chạy Pi:** cắm lại Uno, ESP32, camera USB và CSI vào Pi, dùng nguồn ổn định,
đặt xe tại START. Trong terminal Pi của VS Code:

```bash
cd /home/pi/PBL6_cap_nhat
bash chay_full.sh
```

Chương trình tự reset phiên ESP32, kiểm tra Uno PING, mở camera, nạp model.
Chưa gửi RUN cho bánh cho đến khi nhận Bắt đầu chuyến từ web.

**7. Trên web:** nhập token → Kết nối → chờ xe sẵn sàng → đặt Z đúng mốc gốc bằng
tay → Xác nhận Z=0. Z quét chọn trong 0–20 mm, mặc định 0. Danh sách đủ 6 trạm:

```text
tram_01,tram_02,tram_03,tram_04,tram_05,tram_06
```

Bật nguồn động cơ và bấm **Bắt đầu chuyến**. Luồng:
START → trạm 1 chụp phải/trái và nhận diện → tự đi tiếp → ... → trạm 6 → END xanh
dương → giữ dừng và kết thúc. Không giới hạn một trạm/25 giây.
Mốc đỏ được đếm theo thứ tự, không có ID vật lý. END phải có mốc xanh dương;
không coi mất line đơn thuần là đã tới END.

## Né vật cản và lỗi

Giữ các file thuật toán né, dò line, chuyển động và động cơ của ZIP gốc.
Lớp ghép không còn ra HOLD trước thuật toán né khi gặp vật cản thông thường.
Pi tạm ngừng đếm trạm lúc ESP32 đang né/tìm lại line, đợi ảnh mới sau khi trở lại
FOLLOW_LINE rồi tiếp tục. Kiểm tra va chạm khẩn cấp, khoảng trống, kẹt encoder,
heartbeat và yêu cầu dừng của người dùng vẫn giữ.
Vật cản ngay trạm có thể che mốc khi né; thứ tự mốc và điểm dừng trên tuyến thật
cần quan sát để xác nhận.

Nếu không chạy, gửi 30 dòng cuối log trên Pi:

```bash
tail -n 30 /home/pi/PBL6_cap_nhat/log_chay_full.txt
```

`LOI XE`, `LOI CHUYEN`, `ESP32: ABORT` hoặc traceback ghi lý do cụ thể.
`throttled=0x50000` chỉ là lịch sử sụt áp/giảm xung, không báo lỗi điện áp hiện tại.

## Kiểm tra

Xem `kiem_chung/` trong bộ ZIP. Các bài kiểm tra dùng phần cứng mô phỏng, không
chứng minh xe thật đã né/chụp/dừng đúng. Có kiểm tra Pi–C++ trên host, full 6
trạm/12 ảnh/END, các trạng thái né, watchdog, dừng và firmware Uno. Nguồn, cảm
biến, góc thực và quãng phanh trên xe người dùng chưa được xác nhận bằng test máy.
