# MIGRATION PLAN — ESP32-S3 N8R2

Phase 0 · 06/12/2026 · Kiểm toán và kế hoạch chuyển đổi

## Tiến độ Phase 1

Project độc lập nằm ở `firmware/esp32s3/`. Build và kiểm thử host đạt. Log người dùng cung cấp xác nhận nạp qua COM8, Flash 8 MB, PSRAM 2 MB đã khởi tạo và boot tới **IDLE_LOCKED**. Các phép đo tín hiệu và linh kiện vẫn **PENDING_HARDWARE**. USB native dành cho Pi. UART0 qua USB-to-UART dành cho upload và debug. Contract S3 dự kiến JSON Lines V2, giữ riêng STOP, E_STOP và EVENT_ACK. Kích thước line chính 30 mm, marker 80 × 30 mm và quy ước 1/2/3 vạch đã chốt cho S3. Legacy Serial V1 và firmware hai bo vẫn là baseline.

Xem [báo cáo Phase 1](firmware/esp32s3/docs/PHASE_1_REPORT.md), [GPIO đích](firmware/esp32s3/docs/GPIO_MAPPING.md) và [hướng dẫn build/nạp](firmware/esp32s3/docs/BUILD_GUIDE.md).

## Tiến độ Phase 2A

Profile S3 dùng đường kính bánh 65 mm, wheel track 130 mm và lookahead **100 mm**. Giữ GPIO, partition và toolchain. Bổ sung bench UART0 `n8r2_bench` cho line, encoder, công tắc và test từng bánh có ARM/STOP/timeout. Production `n8r2` kết thúc tại IDLE_LOCKED. Z thuộc họ 24BYJ danh nghĩa, hành trình 200 mm. Driver, điện áp và steps/mm còn chờ xác minh. Gap marker 35 mm đang được hiểu là mép-mép và chưa xác minh.

[Hồ sơ phần cứng](firmware/esp32s3/docs/HARDWARE_PROFILE.md) · [Hướng dẫn bench](firmware/esp32s3/docs/BENCH_TEST_GUIDE.md) · [Báo cáo Phase 2A](firmware/esp32s3/docs/PHASE_2A_REPORT.md)

Checkpoint Phase 2A chờ log linh kiện thật trước khi triển khai DifferentialDriveKinematics, PID, điều khiển tốc độ và điều hướng tự hành trong Phase 2B.

## Kết luận Phase 0

Repository hiện có hai chương trình khởi động, một sketch bench cho Uno và bộ giả lập Serial V1. Firmware WROOM-32 mới giữ ngõ ra bánh xe ở trạng thái vô hiệu hóa. Arduino Uno mặc định mới giữ ngõ ra PTZ ở trạng thái không phát lệnh. Sketch `uno_bench` có thể phát tín hiệu thử riêng cho từng cơ cấu, với liên động công tắc cho Z. Có thể dùng cả ba bản làm mốc hồi quy. Các thuật toán điều hướng, PTZ tự động và phiên Serial thật cần được bổ sung theo từng giai đoạn.

Pi 4 tiếp tục sở hữu nghiệp vụ chuyến, webcam UVC, suy luận YOLO, lưu cục bộ và đồng bộ. Bản workspace được kiểm toán chỉ có interface và mock cho các dịch vụ này. Thư mục `edge/models` chỉ có README. Backend, Web Dashboard và deployment có mô tả nền, chưa có ứng dụng hoặc service triển khai. Nếu các phần đó chạy từ checkout khác hoặc trên Pi/VPS, cần lấy phiên bản và cấu hình đang chạy trước kiểm thử chuyển đổi.

Hai project cũ và cấu hình V1 là mốc so sánh. Tạo project S3 độc lập sau Phase 0. Chỉ xem xét loại bỏ firmware cũ sau khi có kết quả hồi quy và bench/HIL cho S3 cùng quy trình quay lại đã thử được. Workspace hiện chưa có commit. Khi tạo baseline, lưu snapshot có kiểm tra danh sách tệp và loại các tệp cục bộ, thông tin xác thực và model khỏi Git.

## Kiểm toán repository

Đã đọc cây mã nguồn, cấu hình, hợp đồng, tài liệu và test của workspace. Không tính môi trường ảo, cache và build output là mã nguồn.

| Thành phần | Hiện trạng và bằng chứng | Việc cần làm khi chuyển đổi |
|---|---|---|
| ESP32-WROOM-32 | `firmware/esp32_navigation/src/main.cpp` kéo thấp enable và hướng motor qua MotorCommandArbiter rồi mở Serial 115200. Vòng lặp trống. HAL sensors, Navigation và MotionPermit mới là interface. | Giữ đường ghi motor duy nhất qua MotorCommandArbiter. Bổ sung LEDC, line digital, PCNT, đo sonar, PID, marker FSM và giới hạn phục hồi. |
| Arduino Uno R3 mặc định | `firmware/arduino_ptz/src/main.cpp` đặt cuộn Z LOW, Pan/Tilt và limit là input. Vòng lặp trống. Cấu hình PlatformIO tách `uno` và `uno_bench`. | Bảo toàn bất biến reset. Chuyển trách nhiệm sang PanController, TiltController, ZController và PTZManager. |
| Arduino Uno bench | `src/bench.cpp` có lệnh ký tự, servo phát chuỗi xung ngắn quanh vị trí giữa, stepper kích từng cuộn và khóa khi một trong hai NC mở. Test host xác nhận ngõ ra, chặn lệnh sai và liên động. Người dùng đã báo nạp được firmware Uno. | Giữ làm dụng cụ xác minh dây và linh kiện. Các xung thử, số bước thử và giả định NC/ULN2003 thuộc bench. S3 cần PWM phần cứng, cấu hình cơ khí đã đo và homing có giới hạn. |
| Serial firmware | `firmware/common/serial_frame.h` xác thực frame V1 với CRC-16 và bộ đệm 192 byte. Hai bản chạy mặc định chưa gắn bộ đọc vào UART và chưa có dispatcher. | Giữ codec/vector V1 để hồi quy. Thêm JSON Lines có phiên bản, parser giới hạn, cache kết quả, ACK/DONE và một bộ ghi phản hồi có ưu tiên. |
| Serial Raspberry Pi | `core/application.py` bắt tay V1 theo thứ tự ESP rồi Uno trong simulation và đóng hai transport. `communication/hardware.py` chỉ mở hai cổng `pyserial` và đường dẫn V4L2 để preflight. `core/config.py` yêu cầu hai cổng riêng. | Tạo một transport vật lý chạy liên tục và một reader duy nhất. Định tuyến phản hồi qua ID và sự kiện qua hàng đợi. Giữ hai cổng ở cấu hình legacy trong thời gian chuyển đổi. |
| Event và mô phỏng | Mock phát lại kết quả lệnh, kiểm tra phiên và gửi lại event chưa ACK. Tuyến 0, 2, 6 trạm là dữ liệu sinh sẵn. Ports mission, storage, sync, AI và camera chưa có adapter vận hành. | Giữ fixture động, thêm simulator S3 theo cùng giao diện nghiệp vụ. Bảo toàn ID sự kiện và lưu bền vững trước xác nhận tại điểm tích hợp. |
| Contract/API | YAML V1 và docs mô tả hai MCU, kiểu response chưa đầy đủ. OpenAPI là bản nháp. | Giữ V1 theo version hiện tại. Soạn contract JSON Lines S3 và vector song ngữ C++/Python trước khi cài dispatcher. Giữ nguyên API của các dịch vụ ngoài phạm vi migration. |

Các kiểm tra tự động đã chạy đều đạt. Các phần chưa có implementation hoặc chỉ có mock được ghi trong bảng. Không có phép đo cơ khí hay kết quả vận hành thực trong đợt kiểm toán.

## GPIO đích và công cụ build

Bản đề xuất có **26 GPIO chức năng** và **6 GPIO dự phòng hoặc dành riêng**. Đối chiếu danh sách yêu cầu và sơ đồ header của DevKitC-1 v1.1 cho thấy không có số chân trùng. Bảng này áp dụng cho đúng thứ tự tín hiệu và đúng module N8R2. Trong Phase 1, `BoardPins.h` sẽ là nguồn duy nhất của GPIO trong mã, kèm kiểm tra compile-time về trùng chân, các chân dành riêng và tập chân khả dụng. [Sơ đồ và biến thể DevKitC-1 v1.1](https://docs.espressif.com/projects/esp-idf/en/v5.0.3/esp32s3/hw-reference/esp32s3/user-guide-devkitc-1.html)

| Nhóm | GPIO theo thứ tự |
|---|---|
| L298N ENA, IN1, IN2, ENB, IN3, IN4 | 4, 5, 6, 7, 8, 9 |
| Line trái sang phải | 10, 11, 12, 13 |
| Sonar trước, trái, phải theo cặp TRIG/ECHO | 14/15, 16/17, 18/21 |
| Encoder trái, phải | 39, 40 |
| Servo Pan, Tilt | 1, 2 |
| Stepper IN1, IN2, IN3, IN4 | 35, 36, 37, 47 |
| Z_MIN, Z_MAX | 41, 42 |
| USB native, UART0, RGB, dự phòng | 19–20, 43–44, 38, 48 |

- N8R2 dùng Flash Quad 8 MB và PSRAM Quad 2 MB. GPIO35–37 khả dụng với bộ nhớ Quad của biến thể này. Biến thể dùng Octal PSRAM có thể chiếm các GPIO đó. PCB v1.1 dùng GPIO38 cho RGB. Đọc nhãn module và phiên bản PCB thực trước khi đi dây, kiểm tra mức logic tại thiết bị đích. [DevKitC-1 v1.1](https://docs.espressif.com/projects/esp-idf/en/v5.0.3/esp32s3/hw-reference/esp32s3/user-guide-devkitc-1.html) · [Hướng dẫn phần cứng S3](https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32s3/schematic-checklist.html)
- GPIO39–42 có chức năng JTAG ngoài. Encoder/limit sử dụng cả bốn chân này, nên giữ đường debug JTAG qua USB với cấu hình mặc định phù hợp. Kiểm tra cấu hình bo thực trước khi kết nối tín hiệu. [JTAG trên ESP32-S3](https://docs.espressif.com/projects/esp-idf/en/latest/esp32s3/api-guides/jtag-debugging/configure-other-jtag.html)
- Đã xác minh trong cache PlatformIO Core **6.1.18** có pioarduino **55.03.33**, Arduino ESP32 **3.3.3**, board ID `esp32-s3-devkitc1-n8r2`, `qio_qspi`, `BOARD_HAS_PSRAM` và Flash 8 MB. ID `esp32-s3-devkitc-1` trong cache mô tả bản N8 không PSRAM. Phase 1 khóa URL bản phát hành và chọn board ID N8R2. Kết quả build Phase 0 chỉ xác minh toolchain cho firmware cũ. [Bản phát hành pioarduino 55.03.33](https://github.com/pioarduino/platform-espressif32/releases/tag/55.03.33)
- Phase 1 xác minh routing Serial qua USB native trên GPIO19–20, bằng build và sau đó đọc trên Pi. Dành UART0 qua cổng USB-to-UART của DevKit cho kênh debug bench nếu cần. Tạo `partitions.csv` với NVS và phân vùng ứng dụng theo dung lượng 8 MB, kiểm tra alignment, không chồng lấn, tổng biên và kích thước image. Bảng `default_8MB.csv` trong framework là tham chiếu, còn layout của dự án cần được báo cáo cùng build S3.

## Chênh lệch yêu cầu cần chốt

| Điểm | Baseline hiện tại | Cách đưa vào migration |
|---|---|---|
| Quy cách marker | SRS và YAML định vạch ngang 150 × 40 mm, line chính 30 mm. | Profile S3 dùng vạch ngang 80 × 30 mm theo yêu cầu mới, line chính 30 mm. Bảo toàn quy ước 1/2/3 vạch. Xác nhận bố trí bốn mắt, mức đen, bề rộng/gap hợp lệ và quãng xác nhận hết cụm bằng lượt đo mới. Giữ profile cũ để quay lại. |
| Một cổng Serial | Legacy có hai role `esp` và `uno`, handshake `HELLO`, ACK/DONE/ERR, `E_STOP` và `EVENT_ACK`. | Danh sách JSON Lines mới có PING, STOP, RESET_FAULT và CAPTURE_DONE. Chốt tên lệnh hoặc field cho bắt tay phiên/boot, E-stop chốt lỗi và xác nhận event bền vững. CAPTURE_DONE xác nhận công việc chụp, cần giữ cơ chế riêng để ACK event đã lưu. |
| TTL và lệnh lặp | V1 có high-water mark, ACK timeout và retry cùng ID, tên lệnh gắn với role. | Chốt giới hạn frame, kiểu payload/enum, cửa sổ dedup, điều kiện cấp phiên mới, deadline tại Pi và TTL/lease theo thời gian monotonic tại MCU. Lệnh trùng trả kết quả cũ, hết hạn không thực thi. Giữ STOP/E-stop ưu tiên kể cả khi hàng đợi công việc đầy. |
| Liên động | Hai bo trao đổi qua Pi, ACK không chứng nhận xe đã dừng hoặc PTZ đã đỗ. | S3 tự xác nhận tại chỗ. Xe cần PARK hợp lệ; PTZ cần xác nhận bánh dừng từ trạng thái motor và quan sát encoder. DONE servo chỉ xác nhận setpoint đã phát và thời gian ổn định, với mức chứng cứ tương ứng. |
| Ngưỡng điều hướng và an toàn | YAML còn trống mm/xung và trần thời gian/quãng đường. Firmware chưa hiện thực watchdog, stall hay homing. | Dùng schema hiệu chuẩn mới có version và trạng thái chưa hiệu chuẩn. Cấu hình không hợp lệ phải khóa chuyển động. Lưu NVS theo lệnh rõ ràng, kiểm tra version và phục hồi cấu hình an toàn mà không bật chuyển động. |

## Xác minh phần cứng còn thiếu

`pio device list` chỉ thấy cổng Bluetooth trên máy trong phiên này. Không có phép đo phần cứng và chưa có ảnh BOM/nhãn linh kiện. Các bước sau là hạng mục cần bằng chứng bench trước khi cho phép chạy có tải.

| Hạng mục | Bằng chứng cần thu |
|---|---|
| Bo, nguồn và mức logic | Ảnh nhãn N8R2 và PCB v1.1; cổng USB native hiện trên Pi; đo rail, GND chung và mức tín hiệu. Xác nhận hạ mức ba ECHO HC-SR04 và mọi output 5 V vào S3. Đo enable motor và đầu vào driver lúc cấp nguồn, reset, nạp và mất USB. |
| Driver và cơ khí trục Z | Ảnh nhãn driver/motor, điện áp, thứ tự cuộn, bước/mm và giữ tải khi ngắt cuộn. Chọn trạng thái ngắt an toàn theo cơ khí thực. Đối chiếu giả định ULN2003 và đo hành trình hữu dụng. |
| Công tắc Z_MIN/Z_MAX | Đo COM/NC (hoặc loại thực), cực tính, trạng thái dây hở và hai đầu thực. Thử nhấn và rút dây trên bench. Đo overshoot trước khi chốt debounce, giới hạn tốc độ và trình tự homing. |
| Encoder mỗi bánh | Xác nhận một kênh, mức điện áp, pull-up, cạnh đọc, xung/vòng và mm/xung riêng từng bánh. Đo ở tốc độ thấp. PCNT đo xung, lệnh motor chỉ cung cấp chiều dự kiến. |
| Pan/Tilt, PARK và ngắt khẩn cấp | Xác nhận model servo, điện áp, dải xung, offset cơ khí, thời gian ổn định và tư thế PARK khi có tải. Xác định đường E-stop vật lý và thử ngắt độc lập MCU. |
| Line và sonar | Đo bố trí bốn mắt, polarity, mẫu line/marker mới, độ phản xạ, khoảng cách trong cụm. Đo cross-talk, tuổi dữ liệu và timeout theo chu kỳ sonar. Phân biệt NO_ECHO và OUT_OF_RANGE bằng điều kiện đo đã kiểm chứng. |

## Các giai đoạn và tiêu chí Qua

Module đích gồm `hal/`, `navigation/`, `ptz/`, `core/`, `safety/`, `communication/`, `services/`, `tasks/`, `config/`, `test/`, `docs/`. `main.cpp` chỉ khởi tạo. FreeRTOS tách đường điều khiển có deadline, điều phối sonar/PTZ không blocking và Serial có bộ đệm giới hạn. Ở mọi giai đoạn trước khi nghiệm thu safety, giữ khóa tải và chạy trên host, fake HAL hoặc bench cách ly. Cuối mỗi giai đoạn chạy build mục tiêu và test liên quan, ghi kích thước Flash/RAM, cập nhật tài liệu và liệt kê điểm chưa đo.

| Phase | Thay đổi và kết quả cần có | Điều kiện qua |
|---|---|---|
| 0 — Audit | `MIGRATION_PLAN.md`, baseline build/test, bản đồ phụ thuộc và checklist linh kiện | Kiểm kê firmware cũ, xác định ranh giới repo và các câu hỏi còn mở. |
| 1 — PlatformIO và HAL | Project S3, toolchain khóa phiên bản, `BoardPins.h`, `partitions.csv`, `GPIO_MAPPING.md`; GPIO/LEDC/PCNT cơ sở | Build S3, phát hiện trùng GPIO ở compile time, kiểm tra layout 8 MB, boot mặc định khóa. Đo 2 MB PSRAM trên bo khi kết nối được. |
| 2A — Hardware Diagnostics | Profile danh nghĩa, geometry 100 mm, console chẩn đoán, test line/encoder/limit/motor | Build production và bench, host test, thu log linh kiện thật trước Phase 2B. |
| 2B — Navigation | DifferentialDriveKinematics, PID line, tốc độ theo encoder, stall, phục hồi giới hạn và marker FSM | Fake encoder/clock kiểm tra cua, target 0, quay chậm, hết hạn, kẹt, line mất và cụm 1/2/3/4 vạch. Chỉ phát marker khi xác nhận hết cụm. |
| 3 — Sonar/avoidance | Chu kỳ luân phiên, đủ năm trạng thái hợp lệ, median, hysteresis và tránh/phục hồi có giới hạn | Kiểm thử echo muộn, mất echo, cross-talk, dữ liệu cũ, khoảng cách ngoài vùng đo và marker gián đoạn. Chỉ tránh khi có clearance đã xác nhận. |
| 4 — PTZ | PWM servo phần cứng 50 Hz, ramp, stepper FSM có giới hạn, homing bằng limit | Fake HAL và bench tách tải kiểm tra reset, limit, homing timeout, góc/đích, PARK và mất điều kiện an toàn. |
| 5 — Safety và FSM | SafetyManager, state machine, interlock, heartbeat/manual lease, task watchdog và ưu tiên stop; `STATE_MACHINE.md`, `SAFETY.md` | Fault injection cho reset, kẹt bánh, limit, sensor, tranh chấp task, timeout; xác nhận output khi lỗi và quy tắc phục hồi. |
| 6 — Serial | `SERIAL_PROTOCOL.md`, schema/version, command registry theo danh sách yêu cầu, parser JSON Lines và conformance vectors | Chốt các hành vi còn mở trước khi đổi contract; test C++/Python frame dở/quá dài, stale/duplicate, nhầm phiên, timeout và heartbeat/STOP khi queue bận. |
| 7 — Raspberry Pi | Một transport và một reader cho S3, phân phối ACK/DONE/EVENT/TELEMETRY; chọn legacy rõ trong cấu hình | Thử mock rồi Pi thật; mô phỏng USB rớt riêng với Internet rớt, camera/AI bận vẫn có heartbeat, lưu event trước ACK khi tích hợp persistence. |
| 8 — Calibration | `CALIBRATION.md`, schema NVS và quy trình đo, kiểm tra/save/reset | Giá trị có vết đo; thử dữ liệu sai, khác version, mất nguồn lúc lưu; boot fail-closed khi cấu hình thiếu/hỏng. |
| 9 — Regression và cutover | `TEST_PLAN.md`, hướng dẫn build/upload/monitor, kết quả Flash/RAM, host tests, bench/HIL và danh sách lỗi | So sánh với baseline cũ, xác minh mất USB, mất Internet, STOP/E-stop, reset, tuyến 0/2/6 trạm và cơ khí PTZ. Chạy thử rollback trước khi ngừng dùng firmware cũ. |

Điểm chuyển đổi Pi dùng cờ cấu hình rõ giữa S3 và legacy. Cấu hình mới có một đường dẫn USB ổn định. Lưu cấu hình Pi và sơ đồ dây của hai bo cũ để rollback. Đổi kết nối khi tải đã ngắt, rồi xác nhận lại boot, handshake và trạng thái an toàn trước khi cấp quyền chuyển động.

## Kết quả kiểm tra Phase 0

Các số là chỉ số của build firmware hiện tại do PlatformIO báo. Các lệnh dưới đây chạy trên Windows với Python 3.11.7. Không nạp bo trong phiên này.

| Lệnh | Kết quả |
|---|---|
| `pio run -d firmware/esp32_navigation` | PASS. Flash 289519/1310720 B, RAM 20776/327680 B. pioarduino 55.03.33, Arduino 3.3.3. Có cảnh báo Windows long paths, build thành công. |
| `pio run -d firmware/arduino_ptz -e uno -e uno_bench` | PASS, Atmel AVR 5.1.0 và Arduino AVR 5.2.0. Uno Flash 1836/32256 B, RAM 192/2048 B. Bench Flash 3308/32256 B, RAM 211/2048 B. |
| `python scripts/check.py` | PASS. 14 test Python, 14 vector Serial dùng chung, hai kiểm tra boot, một kiểm tra ngõ ra và liên động Uno bench bằng mock. |
| `python -m pbl6_edge` với `PYTHONPATH=edge/src`, `PBL6_MODE=simulation` | PASS. Bắt tay lần lượt với mock ESP32 và Uno. |
| `python -m simulation.scenarios.route --stations 2` | PASS. START, hai STATION, END theo thứ tự. Bộ test integration còn bao phủ 0 và 6 trạm. |
| `pio device list` | Chỉ có cổng Bluetooth được liệt kê. Chưa xác nhận bo S3, Uno, đường USB hay linh kiện thực tế. |

Các lệnh upload/monitor cho S3 sẽ được xác minh khi có firmware Phase 1 và bo N8R2. Baseline hiện tại có hướng dẫn [build và simulation](README.md) và [bench Uno](firmware/arduino_ptz/test/README.md).

Phase 0 kết thúc với tài liệu này. Các bước sửa firmware, contract và Pi nằm ở những phase tiếp theo.
