# Phase 9.2 — Firmware PTZ trên ESP32-S3

Đây là báo cáo lịch sử. Profile hiện nay dùng [điều khiển không tải](PTZ_MANUAL.md) với JSONL v1.1.

## Phạm vi và kết quả kiểm tra repo

Dự án chính là [firmware/esp32s3](../platformio.ini). Đã rà cây thư mục firmware, edge, contracts,
simulation, tests, scripts, tài liệu, deployment, backend và web trước khi tích hợp. main.cpp gọi
initializeFirmware và runFirmware trong core/Firmware.cpp. BootSequence đưa L298N về LOW, servo về
input, bốn pha Z về LOW rồi đọc cấu hình và khởi tạo HAL. MotorCommandArbiter vẫn là đường duy nhất
đến MotorDriver. DriveController giữ quyền chuyển động xe. PCNT nhận xung encoder, USB Serial/JTAG
và MotionLink xử lý V1, UART0 dành cho log. Thuật toán Phase 6, GPIO xe, firmware Uno và project
esp32_navigation không thay đổi.

Đã thêm môi trường n8r2_ptz trong cùng dự án. Profile này kế thừa n8r2, không bật các cờ thử xe
nâng bánh hay chạy thực địa. Các profile cũ không bật bộ phân luồng JSONL. Mạch PTZ chỉ được có
**một** bộ điều khiển. Không nối đồng thời Uno và S3 vào tín hiệu cơ cấu.

[Profile mô phỏng](../../../docs/PHASE9_1_PTZ.md) và profile phần cứng dùng chung PTZStateMachine.
Hai backend tách biệt. Cấu hình mặc định không xác minh phần cứng, nên PTZ báo FAULT/LOCKED và
không thể mở bằng lệnh USB. Điều này không chặn vòng điều khiển xe.

## GPIO đã duyệt cho firmware

Nguồn duy nhất là [BoardPins.h](../include/config/BoardPins.h). Bảng dưới đây dùng số GPIO,
không phải số thứ tự chân module. Xác nhận phần mềm không chứng minh dây trên bo thật.

| Chức năng | Đề xuất ban đầu | S3 được duyệt | Xung đột hoặc lý do |
| --- | --- | --- | --- |
| L298N ENA, IN1, IN2 | 25, 26, 27 | 4, 5, 6 | GPIO25 không tồn tại trên S3, 26/27 thuộc bus bộ nhớ |
| L298N ENB, IN3, IN4 | 33, 18, 19 | 7, 8, 9 | 33 không ra header, 18 sonar, 19 USB D− |
| Line L2, L1, R1, R2 | Giữ nguyên | 10, 11, 12, 13 | Dành cho bốn mắt line kể cả trong profile driveOnly |
| Sonar trước, trái, phải | Giữ nguyên | 14/15, 16/17, 18/21 | Mỗi cặp TRIG/ECHO |
| Encoder trái, phải | Giữ nguyên | 39, 40 | PCNT, tránh dùng JTAG ngoài |
| Pan, Tilt | 16, 17 | 1, 2 | Tránh sonar trái |
| ULN2003 IN1–IN4 | 12, 13, 14, 15 | 35, 36, 37, 47 | Tránh line và sonar trước |
| Z_MIN, Z_MAX | 10, 11 | 41, 42 | Tránh line, không dùng JTAG ngoài |
| USB D−/D+, UART0 TX/RX | Giữ nguyên | 19/20, 43/44 | Cổng Pi và debug riêng |
| RGB v1.1, dự phòng | Giữ nguyên | 38, 48 | Không cấp phát |
| Strap | Không dùng | 0, 3, 45, 46 | Giữ cấu hình boot |

Bảng 25/26/27, 33/18/19 nằm trong [baseline WROOM-32](../../../docs/hardware_pinout.md).
Đối chiếu [DevKitC-1 v1.1 và header](https://docs.espressif.com/projects/esp-idf/en/v5.0.3/esp32s3/hw-reference/esp32s3/user-guide-devkitc-1.html),
[datasheet WROOM-1](https://www.espressif.com/sites/default/files/documentation/esp32-s3-wroom-1_wroom-1u_datasheet_en.pdf)
và [hạn chế GPIO của S3](https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-reference/peripherals/gpio.html).
N8R2 dự kiến flash Quad 8 MiB và PSRAM Quad 2 MiB, cho phép dùng 35–37 ở header của thiết kế tham chiếu.
Không áp dụng cho module Octal chiếm các chân này. Trước khi đấu phải đọc nhãn module, revision,
kiểm tra header thực, dây nối, mức điện và các mạch phụ trên bo. Chưa có kiểm tra trực tiếp.

## Cấu trúc và tệp

Đường dẫn bên dưới tính từ firmware/esp32s3 trừ khi ghi rõ gốc repo.

| Tệp mới | Vai trò |
| --- | --- |
| include/config/PTZConfig.h | Settings v1, cấu hình đã lắp, điều kiện khóa |
| src/ptz/PTZStateMachine.h | Tách máy trạng thái từ PTZSimulation.h để chia sẻ |
| src/ptz/Axes.h | Hai instance ServoController, ZAxisController, LimitSwitchManager, HomingManager |
| src/ptz/PTZController.h | Phối hợp trục, timeout, OutputPermit, trạng thái và lỗi |
| src/ptz/PTZProtocol.h | PTZProtocol, LineRouter, PTZCommandHandler và PTZTelemetry |
| test/phase92_test.cpp | HAL giả và đồng hồ microsecond xác định |
| docs/PHASE9_2_REPORT.md | Báo cáo này |
| Từ gốc repo, edge/src/pbl6_edge/ptz/jsonl.py | Codec Pi, hàng đợi tùy chọn |
| Từ gốc repo, contracts/ptz_jsonl_v1.md và tests/contract/ptz_jsonl_v1.jsonl, test_ptz_jsonl.py trong tests/contract | Contract, vector và test |

Tệp sửa gồm platformio.ini, include/config/HardwareProfile.h, src/core/Firmware.cpp,
src/communication/MotionLink.h và .cpp, src/hal/Esp32Hardware.h và .cpp, src/hal/PwmResources.h
và .cpp, src/ptz/PtzOutputs.h và .cpp, src/ptz/PTZSimulation.h, test/run_host.py, test/phase4_test.cpp,
docs/GPIO_MAPPING.md và docs/HARDWARE_PROFILE.md. Từ gốc repo có README.md,
edge/src/pbl6_edge/communication/serial_service.py và edge/tests/test_phase5_serial.py.

## Điều khiển, quyền và thời gian

- LEDC 0/1 trên timer 0 dành cho bánh xe. Servo dùng 2/3 trên timer 1, 14 bit, tần số chung
  cấu hình được. PwmResources kiểm tra tương thích. Xem [LEDC của S3](https://docs.espressif.com/projects/esp-idf/en/latest/esp32s3/api-reference/peripherals/ledc.html).
  Hai góc đích độc lập. Xung nội suy riêng từ min đến trung tính và từ trung tính tới max.
  Lệnh đầu gửi trung tính đã hiệu chuẩn, sau đó mỗi kỳ thay đổi theo tốc độ đặt. Không biết góc
  cơ ban đầu nên lần nhận xung đầu vẫn có thể giật. Không tự gửi xung khi boot.
- StepperDriver hiện có đóng vai trò driver ULN2003. Bit thấp là IN1, thứ tự mask 1,3,2,6,4,12,8,9.
  Đảo chiều bằng cách đảo chỉ số. Mỗi tick nhiều nhất một half-step. Tốc độ giới hạn bởi speed,
  minStepUs và căn bậc hai của 2 × acceleration × số bước nhỏ hơn giữa quãng tăng tốc và phần còn lại.
  Trễ vòng lặp không gây phát dồn. Khi đứng yên có thể giữ pha cuối, cần kiểm tra nhiệt và dòng.
- Điều khiển xe được tick trước khi xử lý byte, RX tối đa 64 byte mỗi vòng. Kiểm tra limit trước và
  sau xử lý lệnh, sau đó mới tick PTZ. TX không chờ và mỗi lần ghi tối đa 64 byte. Không thêm task
  chờ hoặc vòng lặp chạy tới đích. Chưa đo jitter trên bo. Không có phản hồi góc hoặc encoder Z.
- [JSONL v1, ACK, sự kiện, mã lỗi và timeout](../../../contracts/ptz_jsonl_v1.md).
  Mất liên lạc thu hồi quyền. V1 E_STOP có callback ngắt đầu chụp. Cổng USB do SerialService sở hữu.
  Profile PTZ không bật mặc định trong ứng dụng Pi, không tự khởi chạy chuyến hoặc phiên chụp.

### Chuyển trạng thái

| Từ | Điều kiện | Đến |
| --- | --- | --- |
| BOOT | Boot và cấu hình đạt | UNHOMED |
| BOOT | Thiếu xác minh hoặc lỗi khởi tạo | FAULT |
| UNHOMED, READY, POSITION_REACHED | HOME, limit ổn định, MAX nhả | HOMING |
| HOMING | Tái tiếp cận thành công | READY |
| READY, POSITION_REACHED | Lệnh trục hoặc preset hợp lệ | MOVING |
| MOVING | Mọi lệnh trục đã gửi xong | SETTLING |
| SETTLING | Hết settleUs, limit ổn định | POSITION_REACHED |
| Ngoài FAULT và ESTOP | STOP | UNHOMED |
| Ngoài ESTOP | Lỗi, timeout hoặc mất liên lạc khi đang cấp quyền | FAULT |
| Bất kỳ | Ngắt khẩn | ESTOP |
| FAULT hoặc ESTOP | CLEAR_FAULT sau kiểm tra và nhả cả hai limit | UNHOMED |

Lệnh xung đột trả BUSY. Cả ba trục đều yêu cầu home trước chuyển động bình thường.
STOP và lỗi nhả PWM, đưa pha Z về LOW, hủy mốc. Thất bại khi đưa về an toàn báo OUTPUT_IO.
Phải có khả năng giữ tải cơ khí khi mất điện. Không clear nếu cấu hình boot không hợp lệ.

### Homing và công tắc

1. UNHOMED → HOMING. Kiểm tra trạng thái raw và ổn định. Cả hai tác động gây FAULT.
   Nếu MAX đang tác động lúc bắt đầu, từ chối để kiểm tra dây và cơ cấu.
2. Nếu MIN đã tác động, Z_MIN_DETECTED → BACKOFF hướng lên với khoảng nhả hữu hạn.
   MIN không nhả báo MIN_STUCK_OR_OPEN. Sau nhả lần đầu đi vào HOMING_APPROACH.
3. HOMING_APPROACH đi xuống. Bất kỳ thay đổi raw nào cũng chặn phát bước ngay trong lần lấy mẫu.
   Khi MIN ổn định, chuyển Z_MIN_DETECTED → BACKOFF, sau đó SLOW_REAPPROACH.
4. Chỉ đặt 0 mm và HOMED khi MIN tác động ổn định lần cuối. Giới hạn toàn chuỗi bằng maxHomeSteps
   và homeTimeoutUs. Lỗi phải kiểm tra, clear và home lại.
5. Bình thường chỉ được rời công tắc ở đầu tương ứng trong phạm vi nhả. Không phát thêm bước
   vào công tắc đang tác động. NC đứt dây biểu hiện như công tắc mở. Một đầu vào số hai dây
   không thể phân biệt chắc chắn hai trường hợp, kể cả tại lần chạm cuối. Nếu cần phân biệt
   phải bổ sung giám sát điện độc lập. NO không tự phát hiện dây đứt.

## Kết quả build và kiểm thử phần mềm

Chạy từ gốc repo trên Windows, PlatformIO Core 6.1.18, pioarduino 55.03.33, Arduino-ESP32 3.3.3,
Xtensa 14.2.0+20250730, target esp32-s3-devkitc1-n8r2. Lần đầu cập nhật phụ thuộc Python thất bại.
Lần chạy đạt dùng cache uv hiện có. Chỉ đặt UV_OFFLINE khi máy đã có đủ package trong cache.
PlatformIO tự rút ngắn đường dẫn include do Windows Long Paths đang tắt.

```powershell
$env:UV_OFFLINE = "1"
pio run -d firmware/esp32s3 -e n8r2_ptz -e n8r2 -e n8r2_pwm_field
python firmware/esp32s3/test/run_host.py
.venv/Scripts/python scripts/check.py
```

| Environment | Status | Duration | RAM / 327680 byte | Flash / 4063232 byte |
| --- | --- | --- | --- | --- |
| n8r2 | SUCCESS | 00:02:36.982 | 26960 | 365087 |
| n8r2_ptz | SUCCESS | 00:02:31.040 | 31352 | 374915 |
| n8r2_pwm_field | SUCCESS | 00:01:38.336 | 26968 | 365091 |

Kết quả PlatformIO `3 succeeded in 00:06:46.358`. File PTZ sinh tại
`firmware/esp32s3/.pio/build/n8r2_ptz/firmware.bin`. Dung lượng flash tính theo phân vùng app.

| Bộ kiểm thử | Kết quả |
| --- | --- |
| Python edge, contract, integration | 74 + 8 + 32 = 114 đạt |
| Codec | 27 vector Serial V1 đạt, 10 lệnh mẫu JSONL qua cả Pi và C++ |
| Native S3 | Layout, Phase 1, 2A, 4 và 9.2 đạt |
| Native dự án cũ | Boot, pin và Arduino bench interlock đạt |

Test PTZ dùng HAL giả cho cả hai chiều half-step, ramp, servo, homing từ MIN hoặc giữa hành trình,
giới hạn, timeout, lỗi, khóa thiếu hiệu chuẩn, JSON sai, ID trùng, sequence, hủy và hoàn thành.
Test Phase 4 kiểm tra callback E_STOP. Test Pi kiểm tra chia cổng khi chỉ đọc.
Chưa upload, chưa chạy trên bo và chưa có số liệu trễ thời gian thực.

## Cấu hình và kiểm tra vật lý dành cho Phase 9.3

[Settings v1](../include/config/PTZConfig.h) được biên dịch cùng firmware, tách khỏi NVS v1.
Ví dụ khóa an toàn là `inline constexpr Settings installed{};`. Ví dụ có số chỉ dùng với mock
nằm trong fixture() của [test native](../test/phase92_test.cpp). Không sao chép giá trị mock lên xe.

| Nhóm | Trường cần đo và ghi |
| --- | --- |
| pan, tilt | minimum, neutral, maximum theo độ, degreesPerSecond, pulse theo thứ tự minUs, maxUs, parkUs |
| PWM và thời gian | pwmHz, servoPeriodUs, settleUs, debounceUs, linkTimeoutUs, moveTimeoutUs, homeTimeoutUs |
| Cơ khí Z | travelMm tối đa 150, stepsPerMm, backoffMm, reversed |
| Chuyển động Z | minStepUs, speed, approachSpeed, slowSpeed theo half-step/s, acceleration theo half-step/s², maxHomeSteps |
| Công tắc | lower và upper có Pull::Up hoặc Pull::Down, nc true cho NC, false cho NO |
| Điều kiện mở | wiringVerified, powerVerified, limitsVerified, mechanicallySafeOnRelease, calibrated đều cần bằng chứng và xác nhận |

### Điện và đấu nối

1. Ngắt nguồn, cố định tải Z bằng cơ khí, tháo tải khi kiểm tra lần đầu. Đối chiếu bảng GPIO,
   kiểm tra thông mạch và không có thiết bị khác lái cùng đường tín hiệu. Không thay dây nguồn
   trước khi biết điện áp pin, bộ hạ áp, dòng đỉnh và giới hạn dây, đầu nối.
2. GPIO servo chỉ nối tín hiệu. GPIO Z tới IN1–IN4, cuộn động cơ tới driver đúng thứ tự đã kiểm tra.
   Dùng nguồn ổn áp ngoài đúng điện áp từng linh kiện, tách nhánh servo và stepper khi có thể,
   chung GND tín hiệu, không cấp ngược USB, không đưa 5 V vào GPIO. Không mặc định regulator 5 V đủ tải.
3. Kiểm tra dòng đồng thời, dòng đỉnh servo, nhiệt driver, sụt áp và reset. Chọn cầu chì đầu nguồn
   và từng nhánh theo tiết diện dây, đầu nối, dòng đo và khả năng ngắt. Kiểm tra bảo vệ ngược cực,
   quá dòng, tụ gốm cục bộ và tụ dự trữ gần tải theo đo đạc. Xác minh COM và diode kẹp của module
   theo [datasheet ULN2003A](https://www.ti.com/lit/ds/symlink/uln2003a.pdf), cùng khả năng nhận
   logic 3,3 V ở dòng thực. Tham khảo [nguồn và tụ cho servo](https://learn.adafruit.com/adafruit-16-channel-servo-driver-with-raspberry-pi?view=all).
4. Đo COM–NC/NO khi nhả, nhấn và tháo dây. Pull-up dùng tiếp điểm nối GND, pull-down dùng 3,3 V.
   NC với pull-up tác động HIGH, NC với pull-down tác động LOW. NO đảo lại. Boot cũ khởi tạo
   pull-up, profile hợp lệ cấu hình lại trước khi cấp quyền. Kiểm tra trạng thái trong cả reset.
5. Xác minh watchdog, ngắt nguồn độc lập, chống rơi và interlock trước bất kỳ chuyển động nào.
   Không dựa vào phần mềm để giữ tải. Không nối tải nếu chưa kiểm chứng driver và hai limit.

### Hiệu chuẩn và nghiệm thu tiếp theo

Sau khi xác minh điện và cơ khí, dùng thiết bị bench độc lập đã được duyệt để đo sơ bộ khi không tải.
Profile giao hiện tại không có chế độ jog bỏ qua khóa. Đo trung tính, biên an toàn và xung servo từng trục.
Với Z, đánh dấu vị trí đầu, đếm N half-step trên quãng ngắn có khoảng hở an toàn, đo quãng dịch chuyển
thực D mm bằng dụng cụ độc lập. Tính stepsPerMm = N / D. Lặp lại theo hai chiều ở nhiều vị trí,
đánh giá độ rơ, sai số và mất bước. TargetSteps = round(TargetPositionMM × stepsPerMm).
Không giả định 4096 bước/vòng. Chọn giới hạn mềm trong khoảng an toàn đã đo.

Trước thử tích hợp, rà soát bản ghi cấu hình, đo PWM và pha khi đầu ra chưa nối tải, xác minh hướng,
timeout và ngắt khẩn. Kiểm tra homing từ nhiều điểm, MIN đã tác động, công tắc kẹt, mất USB, reset,
lỗi tải và cơ chế giữ khi mất điện. Đo jitter vòng điều khiển, PCNT và độ trễ dừng khi có lưu lượng
serial. Chỉ sau đó đánh giá tải thực và thời gian ổn định ảnh. Phase 9.3 cần bổ sung giám sát
phản hồi nếu yêu cầu vị trí thật đã xác minh. Không có thử nghiệm vật lý trong báo cáo này.
