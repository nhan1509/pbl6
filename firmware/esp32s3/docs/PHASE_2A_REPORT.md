# Báo cáo Phase 2A — Hardware Diagnostics

**Build production, build bench, kiểm thử Phase 2A, Phase 1 và legacy đều PASS.** Kiểm thử linh kiện thật của Phase 2A là **PENDING_HARDWARE**. Firmware Phase 2A chưa được nạp trong phiên này.

## Những gì đã triển khai

- Profile danh nghĩa duy nhất cho bánh 65 mm, wheel track 130 mm, lookahead **100 mm**, 20 xung/vòng, bốn vị trí mắt line không cách đều, marker và phần cứng PTZ đã chỉ định. Tìm các tham chiếu lookahead, offset và 200 mm trong mã, test, cấu hình và tài liệu. Lookahead hoạt động lấy từ `LINE_SENSOR_OFFSET_MM`. Mốc lookahead cũ 200 mm chỉ xuất hiện để so sánh hình học. Hành trình Z vẫn là 200 mm.
- `n8r2_bench` chạy UART0 riêng. `n8r2` vẫn build mặc định và boot IDLE_LOCKED qua MotionPermit từ chối mọi actuator. Cả hai giữ board, pinout, toolchain khóa phiên bản, partition, USB native, schema NVS v1 và đường ghi actuator hiện có.
- Console bench chỉ cấp được quyền Drive cho đúng một lần thử một bánh. ARM hết hạn sau 5 giây. Một test dùng 1–255 tick PWM và 1–1000 ms, qua MotorCommandArbiter và MotionPermit. Tần số điện bench là 1 kHz. Các giới hạn này là lựa chọn thử bàn, cần đo ngưỡng khởi động từng bánh. STOP, DISARM và `!` thu hồi quyền; timeout tự khóa lại. Khi đang test, vòng lặp không thực thi lệnh chẩn đoán thông thường. UART có bộ đệm giới hạn, có thể bỏ log khi nghẽn.
- Line polarity bắt đầu UNSET, có thể đổi HIGH/LOW trong RAM. Phân loại đủ 16 mẫu. Offset lấy từ vị trí mắt, chỉ xuất cho mẫu line liên tục. Limit dùng pull-up và active HIGH với COM–NC. Bench không cấp quyền Pan/Tilt/Z. Sonar trigger vẫn LOW.
- Reset encoder đặt lại mốc hiển thị khi người vận hành xác nhận đứng yên, motor đã DISARM và số đếm không đổi ít nhất 500 ms. PCNT giữ số xung tích lũy và xử lý giới hạn theo HAL Phase 1. Snapshot lùi bị từ chối để tránh phép trừ qua epoch. Số mm là danh nghĩa, không có dấu chiều. Bench không ghi NVS hoặc tạo record hiệu chuẩn.

## Kết quả thực tế

| Lệnh hoặc kiểm tra | Kết quả |
|---|---|
| `pio run -d firmware/esp32s3 -e n8r2 -e n8r2_bench` | PASS hai môi trường, PlatformIO Core 6.1.18, pioarduino 55.03.33 và Arduino ESP32 Core 3.3.3. |
| `python firmware/esp32s3/test/run_host.py` | PASS. Kiểm tra partition Phase 1, GPIO, boot không kích PWM/cuộn, MotionPermit mặc định, NVS, PWM và PCNT. Phase 2A kiểm tra geometry, đủ 16 mask với cả HIGH và LOW, trọng số, limit pull-up, snapshot và reset, lệnh thiếu ARM, giới hạn PWM/thời gian, STOP và `!`, ARM/DISARM và timeout qua wrap đồng hồ. |
| `python scripts/check.py` | PASS. 14 test Python, 14 vector Serial V1, hai kiểm tra boot legacy và kiểm tra liên động Uno bench. |
| Đối chiếu image sau build | Hai `partitions.bin` giống từng byte. Production có IDLE_LOCKED và không chứa lệnh bench đã kiểm tra. Bench có `MOTOR_ARM LIFTED` và chuỗi phiên bản bench. |
| Nạp/bench Phase 2A | PENDING_HARDWARE. Log của Phase 1 xác nhận bo, COM8, Flash 8 MB và PSRAM 2 MB. |

| Môi trường | Flash app dùng / 4.063.232 byte | RAM tĩnh dùng / 327.680 byte | Kích thước firmware.bin |
|---|---:|---:|---:|
| `n8r2` | 343.363 byte (8,5%) | 21.224 byte (6,5%) | 343.760 byte |
| `n8r2_bench` | 350.507 byte (8,6%) | 22.760 byte (6,9%) | 350.912 byte |

PlatformIO báo Windows Long Path Support đang tắt và tự rút ngắn đường dẫn. Hai bản build hoàn thành. Mẫu số Flash là phân vùng ứng dụng, không phải tổng chip.

## Tệp mới và tệp cập nhật

Trong `firmware/esp32s3/`:

- Thêm `include/config/HardwareProfile.h` và `src/navigation/LinePatternClassifier.{h,cpp}`.
- Thêm `src/bench/BenchConfig.h`, `BenchMain.cpp`, `BenchConsole.{h,cpp}`, `EncoderDiagnostics.{h,cpp}` và `MotorBench.{h,cpp}` dưới cùng thư mục bench.
- Thêm `test/phase2a_test.cpp` và cập nhật `test/{run_host.py,phase1_test.cpp}`.
- Cập nhật `platformio.ini`, `include/common/Version.h`, `include/config/Calibration.h`, `src/hal/{HardwareIo.h,Esp32Hardware.h,Esp32Hardware.cpp,Sensors.h,PwmResources.cpp}` và `src/ptz/PtzOutputs.cpp`.
- Thêm [HARDWARE_PROFILE.md](HARDWARE_PROFILE.md), [BENCH_TEST_GUIDE.md](BENCH_TEST_GUIDE.md), [NAVIGATION_DESIGN.md](NAVIGATION_DESIGN.md), [ENCODER_CALIBRATION.md](ENCODER_CALIBRATION.md), [LINE_CALIBRATION.md](LINE_CALIBRATION.md), [STATION_DETECTION.md](STATION_DETECTION.md) và báo cáo này. Cập nhật [BUILD_GUIDE.md](BUILD_GUIDE.md) và [GPIO_MAPPING.md](GPIO_MAPPING.md).

Cập nhật [MIGRATION_PLAN.md](../../../MIGRATION_PLAN.md). Bộ firmware WROOM-32, Uno, giao thức Serial V1 và Pi giữ nguyên.

## Checkpoint bench

Ngắt nguồn motor khi nạp và **kê cả hai bánh khỏi mặt đất** trước khi thử motor. Từ thư mục gốc, sau khi xác định bridge UART vẫn là COM8:

```powershell
pio run -d firmware/esp32s3 -e n8r2_bench -t upload --upload-port COM8
pio device monitor -d firmware/esp32s3 -e n8r2_bench --port COM8 --baud 115200 --echo --eol LF
```

Các lệnh gồm HELP, STATUS, LINE_READ, LINE_MONITOR, LINE_POLARITY, ENCODER_READ, ENCODER_RESET, ENCODER_MONITOR, LIMIT_READ, MOTOR_ARM, MOTOR_TEST, MOTOR_DISARM, STOP và `!`. Xem cú pháp và trình tự kiểm tra từng linh kiện trong [hướng dẫn bench](BENCH_TEST_GUIDE.md).

Chờ log xác minh polarity line, pulse mỗi vòng từng bánh, ngưỡng PWM và hướng, limit NC thực tế, STOP và timeout trên bo. Gap 35 mm mép-mép, driver/mã/điện áp 24BYJ, steps/mm và Z PARK vẫn chưa xác minh. Không triển khai PID, bám line tự động, differential-drive controller, tránh vật cản, nhận diện cụm hoàn chỉnh hoặc migration Pi trong Phase 2A.
