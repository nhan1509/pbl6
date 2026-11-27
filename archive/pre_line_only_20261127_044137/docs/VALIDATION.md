# Kiểm chứng refactor

## BFD-1000 5 kênh — 2026-11-27

Firmware PlatformIO trên nhánh quynh/motor-goc-pi đọc 5 mắt theo thứ tự vật lý
GPIO16, 36, 32, 39, 17. NEAR/CLP không dùng. Đây là thay đổi hành vi sau
refactor: PD lấy trung bình trọng số, pattern 5 bit, monitor/tìm line/telemetry
đều đọc đủ 5 mắt. Không thay sonar, motor, encoder hoặc frame giao thức Pi.

Đã chạy test host riêng từng translation unit với -Werror:

- PASS: toàn bộ 32 mẫu GPIO/mask, centroid và phân loại nhóm line.
- PASS: debounce độc lập 5 mắt, hướng PD và giới hạn PWM.
- PASS: mất/phục hồi line, nhận hai mắt trong tại FIND_LINE, căn tâm 00100.
- PASS: log/snapshot L5, Pi HOLD và watchdog.
- PASS: regression PWM sàn/đổi chiều/bù encoder/dừng khẩn cấp và production link.

Build ESP32 **SUCCESS**, 68,56 giây; RAM 22.464 byte (6,9%),
Flash 327.643 byte (25,0%). Chưa upload hoặc thử xe thật với BFD-1000.
Mức BLACK_LEVEL giữ HIGH như bản cũ; phải xác nhận bằng D trên phần cứng,
đổi LOW nếu module thực tế kích hoạt mức thấp. Chưa hiệu chuẩn lại PD.

## Thay đổi PWM sau refactor

Theo yêu cầu vận hành, `MIN_MOVE_PWM=90` áp dụng cho mọi đầu ra motor khác 0.
Đây là thay đổi hành vi có chủ đích sau refactor, nên kết quả parity với source
gốc bên dưới chỉ mô tả phiên refactor ban đầu, không áp dụng firmware hiện tại.
Các mức SLOW/UNKNOWN/corner/recovery và degraded đều có sàn 90; lệnh tốc độ
1–89 được nâng lên 90. PWM 0 vẫn dừng. Bù encoder/ramp cũng qua sàn đầu ra.
Đổi chiều đi qua một chu kỳ 0; không xuất PWM trong khoảng 1–89 hoặc -89–-1.
Khi PWM cap=90 làm hai đầu ra PD bị bằng nhau, bánh trong dừng để giữ hướng rẽ.

`test/test_motor_pwm` kiểm tra cả duty gọi LEDC trên mock, đầu ra/target,
khởi động, đổi chiều, bù encoder, bánh hoàn tất, mẫu line, mất line có giới hạn,
manual và dừng khẩn cấp. Runner mặc định chạy bộ test mới và production link;
các bài refactor gốc giữ nguyên dưới lựa chọn lịch sử `-LegacyRefactorChecks`.

Đã chạy bộ test hiện tại: **PASS**, kể cả production host link. Build ESP32
sau khi nâng sàn lên 90: **SUCCESS**, exit code 0, 26,22 giây;
RAM 22.392 byte (6,8%), Flash 325.067 byte (24,8%).
Chưa upload hoặc kiểm thử vận hành bản PWM mới.

## Đã chạy trên host

Ngày 2026-11-07, `test/run_host_tests.ps1` thành công bằng g++, C++11,
`-Wall -Wextra -pedantic -Werror -static`. Mỗi `.cpp` được biên dịch riêng
rồi liên kết, không dùng unity build.

| Kiểm tra | Kết quả thực tế |
| --- | --- |
| test_line | PASS: LCR, mất/phục hồi line giới hạn, PWM, snapshot |
| test_sonar | PASS: HELD/recovery, UNKNOWN bên, mép né, echo xa thật |
| test_encoder | PASS: 15 kịch bản monitor theo ngữ cảnh |
| test_safety | PASS: 15 kịch bản controller, gồm hành trình né và abort |
| Bản gốc đối chứng | PASS: controller và encoder regression độc lập |
| Original/modular parity | PASS: 7.330 snapshot trạng thái và byte log Serial trùng khớp |
| main.cpp production | PASS: toàn bộ module liên kết với setup/loop thật trên mock, không dùng macro truy cập test |

Trace gồm bốn hành trình né hoàn chỉnh, các pha chuyển động, line patterns,
NO_ECHO/fault, Serial, stall và millis wrap. So sánh trạng thái gốc được ghi
(trừ đối tượng khóa mock), từng trường sonar/monitor, bit pattern float và
log Serial tăng thêm. SHA-256 cả hai trace:

```text
5413D3BF5104AC714BEAE38FE5943592227F8A3D62E89AF6A2769C4FA0A4F80B
```

Output: `%TEMP%/pbl6-host-tests/results.json`, `trace_reference.txt` và
`trace_modular.txt`. Runner tạo lại các file này, không lưu binary vào source.
Hướng dẫn chạy nằm trong README.

## Đối chứng và khác biệt

Source gốc giữ test-only ở `test/fixtures/OriginalFirmware.h`, kèm RobotTypes.h.
SHA-256 source sau chuẩn hóa CRLF thành LF:

```text
169e86f1afd322f1a32c895e4cceaaaaab4a44d0af36468b5ac2da7ab066c4e2
```

Đã xác nhận snapshot source/types trùng file cũ trước khi gỡ entry point cũ.
Manifest lưu constants, GPIO, biến và ánh xạ hàm. Hai root test cũ trỏ tới
fixture/adapter mới; project mới tự chứa test, không phụ thuộc sketch cũ.

Không chủ đích đổi thuật toán. Thay đổi tổ chức mã, namespace, ownership,
dependency injection, vị trí function static và biên gọi hàm. Logger có API
lọc mức và Telemetry có snapshot API mới; mặc định không đổi Serial.
Parity xác nhận tập kịch bản đã chạy, không chứng minh mọi đầu vào/timing.

## Build ESP32 thực tế — 2026-11-22

Đã sửa package `framework-arduinoespressif32-libs` cài dở, thiếu package.json:
chuyển bản lỗi sang `.platformio/repair-backups` rồi cài lại từ URL trong
platformio.ini. Không đổi mã điều khiển, GPIO hoặc phiên bản framework.

Lệnh chạy tại thư mục dự án:

```powershell
& "$env:USERPROFILE\.platformio\penv\Scripts\python.exe" -m platformio run -e esp32devkit_v1
```

Kết quả: **SUCCESS**, exit code 0, 563,52 giây gồm cài dependency và build.
Platform 55.3.33, board esp32doit-devkit-v1, Arduino ESP32 3.3.3,
Xtensa GCC 14.2.0+20250730. Tất cả module production và Arduino core đã
biên dịch/liên kết, esptool tạo image thành công.

- RAM: 22.392 / 327.680 byte (6,8%).
- Flash: 324.987 / 1.310.720 byte (24,8%).
- `.pio/build/esp32devkit_v1/firmware.bin`: 325.392 byte.

Build còn warning C++ về ++/gán chuỗi trên biến volatile trong EncoderDriver;
giữ nguyên thao tác gốc để không mở rộng phạm vi sửa. Platform cũng cảnh báo
Windows Long Paths và codepage; workaround rút gọn include path đã được áp
dụng tự động, không làm build thất bại. Không thay đổi cấu hình Windows.

## Chưa thực hiện

- Chưa kiểm tra vị trí ISR trong ELF, timing pulseIn/Serial thực tế.
- Chưa upload hoặc thử motor/encoder/sonar và chạy xe thật.

## Vấn đề hiện hữu chưa sửa

- D0 không biết chiều thực/trượt bánh; PPR/đường kính/góc cần đo trên xe.
- NO_ECHO vẫn UNKNOWN: dò line hạn chế được phép theo policy, nhưng không
  xác nhận clearance né. Mất echo sau mép có thể khiến xe chờ rồi abort.
- Biên thân 37 cm/ngưỡng thấy vật phụ thuộc hình học và vị trí trục/sonar;
  chưa được chứng minh bằng thử xe thật.
- LCR=111/101 giữ quy tắc cũ, chưa có giải thuật chọn nhánh giao lộ.
- pulseIn và log vẫn có thể ảnh hưởng latency; không chuyển sang RMT/task.
- Manual giữ điều khiển trực tiếp, không thêm khóa/guard mới.

Các vấn đề này cần thay đổi thuật toán/hiệu chuẩn riêng, không được coi là
đã giải quyết chỉ nhờ tách module.
