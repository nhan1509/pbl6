> Bản chính hiện tại không dùng A2/A3/A4 và không tự HOME. Xem [BAN_CHINH_KHONG_CONG_TAC.md](BAN_CHINH_KHONG_CONG_TAC.md); mô tả limit/homing bên dưới thuộc bản cũ hoặc bản thử phụ.

> **Cập nhật: không dùng nút E-stop, A4 để trống. Giữ hai limit A2/A3, STOP phần mềm và watchdog. Ngắt đúng nguồn motor khi cần dừng bằng phần cứng.**

# Bản sửa Uno: 28BYJ-48 5V + ULN2003 + hai SG90

Tài liệu này nằm trong **toàn bộ project đã ghép bản sửa Uno**. Không cần chép thêm bản vá.
Các firmware thử là project độc lập: nạp cái nào thì nó thay firmware đang nằm trên Uno,
không có hai firmware chạy cùng lúc. Bánh xe vẫn thuộc ESP32.

## Mở project

1. Giải nén ZIP toàn bộ project vào một thư mục mới, giữ bản cũ làm dự phòng.
2. Mở thư mục `PBL6_GhepTram` có `platformio.ini` để Build/Upload firmware chính Uno.
3. Nếu chỉ thử servo, mở riêng `kiem_tra_phan_cung/thu_servo` bằng File → Open Folder.
4. Nếu chỉ thử stepper rời, mở riêng `kiem_tra_phan_cung/thu_stepper`.
5. Đóng Serial Monitor bằng Ctrl+C trước khi đổi project/nạp firmware.

## Tìm đúng file để sửa

| File | Việc của file | Hàm quan trọng |
|---|---|---|
| `arduino/dieu_khien_he_thong/chan_va_gioi_han.h` | Chân, tốc độ, bước/mm, hành trình, khóa cấu hình | Các hằng số; sửa thông số tại đây |
| `arduino/dieu_khien_he_thong/dong_co_z.h/.cpp` | Mới: phát 4 pha ULN2003, mỗi lần một half-step | `zKhoiTao()`, `zBuoc(len)` |
| `arduino/dieu_khien_he_thong/phan_camera.cpp` | Nhận lệnh, homing, tư thế, kiểm tra lỗi | `command()`, `cameraKhoiTao()`, `cameraCapNhat()`, `stopFault()` |
| `arduino/dieu_khien_he_thong/phan_camera.h` | Khai báo hàm giao tiếp với vòng chính | Không cần sửa để đổi chân |
| `arduino/dieu_khien_he_thong/dieu_khien_he_thong.ino` | `setup()` và vòng `loop()` | Đọc Serial từng ít byte rồi gọi `cameraCapNhat()` |
| `kiem_tra_phan_cung/thu_servo/src/main.cpp` | Chỉ thử SG90 rời qua lệnh tay | `xuLy()`, `setup()`, `loop()` |
| `kiem_tra_phan_cung/thu_stepper/src/main.cpp` | Chỉ thử motor bước rời qua lệnh tay | `xuLy()`, `setup()`, `loop()` |

## Chân đã thống nhất

| Đích | Uno |
|---|---|
| Pan SIG | D2 |
| Tilt SIG | D3 |
| ULN2003 IN1 / IN2 / IN3 / IN4 | D4 / D7 / D11 / D12 |
| Limit dưới NC / trên NC | A2 / A3 |

Nguồn motor 28BYJ-48 là **5V**, không dùng nguồn motor bánh xe 12V.
Hai SG90 và ULN2003 dùng nguồn ngoài đủ dòng; GND nguồn ngoài, Uno và các module nối chung.
Khi Uno dùng USB, không nối dương nguồn ngoài vào chân 5V Uno. Nguồn cho tải phải được kiểm tra
trước; sơ đồ tín hiệu không có nghĩa là nguồn hiện có chắc chắn đủ dòng.

## Thử hai servo trước — chưa chạy Z

Không cần sửa `DA_XAC_NHAN` cho bài thử này. Bài thử không chạy homing và không phát tín hiệu Z.

1. Tắt/rút các nguồn trước khi đổi dây. Rút nguồn ULN2003. Tháo camera/tải và tay đòn servo
   nếu chưa biết vị trí tâm, tránh servo giật về góc lệnh lần đầu.
2. Đấu SG90 Pan: SIG D2, dương nguồn 5V riêng, âm về GND chung. Đầu tiên chỉ nối một servo.
3. Trong VS Code: **File → Open Folder → chọn `kiem_tra_phan_cung/thu_servo`**.
   Đây là project PlatformIO riêng, không phải project gốc.
4. Build → Upload → Monitor (115200). Firmware không tự quay lúc vừa nạp.
5. Gõ từng dòng rồi Enter:

```text
PING
PAN 90
PAN 85
PAN 95
PAN 90
OFF
```

`PING` trả `PONG THU_SERVO`. Lệnh góc trả `DA_NHAN_GOC_LENH_KHONG_PHAI_GOC_DO`.
Chờ quan sát servo hết chuyển động trước khi nhập góc kế tiếp. Bài thử chỉ nhận góc 80–100°.
`OFF` ngừng xung, không cắt nguồn; chỉ dùng lúc servo rời, không đỡ camera/tải.
Tắt nguồn trước khi đổi dây. Thử Tilt với SIG D3, thay `PAN` bằng `TILT` trong các dòng trên.
Sau khi từng con ổn mới thử cả hai trên cùng nguồn; kiểm tra rung, kẹt và reset Uno.

## Thử motor bước rời — không mang tải Z

**Tháo motor khỏi vít me/cơ cấu nâng**, rút nguồn servo. Bài thử này không đọc hai limit;
không được dùng để nâng camera hay chạy trên trục Z đang mang tải.

1. Đấu D4/D7/D11/D12 tới IN1/IN2/IN3/IN4; giắc 5 dây motor cắm vào ULN2003.
2. Cấp nguồn 5V ngoài cho board, GND chung Uno.
3. Mở folder `kiem_tra_phan_cung/thu_stepper`, Build → Upload → Monitor.
4. Gõ:

```text
PING
STEP 64
STEP -64
OFF
```

Đợi `DONE THU_HALF_STEP_KHONG_PHAI_VI_TRI_DO` rồi mới gửi lệnh quay tiếp.
`STEP 64` = 64 half-step, **không phải 64 mm và không phải 64 vòng**.
Bài thử giới hạn ±256 half-step/lệnh; `STOP` ngừng bước và giữ pha,
`OFF` ngừng bước và tắt cuộn. Motor chỉ quay góc nhỏ, không tự quay cả vòng.
Nếu chỉ rung mà không quay, tắt nguồn và kiểm tra thứ tự IN/giắc/nguồn trước.

## Cách đo bước/mm dễ nhất

Xem HIEU_CHUAN_Z_DE_NHAT.md. Mở project kiem_tra_phan_cung/hieu_chuan_z, giữ motor gắn cơ cấu
nhưng tháo tải, kiểm tra hai limit, chạy từng đoạn ngắn và nhập độ dịch chuyển đã đo.
Chương trình chỉ in kết quả BUOC_MM, không tự mở khóa/ghi cấu hình bản chính.

## Bản chính: phải hiệu chuẩn trước khi cho chạy

Mở lại project gốc để Build/Upload firmware chính sau khi thử linh kiện.
Trong `chan_va_gioi_han.h`:

```cpp
constexpr bool DA_XAC_NHAN = false;
constexpr float BUOC_MM = 0.0f;
constexpr float Z_MAX = 0.0f;
```

Số 0 có nghĩa **chưa đo**, không phải thông số để chạy. Chỉ đổi sau khi xác nhận:

- Đấu dây, nguồn và cơ cấu chống tụt đã kiểm tra; không dựa riêng vào khả năng giữ của motor.
- Hai limit NC: chưa chạm LOW, nhấn HIGH; đúng giới hạn và không vướng dây.
- A4 không sử dụng, để trống. Không cần nối tắt hoặc cấp điện vào chân này.
- `DAO_CHIEU_Z`: xác nhận chiều tăng Z thực sự đi lên trước khi chạy HOME.
- `BUOC_MM`: số half-step thực tế để dịch chuyển 1 mm. Đo số half-step mỗi vòng đầu ra
  và độ tiến của cơ cấu trên mỗi vòng để ước tính ban đầu; không lấy số 400 cũ của TMC2209.
  Sau đó kiểm chứng bằng hành trình ngắn không tải với hai limit hoạt động.
  Nếu lệnh L mm nhưng đo được L_thực mm, cập nhật `BUOC_MM_mới = BUOC_MM_cũ × L / L_thực`.
- `Z_MAX`: hành trình an toàn thực đo, cách limit trên một khoảng dự phòng; tính từ vị trí home đã lùi.
- `LUI_HOME_MM`: khoảng lùi đủ nhả limit dưới, nằm trong hành trình; mặc định 2 mm chỉ là giá trị thử.
- Giới hạn góc Pan/Tilt phải phù hợp cơ khí, dây và góc servo thực tế.

Đồng bộ các giới hạn đã đo vào `cau_hinh/camera.json` trên Pi:
`z_max_mm`, `pan_min`, `pan_max`, `tilt_min`, `tilt_max`.
File JSON của Pi không được đổi trong gói này vì chưa có số đo.

28BYJ-48 có thể nâng chậm. Với cấu hình này, tốc độ lệnh danh nghĩa là
`200 / BUOC_MM` mm/s. Một lệnh bản chính có timeout 120 giây; Pi hiện đợi Uno 130 giây.
Đo thời gian thật trên tải. Nếu hành trình cần lâu hơn, phải xem xét đồng bộ timeout Uno,
`raspberry_pi/dung_chung/quan_ly_uno.py` và timeout tác vụ trong bộ điều phối;
không tự tăng riêng một phía hoặc bỏ timeout. Chưa thể khẳng định motor kéo nổi cụm camera.

Sau khi cấu hình được xác nhận, nạp bản chính và để Pi phát heartbeat trong lúc chạy lệnh.
Đừng gõ HOME/POSE bằng Monitor rồi chờ lâu: firmware sẽ dừng nếu không có HB trong 800 ms.
Luồng Pi hiện có đã gửi `0 HB` khoảng 200 ms/lần trong lúc chờ Uno.

## Giao thức bản chính giữ nguyên

| Input vào Uno | Output | Hành động |
|---|---|---|
| `1 PING` | `1 DONE PONG` | Thử kết nối; không chuyển động |
| `2 HOME` | ACK rồi DONE, hoặc ERR | Xuống limit dưới, lùi nhả limit, đặt Z=0 |
| `3 POSE z pan tilt` | ACK rồi DONE, hoặc ERR | Đặt tư thế sau HOME |
| `0 HB` | Không trả lời | Gia hạn heartbeat |
| `4 STOP` | `4 DONE`, lệnh đang chạy nhận ERR | Dừng cập nhật tư thế, mất xác nhận HOME, giữ pha Z cuối |

`z`, `pan`, `tilt` ở bảng là biến, không phải chữ nhập nguyên văn.
`DONE` xác nhận hoàn tất số bước/góc đã ra lệnh, không phải cảm biến đo vị trí thật.
Sau STOP/lỗi: không tiếp tục POSE ngay; kiểm tra nguyên nhân, điều kiện an toàn rồi HOME lại.
Bản hiện tại không đọc nút E-stop; lệnh STOP và lỗi phần mềm vẫn yêu cầu Home lại. HOME lúc một limit đang HIGH sẽ bị từ chối
vì chưa phân biệt được đang chạm hay đứt dây; cần kiểm tra/giải phóng bằng quy trình cơ khí an toàn.

## Thay đổi so với bản cũ

- Bỏ STEP/DIR/EN; thay 4 pha half-step cho ULN2003 trong module Z riêng.
- Bỏ giả định 400 bước/mm của driver cũ; bắt buộc xác nhận bước/mm và hành trình.
- Giữ chân Pan/Tilt, giao thức, vòng Serial và API hàm để ghép Pi thuận tiện.
- Chốt lỗi sau STOP/heartbeat/hai limit, yêu cầu HOME lại trước POSE.
- Thêm hai project thử rời; không cần mở khóa bản chính để thử linh kiện.
- Không có vòng lặp chờ motor chạy xong; mỗi `loop()` vẫn đọc Serial và cập nhật bảo vệ.

## Đã kiểm tra và giới hạn kiểm tra

Đã kiểm tra bằng C++ trên máy tính với mô phỏng Arduino/Servo: cấu hình khóa mặc định,
PING, chuỗi half-step thuận/nghịch, HOME, POSE, BUSY, STOP, yêu cầu HOME lại,
heartbeat timeout, limit trên và xác nhận A4 không ảnh hưởng khi để trống; hành vi hai chương trình thử.
Chưa biên dịch bằng toolchain AVR/PlatformIO tại môi trường này và chưa thử phần cứng thật.
M cần Build bằng PlatformIO trên laptop để xác nhận toolchain, thư viện và dung lượng Uno.
Không coi kiểm tra trên máy tính là chứng minh cơ khí nâng đúng hoặc đủ mô-men.

Tham khảo thư viện Servo chính thức:
https://github.com/arduino-libraries/Servo
Datasheet motor 28BYJ-48 5V (thông số tham khảo; kiểm tra đúng lô motor thực tế):
https://s3.amazonaws.com/snapeda/datasheet/STEP_MOTOR_5V_%2828BYJ-48-5V%29_mikroElektronika.pdf
