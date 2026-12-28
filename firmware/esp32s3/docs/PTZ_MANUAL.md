# Điều khiển Pan và Z trên ESP32-S3 N8R2

Profile `n8r2_ptz` trong firmware chính hỗ trợ điều khiển thủ công khi đã tháo tải.
Giữ nguyên Pan GPIO1, GPIO2 để trống, IN1–4 GPIO35/36/37/47, MIN GPIO41, MAX GPIO42.
Hai công tắc COM–NC dùng pull-up, HIGH khi nhấn hoặc hở dây. Giữ nguồn bánh xe tắt.
Boot và arm đều chưa phát xung. Dùng nguồn cơ cấu đã kiểm tra, chung GND và chuẩn bị ngắt nguồn khi cần.

## Nạp và mở CLI

Từ thư mục gốc trong PowerShell, đóng monitor rồi xem cổng bằng `pio device list`.
Ví dụ dưới dùng COM8 của cầu USB–UART để nạp. Thay bằng cổng thực tế.
Cắm cổng USB Native của S3 để điều khiển. CLI tự tìm một thiết bị 303A:1001.
Nếu có nhiều thiết bị, thêm `--port COM10` với số COM Native thực tế. UART0 chỉ dành cho log.

```powershell
$env:UV_OFFLINE="1"
pio run -d firmware/esp32s3 -e n8r2_ptz -t upload --upload-port COM8
& "$HOME/.platformio/penv/Scripts/python.exe" scripts/ptz_control.py
```

Gõ `arm` khi đã xác nhận không tải, nguồn và dây đúng. Nhập từng lệnh và đợi EXECUTED.
ACCEPTED là đã tiếp nhận. Có thể dừng bất kỳ lúc nào. Không cần home để thử góc hoặc bước.

| Lệnh | Tác dụng |
| --- | --- |
| `pan 60`, `pan 120` | Đặt góc Pan |
| `full 36`, `full -36` | 36 bước toàn phần như Arduino, khoảng 1 mm. Tối đa 5400 bước mỗi lệnh |
| `z 720`, `z -720` | Đi tương đối khoảng 10 mm theo chiều dương hoặc âm, tối đa 10800 half-step |
| `cycle 21600` | Đi về MAX trước, đảo khi chạm MAX/MIN, dừng sau tổng 21600 half-step |
| `cycle -21600` | Bắt đầu về MIN |
| `home` | Tìm MIN, lùi 2 mm rồi về MIN chậm |
| `mm 50`, `rel -10` | Đặt Z 50 mm tính từ MIN hoặc giảm 10 mm sau home |
| `preset 60 50` | Đặt Pan 60° và Z 50 mm sau home |
| `status` | Đọc trạng thái, giới hạn và số lần đảo |
| `stop`, `quit` | Tắt PWM, nhả cuộn dây, bỏ mốc và thu hồi arm. quit thoát CLI |
| `!` hoặc Ctrl+C | Dừng khẩn PTZ và chốt ESTOP |
| `clear` | Xóa lỗi sau khi kiểm tra nguyên nhân và nhả cả hai công tắc. Cần arm lại |

Trước HOME, `z` và `cycle` chạy theo số bước phát và nhả cuộn dây khi ổn định. Mỗi lệnh `z`
hoặc mỗi chặng `cycle` giới hạn 10800 nửa bước. Vị trí tuyệt đối chỉ có sau HOME.
Sau HOME, các lệnh Z giữ mốc và giữ điện. Lệnh bước vượt 0–10800 bị từ chối với RANGE.
CYCLE đảo ở biên phần mềm hoặc tại công tắc phù hợp với vị trí đã lấy mốc. Servo giữ PWM sau lệnh góc. Dùng stop khi xong. CLI gửi STATUS định kỳ,
mất liên lạc 1 giây làm S3 dừng. Nếu kẹt, rung mạnh hoặc đi sai chiều, ngắt nguồn cơ cấu.

Khi đã arm, S3 tạm ngưng đọc lệnh trong lúc mất tín hiệu USB SOF. Nếu SOF trở lại
trước 30 ms, phiên tiếp tục. Nếu mất liên tục từ 30 ms, S3 thu hồi quyền và chốt
`LINK_LOST`. Bộ đếm `armed_recovered` và `disconnects` trên UART0 giúp kiểm tra kết nối.
Nếu thấy `FAULT LINK_LOST`, kiểm tra cáp USB Native, nguồn và cơ cấu. Mở lại CLI nếu bị ngắt.
Khi `status` trả `MIN=0 MAX=0 stable=1`, gõ `clear`, chờ EXECUTED rồi gõ `arm`.
Không tự mở khóa hoặc phát lại lệnh khi kết nối phục hồi.

## Thử riêng Pan và Z

Đặt Z giữa hành trình khi đã ngắt nguồn, kiểm tra công tắc và chiều lắp trước khi thử.
Nhập từng dòng, chờ EXECUTED rồi mới gửi lệnh tiếp theo.
Sau status, chỉ chạy chuỗi này khi MIN=0 MAX=0 stable=1.

```text
status
arm
pan 90
pan 60
pan 120
pan 90
z 72
z -72
stop
quit
```

Pan thay đổi tối đa 2° mỗi 20 ms, tương đương 1° mỗi 10 ms.
Vị trí ban đầu chưa biết nên lần cấp PWM đầu tiên có thể đưa servo về giữa nhanh.
Hai lệnh Z thử khoảng 1 mm mỗi chiều. Không dùng số bước này làm xác nhận mốc.
Sau khi kiểm tra chiều và giới hạn, có thể dùng `arm`, `home`, `preset 60 5`, `stop`.

## So sánh với Arduino ở 10 RPM

Dùng riêng profile `n8r2_z_compare` khi đã tháo tải. Kiểm tra dây GND chung và giữ nguyên thứ tự IN1–4.
Ngắt nguồn cơ cấu khi chuyển dây hoặc nạp. Đóng chương trình đang giữ COM và kiểm tra số cổng.

```powershell
pio device list
pio run -d firmware/esp32s3 -e n8r2_z_compare -t upload --upload-port COM10
& "$HOME/.platformio/penv/Scripts/python.exe" scripts/ptz_control.py --port COM10
```

Đặt trục cách cả hai đầu ít nhất 20 mm, kiểm tra vùng chuyển động và cấp nguồn cho Z.
Nhập `status`, đợi MIN=0 MAX=0 stable=1, rồi `arm`. Thử `full 36` để kiểm tra chiều.
Nếu trục chạy êm, thử `full 360` rồi `full -360`, chờ EXECUTED sau mỗi lệnh. Kết thúc bằng `quit`.
Nếu trục kẹt hoặc rung, dùng `!` và ngắt nguồn cơ cấu. Không thử HOME khi trục chưa chạy đúng.

Bản so sánh và bản thường dùng cùng chuỗi 4 pha hai cuộn và tăng giảm tốc. Số nửa bước lẻ được giữ chính xác.
Thời gian thực tế phụ thuộc đoạn tăng giảm tốc. RPM ước tính từ thời gian phản hồi và số bước đã phát.
Quãng đường dự kiến với 360 bước toàn phần là 10 mm theo hệ số hiệu chuẩn hiện tại.
So với Arduino bằng cùng 360 bước, cùng chiều, cùng tải. Ghi lại thời gian và quãng đường thực tế của từng bo.

## Tích hợp Pi

Dùng `n8r2_mission_ptz_hold` cho nhiệm vụ với `scripts/run_app_mission_pi.sh`.
Cập nhật Pi, cấu hình tư thế phiên bản 2, firmware và ứng dụng cùng nhau.
JSONL v1 vẫn truyền trường `tilt` bằng 90 trong PRESET để tương thích định dạng.
S3 bỏ qua trường này, trả null cho vị trí Tilt và từ chối PTZ_TILT, PTZ_PAIR.
Không dùng bộ điều khiển mới với firmware cũ còn phát xung Tilt.

## Quy đổi và giới hạn

[PTZConfig.h](../include/config/PTZConfig.h) dùng 6480 bước toàn phần trên 180 mm trong khoảng 20 giây theo số đo Arduino.
[Stepper.cpp](https://github.com/arduino-libraries/Stepper/blob/master/src/Stepper.cpp) dùng bốn pha với bốn chân.
S3 chạy toàn bước hai cuộn theo chuỗi IN1+IN2 → IN2+IN3 → IN3+IN4 → IN4+IN1.
Khi căn pha hoặc còn một nửa bước, firmware dịch một nửa bước để giữ đúng vị trí.
Giữ thứ tự GPIO35/36/37/47 đến IN1/2/3/4. Lệnh `full 36` tương đương `z 72`, khoảng 1 mm.
Tốc độ chạy và tìm MIN tối đa 682 nửa bước/giây (xấp xỉ 10 RPM). Dò HOME lần cuối ở 120 nửa bước/giây.
Trong lúc tín hiệu công tắc chưa ổn định, Z tạm dừng phát bước và khởi động lại ramp.
Nếu MIN vẫn tác động sau 144 half-step lùi trong HOME hoặc 256 half-step rời MIN trong lệnh dài full, firmware chốt lỗi.
Không tăng số bước hay cố chạy tiếp khi con trượt vẫn đè công tắc.
Đỡ trục, ngắt nguồn cơ cấu, kiểm tra khả năng di chuyển và tiếp điểm NC. Xác nhận MIN đổi 0 → 1 → 0 khi nhấn rồi nhả bằng tay với nguồn động cơ đã ngắt.

Nếu Z chỉ rung, dừng bằng `stop`. Ngắt nguồn và kiểm tra lại từng dây IN1–4 cùng GND chung.
Khi đã tháo tải và trục cách xa hai đầu, có thể dùng `z 360` để quan sát chuyển động khoảng 5 mm.
Nếu trục vẫn đứng yên, không chạy HOME hoặc tăng số bước. EXECUTED chỉ xác nhận phần mềm đã phát lệnh.

Khi thử HOME, kiểm tra hướng về MIN trước bằng `full -36` lúc Z cách xa hai đầu. Lệnh HOME chỉ đặt gốc khi MIN tác động lại sau bước lùi. Nếu dừng sớm, xem HOME, MIN, MAX, thời gian và mã lỗi. Z/CYCLE steps là bộ đếm lệnh tương đối, không đo quãng đường HOME.

- `HOMED` khi còn cách MIN cho thấy cần kiểm tra tín hiệu MIN và cơ cấu chạm công tắc.
- `HOME_STEP_LIMIT` cho biết đã phát đủ 15200 nửa bước tìm MIN mà chưa hoàn tất, không tính bước lùi. Kiểm tra mất bước, tải và tỉ lệ bước/mm.
- `HOME_TIMEOUT` sau 40 giây yêu cầu kiểm tra độ ổn định tín hiệu và tốc độ thực.
- `LINK_LOST` cho biết mất liên lạc. Kiểm tra USB và nguồn trước khi chạy lại.

Chiều dương dự kiến đi về MAX theo thứ tự IN1, IN3, IN2, IN4 trong sketch Arduino.
Khi ở MAX, dùng chiều âm để rời công tắc trước khi home. Nếu đang ở MIN, dùng chiều dương.
CYCLE trước HOME giới hạn mỗi chặng 10800 half-step. Mất tín hiệu nhả sau 256 half-step khi rời công tắc sẽ gây lỗi.
Không chạy vào limit đang nhấn. Z theo mm có miền lệnh 0–150, công tắc thực vẫn ưu tiên.

Góc 0–180° là giá trị đặt danh định theo 544–2400 µs ở 50 Hz. Lệnh đầu bắt đầu từ 1472 µs.
Thử khi tháo liên kết cơ khí. Tăng dần khoảng quay từ giữa và dừng nếu chạm chặn hoặc rung.
Chưa hiệu chuẩn góc, chiều và hành trình trên S3. Không dùng với tải hoặc tự động chụp.
[JSONL v1.1](../../../contracts/ptz_jsonl_v1.md) giữ riêng quyền xe và PTZ, dùng chung USB Native.
