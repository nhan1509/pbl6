# Báo cáo triển khai giai đoạn 3

Ngày 29/11/2026 · PBL6-v2

## Cấu trúc repository

```text
PBL6-v2/
├── AGENTS.md, README.md, CHANGELOG.md, .editorconfig, .gitignore, .env.example
├── SRS_v1.1.md
├── docs/implementation/                     # Báo cáo và quy ước Serial V1
├── contracts/                               # Baseline lệnh, sự kiện, lỗi, điều hướng
├── firmware/
│   ├── common/                              # Codec C++ chung cho hai bo
│   ├── esp32_navigation/{include,src,test}/
│   └── arduino_ptz/{include,src,test}/
├── edge/
│   ├── config/, models/, tests/
│   └── src/pbl6_edge/{core,communication,navigation,ptz,camera,ai,mission,storage,sync,safety}/
├── backend/{app,migrations,tests}/
├── web/{assets,components,pages,services}/
├── simulation/{mock_esp32,mock_arduino,mock_camera,mock_ai,scenarios}/
├── deployment/{raspberry_pi,server}/
├── scripts/
└── tests/{contract,integration,end_to_end}/
```

`firmware/common` chứa một nguồn xác thực frame C++ dùng chung để tránh lệch giữa hai bo. `docs/implementation` lưu kết quả và quy ước triển khai. `tests/contract/arduino_stub` cấp API GPIO giả cho kiểm thử boot host. Các thư mục dự trữ chưa có mã vẫn hiện diện trong workspace. Git chỉ lưu repo theo tệp nên các thư mục rỗng sẽ xuất hiện trong checkout khi có nội dung triển khai.

## Quyết định kiến trúc

- Chia trách nhiệm theo modular monolith, event-driven, edge-first, offline-first và contract-first. Port Python và interface C++ tạo ranh giới HAL, truyền phụ thuộc qua constructor. State machine nghiệp vụ thuộc MissionManager. Giai đoạn này hiện thực lifecycle khởi động và phiên mock.
- ESP32 khóa hai chân enable và hướng động cơ ở mức thấp, đi qua MotorCommandArbiter. Uno đặt bốn chân stepper mức thấp và để Pan/Tilt dạng input. Hai project PlatformIO chạy độc lập với Arduino framework ở 115200.
- Mặc định Python khởi động và đóng hai transport mock. Chế độ hardware chỉ chạy preflight trên Pi, kiểm tra cấu hình và quyền mở thiết bị USB. Mock webcam dùng ảnh PPM 1×1; AI dùng nhãn giả cố định.
- Baseline GPIO và thông số tuyến được giữ nguyên. `contracts/navigation.yaml` là nguồn hiệu chuẩn; các giá trị chưa đo vẫn để trống. Tuyến mô phỏng có số trạm tùy kịch bản; các mốc phát sinh từ mock, chưa kiểm tra thuật toán đọc vạch.
- C++ xác thực frame với bộ đệm 192 byte cố định. Python mã hóa và phân tích frame. Mock hiện thực bắt tay, phát lại phản hồi lệnh, giữ/gửi lại sự kiện, timeout và lỗi có thể kích hoạt trong test. Firmware hiện tại chỉ boot an toàn. Parser và chính sách phiên chưa nối vào UART thật.
- Chọn Python 3.9+ làm mức tương thích ban đầu. Dùng thư viện chuẩn cho startup simulation. PyYAML dùng cho test contract, pyserial là phụ thuộc tùy chọn cho preflight phần cứng. Phiên bản Python trên Pi triển khai cần xác nhận.

## Kiểm toán tài liệu

Đã đọc README gốc, SRS, kiến trúc, pinout, Serial, API, kế hoạch kiểm thử và bốn YAML contract. Bản SRS ở thư mục gốc có cùng nội dung với `docs/SRS.md`.

| Chủ đề | Phát hiện | Đề xuất |
|---|---|---|
| GPIO | Các nguồn thống nhất; pin mỗi MCU không trùng. HIGH là mức đen ban đầu trong YAML. | Xác nhận polarity line, pull-up encoder, hạ mức ECHO và ENA/ENB pull-down theo G1/G2. |
| Trạng thái ESP32 | Kiến trúc có `WAIT_START` và `E_STOP`. Danh sách Navigation trong SRS có `AVOID_OBSTACLE`, `RECOVER_LINE` và `FAULT`, thiếu hai trạng thái trên. Robot trong SRS dùng `EMERGENCY_STOP`. | Chốt bảng chuyển trạng thái ESP32 và mapping trạng thái an toàn cho telemetry robot. |
| Phản hồi Serial | Serial yêu cầu `boot_id` nhưng DONE trong YAML mới có `command_id`. KIND, cách phản chiếu NAME và trường trả về để chứng minh `safe_pose` hoặc `stopped` chưa được định nghĩa đầy đủ. | Dùng quy ước mock để kiểm thử. Chốt schema phản hồi và các giá trị liên động trước khi nối UART thật. |
| Permit và watchdog | Kiến trúc yêu cầu quyền PTZ safe có hạn và xác nhận xe đứng yên. HEARTBEAT mới có `motion_permit`, chưa quy định TTL, nguồn bằng chứng hoặc điều kiện hết hạn. | Chốt thông tin tối thiểu ở từng MCU, đồng hồ monotonic, thứ tự ưu tiên STOP/E_STOP và chế độ fail-closed. |
| Sự kiện nghiệp vụ | Serial mô tả token chuyến cho EVENT; `FAULT` và `TELEMETRY` trong YAML thiếu token. Chính sách gửi lại mô tả rõ cho sự kiện trạm, còn START/END và sự kiện ngoài chuyến chưa rõ. | Ghi schema và mức đảm bảo theo từng event; xác định sự kiện nào cần lưu bền vững và ACK trước RESUME. |
| Điều khiển từ xa | SRS có chuyển AUTO/MANUAL, hủy, pause/resume và mở khóa có xác nhận sau emergency stop. Serial YAML có STOP, E_STOP, RESUME nhưng còn thiếu semantics cho việc đổi mode và mở khóa. | Chốt ánh xạ hành vi và trách nhiệm từng tầng; tách việc mở khóa E_STOP khỏi HELLO và resume. |
| API | OpenAPI mới mô tả UUID, hạn hiệu lực, auth, idempotency và checksum ở mức tóm tắt. Body JSON mở; thiếu schema lỗi, phản hồi và định dạng upload ảnh. | Chốt request/response, cơ chế upload, lỗi trùng ID, enum và trường bắt buộc trước backend. |
| Hiệu chuẩn | SRS yêu cầu mm/xung từng bánh và thời gian/quãng đường tìm START/END. YAML để `encoder_mm_per_pulse` dạng null và mới có trần toàn chuyến. | Chốt hình dạng cấu hình theo từng bánh, giới hạn tìm START/END, rồi điền số đo thực tế. |

## Kết quả xác minh

Môi trường Windows PowerShell, Python 3.11.7 và g++ 15.2.0.

| Kiểm tra đã chạy | Kết quả |
|---|---|
| `pio run -d firmware/esp32_navigation` | Build thành công với Espressif 32 55.3.33, Arduino ESP32 3.3.3. PlatformIO cảnh báo Windows long paths đang tắt và tự rút ngắn đường dẫn. |
| `pio run -d firmware/arduino_ptz` | Build thành công với Atmel AVR 5.1.0, Arduino AVR 5.2.0. Boot skeleton dùng 192/2048 byte RAM và 1836/32256 byte flash. |
| `python scripts/check.py` | 14 test Python đạt. C++ host qua 14 vector Serial dùng chung, CRC chuẩn, phục hồi sau frame dở/quá dài và hai kiểm thử boot GPIO bằng Arduino stub. |
| `avr-g++ -mmcu=atmega328p -std=gnu++11 -Wall -Wextra -Werror -fsyntax-only` | Kiểm tra cú pháp thành công với translation unit khởi tạo bộ đọc frame C++. Số liệu RAM firmware boot chưa bao gồm parser và cache phiên. |
| Import package và `python -m pbl6_edge` với `PYTHONPATH=edge/src` | Import thành công; hai mock thiết bị khởi tạo và đóng phiên simulation. |
| `python -m simulation.scenarios.route --stations 2` | Quan sát được START_REACHED, hai STATION_REACHED đúng thứ tự và END_REACHED. Bộ test còn chạy các tuyến 0 và 6 trạm. |
| Hardware không đặt cổng Serial | Từ chối khởi động với mã thoát 1. |
| Contract, pin và dữ liệu nhạy cảm | YAML parse có kiểm tra key trùng; kiểm tra cấu trúc Serial, pin theo baseline, OpenAPI draft và tham số navigation. `.env`, artifact model, output build bị ignore. Quét mẫu khóa riêng, token GitHub và AWS không có kết quả. |

Lần build đầu bị sandbox chặn ghi lock cache PlatformIO. Hai bản build sau dùng cache được cấp quyền. Chương trình C++ host ban đầu thiếu DLL runtime trong môi trường test Windows. Sau khi chuyển sang link tĩnh trên Windows, toàn bộ suite chạy thành công. Các lệnh kiểm thử và build không nạp firmware và không kết nối cơ cấu thật.

## Giới hạn và việc còn mở

- Chưa chạy trên Raspberry Pi, chưa mở USB thật, chưa đo xung khi reset, điện áp, quãng phanh, jitter hay xác minh UART bootloader. Uno giữ servo ở trạng thái không phát xung; khả năng giữ tải Z và cơ chế dừng độc lập vẫn cần bench.
- Chưa xác minh loại driver Z (ULN2003 là giả định), dây và mức của limit switch, metadata artifact AI hiện có và khả năng đọc ảnh UVC.
- Giai đoạn này chưa bật chuyển động, nhận diện marker thật, PID, sonar, homing, watchdog, state machine chuyến, lưu bền vững, đồng bộ, backend hay dashboard. Pi hardware preflight chỉ kiểm tra khả năng tiếp cận cổng và tệp. Đo SRAM và stack phải lặp lại khi nối parser và cache vào Uno.
- OpenAPI test xác minh cấu trúc của bản draft theo baseline. Chưa có schema chi tiết để kiểm tra payload API.

## Lệnh chạy

Chạy từ thư mục gốc. Xem [README](../../README.md) để tạo môi trường ảo và cài g++/PlatformIO.

**Windows PowerShell**

```powershell
python -m pip install -r edge/requirements.txt
$env:PYTHONPATH = "edge/src"
$env:PBL6_MODE = "simulation"
python -m pbl6_edge
python -m simulation.scenarios.route --stations 2
python scripts/check.py
pio run -d firmware/esp32_navigation
pio run -d firmware/arduino_ptz
```

**Raspberry Pi OS**

```bash
python -m pip install -r edge/requirements.txt
export PYTHONPATH=edge/src
export PBL6_MODE=simulation
python -m pbl6_edge
python -m simulation.scenarios.route --stations 2
python scripts/check.py
```

## Đề xuất cho giai đoạn 4

1. Chốt schema điều khiển Serial, enum state và TTL/permit. Thêm C++ dispatcher không blocking, cache gọn, heartbeat/watchdog và kiểm thử reset, lỗi frame, duplicate, timeout với chuyển động khóa.
2. Qua G1/G2 trên bench trước khi cấp tải. Xác minh driver Z, limit, e-stop vật lý, nguồn, điện áp và đo mm/xung, quãng dừng, trạng thái chân khi reset.
3. Thêm logic nhận diện cụm theo encoder và state machine ESP32. Chạy G3/G4 trước khi nối luồng PTZ và chuyến. Đo RAM/stack Uno khi bổ sung parser và cache.
4. Gắn lưu sự kiện bền vững phía Pi trước EVENT_ACK. Dùng kịch bản nhiều số trạm, rút USB và khôi phục phiên để kiểm tra an toàn trước khi tích hợp backend.

## Tệp đã tạo hoặc sửa

- Sửa `README.md`. Các tệp thiết kế ban đầu trong `docs/`, `contracts/` và `SRS_v1.1.md` được giữ nguyên.
- Tệp mới của giai đoạn 3 được liệt kê dưới đây.
- `.editorconfig`
- `.env.example`
- `.gitignore`
- `AGENTS.md`
- `CHANGELOG.md`
- `backend/README.md`
- `deployment/README.md`
- `docs/implementation/phase_03_report.md`
- `docs/implementation/serial_v1_profile.md`
- `edge/config/README.md`
- `edge/models/README.md`
- `edge/pyproject.toml`
- `edge/requirements.txt`
- `edge/src/pbl6_edge/__init__.py`
- `edge/src/pbl6_edge/__main__.py`
- `edge/src/pbl6_edge/ai/ports.py`
- `edge/src/pbl6_edge/camera/ports.py`
- `edge/src/pbl6_edge/communication/frame.py`
- `edge/src/pbl6_edge/communication/hardware.py`
- `edge/src/pbl6_edge/communication/ports.py`
- `edge/src/pbl6_edge/core/application.py`
- `edge/src/pbl6_edge/core/config.py`
- `edge/src/pbl6_edge/core/device_simulator.py`
- `edge/src/pbl6_edge/core/ports.py`
- `edge/src/pbl6_edge/mission/ports.py`
- `edge/src/pbl6_edge/navigation/ports.py`
- `edge/src/pbl6_edge/ptz/ports.py`
- `edge/src/pbl6_edge/safety/ports.py`
- `edge/src/pbl6_edge/storage/ports.py`
- `edge/src/pbl6_edge/sync/ports.py`
- `edge/tests/test_startup.py`
- `firmware/arduino_ptz/include/board_config.h`
- `firmware/arduino_ptz/platformio.ini`
- `firmware/arduino_ptz/src/communication/serial_frame.h`
- `firmware/arduino_ptz/src/control/ptz.h`
- `firmware/arduino_ptz/src/drivers/actuators.h`
- `firmware/arduino_ptz/src/main.cpp`
- `firmware/arduino_ptz/src/safety/limit_switches.h`
- `firmware/arduino_ptz/test/README.md`
- `firmware/common/serial_frame.h`
- `firmware/esp32_navigation/include/board_config.h`
- `firmware/esp32_navigation/platformio.ini`
- `firmware/esp32_navigation/src/communication/serial_frame.h`
- `firmware/esp32_navigation/src/control/motor_command_arbiter.h`
- `firmware/esp32_navigation/src/drivers/motor_driver.h`
- `firmware/esp32_navigation/src/drivers/sensors.h`
- `firmware/esp32_navigation/src/main.cpp`
- `firmware/esp32_navigation/src/navigation/navigation.h`
- `firmware/esp32_navigation/src/safety/motion_permit.h`
- `firmware/esp32_navigation/test/README.md`
- `scripts/check.py`
- `simulation/mock_ai/inference.py`
- `simulation/mock_arduino/device.py`
- `simulation/mock_camera/camera.py`
- `simulation/mock_esp32/device.py`
- `simulation/scenarios/route.py`
- `tests/contract/arduino_stub/Arduino.h`
- `tests/contract/arduino_stub/driver/gpio.h`
- `tests/contract/firmware_boot.cpp`
- `tests/contract/serial_native.cpp`
- `tests/contract/serial_vectors.tsv`
- `tests/contract/test_contracts.py`
- `tests/contract/test_serial.py`
- `tests/integration/test_simulation.py`
- `web/README.md`
