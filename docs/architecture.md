# Kiến trúc 2.0

## Profile kiểm thử Vision Phase 1

Trên Pi 4, Camera Module 3 IMX708 kết nối CSI → `Picamera2Manager` → ảnh BGR cho OpenCV. Tiến trình `scripts/camera_test.py` thử camera độc lập, xuất preview MJPEG qua HTTP và lưu ảnh PNG cục bộ. Profile này chỉ khởi động pipeline camera. IR, sonar, phát hiện và né vật cản, PTZ, YOLO, Dashboard dự án và hai kết nối USB Serial của tiến trình edge nằm ngoài profile. Xem [hướng dẫn và checklist](implementation/vision_phase_1.md).

## Thành phần của baseline robot
```mermaid
flowchart TD
 Web -->|HTTPS| VPS[FastAPI VPS]
 VPS --> PG[(PostgreSQL)]
 Pi[Pi Mission Manager] -->|HTTPS poll + sync| VPS
 Pi --> Local[(SQLite + files)]
 Pi -->|USB serial| ESP[ESP32 Navigation]
 Pi -->|USB serial| Uno[Uno PTZ]
 Pi -->|V4L2| Cam[USB webcam]
 Pi --> AI[ Disease inference ]
 ESP --> Sensors[Line + encoder + sonar + L298N]
 Uno --> PTZ[Servo + Z + limits]
```
Pi là modular monolith: MissionManager là writer duy nhất của trạng thái chuyến; SerialTransport mỗi MCU có hàng đợi riêng; NavigationService, PTZService, CameraService, DiseaseInference, LocalStore, SyncService có interface mock. ESP32 vòng điều khiển không blocking, sonar luân phiên, motor chỉ có một arbiter; MarkerDetector không ghi motor. Uno stepper không blocking, giới hạn hành trình, báo DONE sau thời gian ổn định (servo thường không có feedback, không tuyên bố đo góc thực).
## Luồng chuyến
```mermaid
sequenceDiagram
 participant W as Web/VPS
 participant P as Pi
 participant E as ESP32
 participant U as Uno
 W->>P: START_MISSION (poll)
 P->>U: HOME / PARK
 U-->>P: DONE safe_pose
 P->>E: START
 E-->>P: START_REACHED
 E-->>P: STATION_REACHED (stopped)
 loop Each preset
 P->>U: MOVE_PTZ
 U-->>P: DONE
 P->>P: capture, infer, persist
 end
 P->>U: PARK
 U-->>P: DONE
 P->>E: RESUME
 E-->>P: END_REACHED (stopped)
 P->>P: finalize local
 P->>W: sync idempotent
```
## Trạng thái
ESP: IDLE → WAIT_START → FOLLOW_LINE → COUNT_MARKERS → CLASSIFY → AT_STATION → DEPARTING → FOLLOW_LINE; END → STOPPED. FAULT/E_STOP từ mọi trạng thái. Pi: CREATED → PREPARING → IN_PROGRESS (NAVIGATING/INSPECTING) → COMPLETED hoặc COMPLETED_WITH_ERRORS; PAUSED/FAILED/CANCELLED. Khi pause giữa cụm hoặc reset, không resume mù; yêu cầu xác minh.
## An toàn
Heartbeat Pi–MCU 500 ms, watchdog khởi tạo 1500 ms, manual lease 300 ms tại MCU (refresh 100 ms khi quyền web còn hiệu lực). Đo lại quãng dừng. ESP chỉ cho chuyển động khi Pi cấp quyền PTZ safe còn hạn; Uno chỉ MOVE khi xe đứng yên được xác nhận. Mất mạng AUTO tiếp tục, MANUAL dừng. Dừng khẩn cấp vật lý cần mạch riêng; web stop không thay thế. Khi tránh vật cản giữa cụm hoặc có khả năng đi vòng qua marker, dừng xác minh, không tự gán trạm. Không coi NO_ECHO là đường trống nếu không có bằng chứng; không dừng do một bánh có target bằng 0.
## Dữ liệu
Mission UUID, station UUID + ordinal unique trong mission, capture UUID + preset + attempt, prediction model_version, event UUID, outbox UUID. SQLite transaction lưu metadata và outbox sau khi ghi ảnh atomic; checksum SHA256; kiểm tra orphan khi boot. VPS unique ID, trùng ID khác payload trả 409. Không xóa local trước xác nhận server. Route label tùy chọn.
## Triển khai
Pi chạy systemd, udev/by-id cho serial và camera (nếu trùng ID dùng by-path). VPS HTTPS, Pi chủ động kết nối outbound, không cần discovery LAN cho MVP. Web cập nhật polling 1s; lệnh Pi poll 500ms; ảnh sync worker riêng. Không đảm bảo độ trễ internet cho safety.
