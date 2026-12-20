# Build, nạp và xem log Phase 1

Project dùng **PlatformIO Core 6.1.18**, board `esp32-s3-devkitc1-n8r2`, pioarduino **55.03.33**, Arduino ESP32 **3.3.3** và Xtensa **14.2.0+20250730** do bản platform này khóa. Cấu hình `qio_qspi` đặt Flash Quad 8 MiB, PSRAM Quad 2 MiB. [Bản phát hành pioarduino](https://github.com/pioarduino/platform-espressif32/releases/tag/55.03.33)

## Kiểm tra từ thư mục gốc repository

```powershell
pio --version
python firmware/esp32s3/test/run_host.py
python scripts/check.py
pio run -d firmware/esp32s3 -e n8r2
```

Để build firmware chẩn đoán Phase 2A, chạy `pio run -d firmware/esp32s3 -e n8r2_bench`. Cách nạp qua COM8 và thử riêng từng linh kiện nằm trong [hướng dẫn bench](BENCH_TEST_GUIDE.md).

Test host cần Python và g++ hỗ trợ C++17. Trên Linux dùng các lệnh tương ứng với `python3` nếu môi trường không có alias `python`. File build chính ở `firmware/esp32s3/.pio/build/n8r2/firmware.bin`. Dòng Flash trong thống kê PlatformIO dùng dung lượng **phân vùng app** làm mẫu số. Bootloader và partition table được sinh cùng lần build.

## Nạp qua USB-to-UART

Ngắt nguồn hoặc tháo tải motor/servo/Z. Dùng cổng **USB-to-UART** của DevKitC-1, thường ghi **UART**. Đóng monitor trước khi nạp. Chạy `pio device list` và đối chiếu cổng xuất hiện khi rút/cắm chính bo. Thay `COM8` dưới đây bằng cổng bridge đã xác định, hoặc ví dụ `/dev/ttyUSB0` trên Linux.

```powershell
pio device list
pio run -d firmware/esp32s3 -e n8r2 -t upload --upload-port COM8
pio device monitor -d firmware/esp32s3 -e n8r2 --port COM8 --baud 115200
```

Nếu bridge không vào download mode tự động, giữ **BOOT**, bấm và nhả **RESET**, rồi nhả **BOOT** và chạy lại upload. Khi monitor mở, bấm RESET để đọc nhóm log boot. [Hướng dẫn DevKitC-1](https://docs.espressif.com/projects/esp-idf/en/v5.0.3/esp32s3/hw-reference/esp32s3/user-guide-devkitc-1.html)

## Kết quả cần xác nhận trên bo

- UART0 báo board, chip, firmware, Flash **8388608** byte, PSRAM vật lý **2097152** byte và trạng thái init. `psram_heap_bytes` là phần heap do Arduino báo, có thể khác dung lượng vật lý.
- Boot đi theo **BOOT → SAFE_OUTPUT_INIT → CONFIG_LOAD → HAL_INIT → SELF_TEST → IDLE_LOCKED**. NVS mới báo `configuration=UNCALIBRATED`; chuyển động luôn `LOCKED`, kể cả khi có record hợp lệ. Mỗi khối log có đường phân cách 40 dấu gạch.
- USB native dành cho Pi. Kiểm tra nó hiện thành cổng riêng nhưng chưa mong đợi byte phản hồi ứng dụng. JSON Lines V2 chưa triển khai. Không đưa log debug ứng dụng lên cổng native.
- Với tải còn ngắt, dùng đồng hồ hoặc logic analyzer kiểm tra ENA/ENB và bốn ngõ Z giữ LOW sau init, Pan/Tilt không có PWM, TRIG sonar không có xung. Đo riêng trong lúc reset và lúc nạp để kiểm tra mạch kéo ngoài. Giá trị `OK` trong boot log chỉ xác nhận thao tác GPIO/API hoặc một snapshot PCNT thành công.
- Sau khi xác nhận logic 3,3 V và nguồn, kiểm tra PCNT bằng bộ phát xung trên từng kênh và thử qua 32767 xung. Phase 1 chỉ đọc snapshot lúc boot và chưa có console telemetry encoder, nên phép kiểm tra xung động cần instrumentation bench hoặc debugger. Ghi thiết bị, số xung, số đếm và điều kiện thử.

Đã xác nhận nạp và boot qua UART0 trên bo theo log người dùng. Các phép đo tín hiệu và kiểm thử linh kiện vẫn **PENDING_HARDWARE**. Xem [kết quả Phase 1](PHASE_1_REPORT.md).
