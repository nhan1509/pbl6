# Báo cáo Phase 1 — ESP32-S3 Foundation & HAL

06/12/2026 · PBL6 V3

Build, test host và nạp/boot trên bo **PASS**. Các phép đo tín hiệu và kiểm thử linh kiện vẫn **PENDING_HARDWARE**. Công việc dừng ở Phase 1.

## Thay đổi

- Project độc lập khóa PlatformIO Core 6.1.18, pioarduino 55.03.33 và Arduino ESP32 3.3.3, dùng board N8R2 và profile `qio_qspi`. Compile-time xác minh ESP32-S3, PSRAM Quad, flash QIO và USB CDC.
- HAL gồm L298N qua MotorCommandArbiter, line digital, hai encoder PCNT, sonar init không phát xung, servo, stepper và limit. LEDC nhóm motor dùng timer 0, channel 0–1, 10 bit. Servo dùng timer 1, channel 2–3, 14 bit và 50 Hz. Driver cấu hình LEDC bằng API ESP-IDF đi kèm Arduino Core. Gắn PWM phải có MotionPermit, và firmware Phase 1 chỉ có permit mặc định từ chối.
- Boot làm an toàn ngõ ra trước khi đọc NVS. Sau đó cấu hình các input, tạo PCNT và thử một snapshot. Firmware kết thúc tại **IDLE_LOCKED** kể cả khi có cấu hình hợp lệ. KHÔNG dùng kết quả init hoặc snapshot để kết luận cảm biến và cơ cấu đã hoạt động.
- Hai PCNT đếm cạnh lên độc lập, với bộ lọc glitch lấy từ record hợp lệ. `accum_count` và watch points ±32767 bù rollover hardware trong driver IDF. Snapshot đọc từng unit bằng API có khóa driver, không suy diễn chiều hoặc giả định hai bánh được đọc cùng thời điểm. Từ chối và chốt trạng thái `CounterExhausted` khi snapshot đến gần giới hạn signed 32-bit hoặc nhận giá trị âm. Trước vận hành dài hạn cần có giám sát snapshot định kỳ và quản lý epoch đếm ở trạng thái dừng. Host test xác minh cách tiêu thụ snapshot quanh biên, còn xác minh ngắt và rollover PCNT thật thuộc bench. [Tài liệu PCNT](https://docs.espressif.com/projects/esp-idf/en/v5.5.1/esp32s3/api-reference/peripherals/pcnt.html)
- ConfigStorage dùng NVS namespace `pbl6`, key `calibration`. Record v1 dài 112 byte, gồm magic, version và bảy nhóm hiệu chuẩn. Boot chỉ đọc. Hàm save yêu cầu gọi rõ và kiểm tra schema, hiện chưa có đường provisioning qua USB. Thiếu record báo UNCALIBRATED. Sai version, giá trị hoặc lỗi lưu trữ được phân biệt. Quy cách line và marker đến từ thiết kế đã chốt; giá trị cơ khí chưa đo để trống.
- USB native được khởi tạo cho Pi. Toàn bộ log ứng dụng boot đi qua UART0 và có đường phân cách 40 dấu gạch. JSON Lines V2, STOP, E_STOP và EVENT_ACK sẽ vào phase Serial. Firmware legacy, codec/vector V1 và Edge Pi được giữ nguyên.

## Kết quả đã chạy

| Kiểm tra | Kết quả |
|---|---|
| `pio run -d firmware/esp32s3 -e n8r2` | PASS, ESP32-S3 N8R2 8 MB Flash / 2 MB Quad PSRAM theo board definition. Xtensa 14.2.0+20250730. ESP-IDF trong image là `v5.5.1-418-gf1a1df9b2e`. |
| `python firmware/esp32s3/test/run_host.py` | PASS. GPIO hợp lệ và các ca chân trùng, chân reserve, strap, flash. Xung đột channel/pin/timer, lệch tần số nhóm PWM, schema NVS, boot khi thiếu và khi có cấu hình, lỗi init GPIO, các actuator bị khóa, snapshot PCNT qua biên và giới hạn signed. Partition test chặn lệch alignment, chồng lấn, vượt flash và size 0. |
| `python scripts/check.py` | PASS. 14 test Python, 14 vector Serial V1, hai bài kiểm tra boot legacy và một bài liên động Uno bench. |
| `esptool image-info` qua Python của PlatformIO | PASS. Bootloader và firmware ghi chip ESP32-S3, Flash 8 MB, checksum/hash hợp lệ. Header ghi DIO theo quy tắc khởi động của pioarduino cho profile QIO. SDK `qio_qspi` bật QIO và PSRAM Quad, kiểm tra bằng compile guard. [Chế độ Flash và header khởi động](https://docs.espressif.com/projects/esptool/en/latest/esp32s3/advanced-topics/spi-flash-modes.html) |
| `gen_esp32part.py` của Arduino ESP32 đọc `partitions.bin` | PASS. NVS 24 KiB tại `0x9000`, factory app 3968 KiB tại `0x10000`, core dump 64 KiB tại `0x7F0000`. App dùng một slot factory. Không triển khai OTA. |
| `pio device list` | Có bridge CH343 tại COM8 và hai cổng Bluetooth. Phiên kiểm tra ban đầu chưa nạp hoặc đọc log bo. Lần xác minh tiếp theo qua COM8 được ghi bên dưới. |

### Dung lượng bản build

| Chỉ số | Kết quả |
|---|---|
| Flash app theo PlatformIO | **343 355 / 4 063 232 byte (8,5%)** |
| RAM nội tĩnh theo PlatformIO | **21 224 / 327 680 byte (6,5%)** |
| Kích thước `firmware.bin` | **343 760 byte** |
| Flash vật lý theo header | **8 388 608 byte** |
| PSRAM | Cấu hình **2 097 152 byte Quad**. Log trên bo xác nhận **2 097 152 byte**, `psram_init=INITIALIZED`. |

Build đầu gặp lỗi pioarduino đọc `board_upload.maximum_size` dưới dạng số thập phân. Đã đổi giá trị sang 4063232 byte và build lại thành công. Windows Long Path Support đang tắt; toolchain tự rút ngắn đường dẫn và build thành công.

## Tệp đã thêm hoặc sửa

Thêm trong `firmware/esp32s3/`:

- `platformio.ini`, `partitions.csv`, `check_environment.py`.
- `include/common/Version.h`, `include/config/BoardPins.h`, `include/config/Calibration.h`.
- `src/main.cpp`, `src/core/{Firmware,BootSequence}.{h,cpp}`.
- `src/hal/HardwareIo.h`, `src/hal/{Esp32Hardware,MotorDriver,PwmResources,EncoderDriver,Sensors}.{h,cpp}`.
- `src/ptz/PtzOutputs.{h,cpp}`, `src/safety/MotionPermit.h`.
- `src/communication/SerialChannels.{h,cpp}`, `src/services/{ConfigStorage,Logger}.{h,cpp}`.
- `test/check_layout.py`, `test/phase1_test.cpp`, `test/run_host.py`.
- `docs/GPIO_MAPPING.md`, `docs/BUILD_GUIDE.md` và `docs/PHASE_1_REPORT.md`.

Cập nhật `MIGRATION_PLAN.md` để ghi các quyết định đã chốt và liên kết deliverables. `src/navigation/` và `src/tasks/` là vị trí đã chuẩn bị cho phase sau, hiện chưa có mã. Git chỉ đưa các thư mục này vào checkout khi có tệp.

## Bằng chứng nạp và boot do người dùng cung cấp

| Hạng mục | Kết quả quan sát |
|---|---|
| Nạp qua `COM8` | **PASS**. esptool nhận ESP32-S3 revision v0.2 có PSRAM tích hợp 2 MB, tự phát hiện Flash 8 MB và xác minh hash các vùng đã ghi. PlatformIO báo `SUCCESS`. |
| Boot qua UART0 ở 115200 | **PASS**. Sau power-on, firmware `3.0.0-phase1` chạy đủ sáu trạng thái từ `BOOT` đến `IDLE_LOCKED`. |
| Bộ nhớ lúc chạy | **PASS**. `flash_bytes=8388608 flash_check=OK` và `psram_bytes=2097152 psram_init=INITIALIZED psram_check=OK`. |
| Khởi tạo HAL và khóa chuyển động | Log báo `configuration=UNCALIBRATED`, `motion=LOCKED`, `pwm_attach=NOT_REQUESTED`. Các thao tác init GPIO và một snapshot PCNT trả về `OK`. |

Dòng `hardware=PENDING_HARDWARE` là thông báo cố định của self-test Phase 1. Kết quả nạp và boot ở trên được ghi từ log thực, còn việc xác nhận tín hiệu và linh kiện cần phép đo riêng.

## Còn chờ xác minh

Cần kiểm tra nhãn bo và PCB, enumeration USB native, mức ngõ ra lúc nạp/reset, và PCNT thật bằng nguồn xung. Xác nhận mức logic cảm biến, cách đấu limit, loại driver Z, trật tự cuộn và khả năng giữ tải. Chưa thực hiện PID, tránh vật cản, tự động PTZ, homing, dispatcher JSON Lines hay migration Edge Pi.

[Hướng dẫn build, nạp và monitor](BUILD_GUIDE.md) · [GPIO và điều kiện đấu nối](GPIO_MAPPING.md)
