# PBL6-v2

[Điều khiển Pan–Z không tải trên S3](firmware/esp32s3/docs/PTZ_MANUAL.md) dùng `n8r2_ptz`, USB Native và `scripts/ptz_control.py`. Gõ `arm` rồi thử từng lệnh `pan 90`, `z 72`. Bánh xe vẫn khóa. Hai bài thử cũ bên dưới chỉ dùng cho phiên bản tương ứng.

[Phase 9.3.2 – Thử riêng Pan SG90](firmware/esp32s3/docs/PHASE9_3_2_PAN.md) dùng profile `n8r2_pan_bench` và console UART0. Không tự phát PWM khi khởi động.

[Phase 9.3.1 – Kiểm tra Z_MIN và Z_MAX](firmware/esp32s3/docs/PHASE9_3_1_LIMITS.md) đọc UART0 khi PTZ còn khóa, hướng dẫn nhấn và nhả từng công tắc, lưu kết quả JSON.

[Phase 9.2 – Firmware PTZ trên ESP32-S3](firmware/esp32s3/docs/PHASE9_2_REPORT.md) có profile `n8r2_ptz` trong cùng dự án PlatformIO. Các ngõ ra PTZ bị khóa cho tới khi có cấu hình đã xác minh.

[Phase 9.1 – Mô phỏng Pan/Tilt/Z và phiên chụp](docs/PHASE9_1_PTZ.md) chạy bằng `python scripts/ptz_simulate.py` trên host có g++ C++17. Mô phỏng dùng camera giả và không mở USB.

Robot giám sát bệnh cây cà chua. Giai đoạn 3 cung cấp hai firmware khởi động an toàn, edge Python và bộ giả lập Serial. Simulation là chế độ mặc định.

Nhánh Vision có [Phase 3 Path Tracking và Pure Pursuit offline](docs/PHASE3_PATH_TRACKING.md). CLI replay dùng PNG/JPEG và xuất hình học đường, lookahead, MotionCommand mô phỏng và benchmark.

## Thiết kế

Đọc [SRS](docs/SRS.md), [kiến trúc](docs/architecture.md), [pinout](docs/hardware_pinout.md), [Serial baseline](docs/serial_protocol.md), [OpenAPI](docs/api_contract.yaml) và [kế hoạch kiểm thử](docs/test_plan.md). Xem [quy ước Serial giai đoạn 3](docs/implementation/serial_v1_profile.md) và [báo cáo nghiệm thu](docs/implementation/phase_03_report.md). Tệp [navigation](contracts/navigation.yaml) lưu các giá trị ban đầu và những thông số còn phải hiệu chuẩn.

Robot nhận diện START, STATION và END bằng bốn mắt line và hai encoder. Số trạm được phát hiện trong chuyến. Webcam USB dành cho ảnh lá.

## Vision Phase 2

[Nhận diện line OpenCV](docs/VISION_PHASE2.md) chạy độc lập trên Pi hoặc ảnh offline. Tài liệu có cấu hình gá, lệnh kiểm thử và kết quả ba phương pháp phân ngưỡng.

## Windows PowerShell

Từ thư mục gốc repository, sử dụng Python 3.9+ và MinGW g++. Cài PlatformIO để build firmware.

```powershell
python -m venv .venv
& .\.venv\Scripts\Activate.ps1
python -m pip install -r edge/requirements.txt
$env:PYTHONPATH = "edge/src"
$env:PBL6_MODE = "simulation"
python -m pbl6_edge
python -m simulation.scenarios.route --stations 2
python scripts/check.py

pio run -d firmware/esp32_navigation
pio run -d firmware/arduino_ptz
```

Nếu PowerShell chặn script kích hoạt, chạy trực tiếp `.\.venv\Scripts\python.exe` thay cho `python`. Có thể cài package vào môi trường bằng `python -m pip install -e ./edge`.

## Raspberry Pi OS

Với profile Vision Phase 1 trên Pi 4 và Camera Module 3 CSI, xem [hướng dẫn kiểm thử camera](docs/implementation/vision_phase_1.md). Dùng `scripts/camera_test.py` để kiểm tra IMX708, xem preview LAN và đo FPS. Chạy bộ cài Phase 1 riêng để dùng Picamera2 và OpenCV của hệ thống.

Từ thư mục gốc repository, sử dụng Python 3.9+, g++ và gói venv của hệ điều hành.

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r edge/requirements.txt
export PYTHONPATH=edge/src
export PBL6_MODE=simulation
python -m pbl6_edge
python -m simulation.scenarios.route --stations 2
python scripts/check.py
```

## Preflight phần cứng trên Pi

Cài `python -m pip install './edge[hardware]'`. Đặt `PBL6_MODE=hardware`, `PBL6_ESP_PORT`, `PBL6_UNO_PORT`, `PBL6_CAMERA_DEVICE` và `PBL6_MODEL_PATH` trước khi gọi `python -m pbl6_edge`. Dùng đường dẫn thiết bị ổn định trong `/dev/serial/by-id` và `/dev/v4l/by-id`. Xem [cấu hình edge](edge/config/README.md) để dùng JSON. Preflight kiểm tra đường dẫn và mở thiết bị USB rồi đóng. Mở USB Serial có thể làm MCU reset. Chỉ chạy preflight trên bench khi đã ngắt nguồn cơ cấu.

Các lệnh build và test ở trên chỉ biên dịch hoặc chạy mock. Kiểm tra GPIO, tín hiệu reset, nguồn, mức logic, driver Z và limit switch theo pinout và Gate G1 trước khi cấp tải.
