# Phase 9.1 – Mô phỏng Pan, Tilt và Z

## Chạy từ thư mục gốc

Cần Python 3.9+ và g++ hỗ trợ C++17 trên PATH, hoặc đặt CXX trỏ đến trình biên dịch tương thích.
Demo chỉ dùng thư viện chuẩn Python. Bộ kiểm thử đầy đủ dùng môi trường vision sẵn có của dự án.

```powershell
python scripts/ptz_simulate.py
$env:PYTHONPATH = "edge/src"
python -m unittest discover -s tests/integration -p test_ptz_sim.py -v
python scripts/check.py
```

Demo biên dịch chương trình C++ trong thư mục tạm, home rồi chụp FRONT, LEFT, CENTER, RIGHT, HIGH.
Mỗi lần chạy tạo một session mới với 5 ảnh PPM mẫu 1×1 và 5 tệp JSON trong `data/ptz_sim/`.
Mở JSON để kiểm tra station, session, thứ tự, command_id, preset, vị trí, thời gian tới đích và chụp.
Tất cả dùng `source=SIM`, `verified_physical=false`. Không mở camera, USB hay GPIO.

## Kiến trúc và phạm vi thay đổi

| Tệp mới, tính từ thư mục gốc | Trách nhiệm |
| --- | --- |
| firmware/esp32s3/src/ptz/PTZSimulation.h | PTZController điều phối PanServoController, TiltServoController, ZAxisController, LimitSwitchManager, HomingManager và PTZStateMachine. Mỗi tick tính bước theo thời gian trôi qua, không chờ. |
| firmware/esp32s3/src/ptz/PTZCommandHandler.h | PTZCommandHandler kiểm tra frame, phiên, ID, sequence và lệnh. Chỉ dùng trên host. |
| simulation/mock_esp32/ptz_host.cpp và ptz.py | HostLink nối process C++ với Pi qua pipe riêng. I/O có thể chờ chỉ nằm trong test harness và worker. |
| edge/src/pbl6_edge/ptz/manager.py | PTZManager điều phối bất đồng bộ, PTZSerialClient dùng codec hiện có, PTZStateTracker theo dõi xác nhận, PTZPresetManager đọc cấu hình. |
| edge/src/pbl6_edge/ptz/capture.py | CaptureSessionManager quản lý trình tự và kết quả. CaptureManager nhận camera cùng hàm kiểm tra xe đã dừng, lưu ảnh và metadata ngoài event loop. |
| edge/config/ptz_sim_v1.json | [Sáu preset ví dụ](../edge/config/ptz_sim_v1.json) chưa hiệu chuẩn. HOME tắt chụp. |
| scripts/ptz_simulate.py | Ghép các thành phần với MockCamera và tín hiệu xe dừng giả. |
| contracts/ptz_sim_v1.md và tests/contract/ptz_sim_v1.tsv | [Profile PTZ_SIM v1](../contracts/ptz_sim_v1.md) và 12 lượt trao đổi mẫu. |
| tests/integration/test_ptz_sim.py | Kiểm thử Pi với chính lõi C++ qua frame thật của codec V1. |

README.md được cập nhật để dẫn đến tài liệu này. Firmware S3 hiện có không include các header mới.
SerialService và MotionLink vẫn sở hữu đường truyền trên xe. Không thay đổi Uno, MotorCommandArbiter,
vòng điều khiển line, MissionManager hoặc [pinout](hardware_pinout.md). Việc đặt mã mô phỏng trong
cây S3 chưa chuyển quyền điều khiển phần cứng từ Uno.

## Máy trạng thái

| Trạng thái đầu | Điều kiện | Trạng thái sau |
| --- | --- | --- |
| BOOT | Khởi tạo, không chuyển động | UNHOMED |
| UNHOMED, READY, POSITION_REACHED | HOME hợp lệ | HOMING |
| HOMING | Gặp Z_MIN mô phỏng | READY |
| READY, POSITION_REACHED | MOVE hoặc PRESET trong giới hạn | MOVING |
| MOVING | Cả ba tọa độ đạt đích | SETTLING |
| SETTLING | Ổn định 20 ms ảo | POSITION_REACHED, phát EVENT và DONE |
| Trạng thái không chốt lỗi | STOP | UNHOMED |
| Ngoài ESTOP | Lỗi đầu vào, quá hạn hoặc mất liên lạc khi đang có mốc hay đang home | FAULT |
| Bất kỳ | ESTOP | ESTOP |
| FAULT, ESTOP | CLEAR_FAULT khi hết lỗi đầu vào | UNHOMED |

STATUS không tự xóa lỗi. STOP không xóa FAULT hay ESTOP. Lệnh sai trạng thái bị từ chối.
Không có mốc Z hợp lệ sau khi khởi động lại. Mô hình bắt đầu ở 90°, 90°, 100 mm để kiểm thử homing.
Mỗi trục tiến một độ hoặc một mm sau mỗi 5 ms ảo, đồng thời và độc lập. Đây là quy ước mô phỏng.
Công tắc giả bật tại 0 và 150 mm. HostLink.flags cho phép kết hợp MIN=1, MAX=2, FAULT=4 và STALL=8.
Công tắc bật sai vị trí hoặc cả hai cùng bật gây lỗi. Không suy ra an toàn cơ khí từ các giá trị này.

## Phiên chụp

Ứng dụng gọi home trước phiên. Phiên nhận mã trạm và danh sách preset cho phép chụp, kiểm tra
xe đã dừng, đợi EVENT và DONE đúng lệnh rồi đợi thêm settling_time_ms của preset trên đồng hồ ảo.
STATUS duy trì liên lạc khi chờ. Kiểm tra lại vị trí, ID và tín hiệu dừng trước và sau khi lấy ảnh.
Phiên lỗi chuyển FAILED, truyền ngoại lệ cho caller và giữ danh sách ảnh đã lưu trước đó.
Phiên thành công chuyển COMPLETED. Không gửi lệnh chạy hoặc dừng xe.

Demo dùng MockCamera có sẵn. Đường xử lý CameraFrame hỗ trợ mảng BGR của Picamera2Manager ở dạng
.npy với capture_ms. Khi đã có worker thu ảnh, cấp nguồn frame mới từ worker đó và giữ một chủ sở hữu
camera. Không mở thêm camera. Phase này chưa kiểm chứng thời điểm phơi sáng với camera thật.

## Kết quả trên host và bước tiếp theo

Bộ check.py đạt 73 test edge, 5 contract, 32 integration (gồm 19 PTZ), 27 vector Serial chung
và các kiểm tra native khởi động, pin và interlock bench. Chưa chạy trên Pi hoặc MCU thật.

Trước Phase 9.2 cần thống nhất quyền điều khiển PTZ giữa Uno và S3, phê duyệt profile USB thực tế
cho cả Pi và MCU, cập nhật version và vector. Giữ một chủ cổng, xác minh ngân sách thời gian vòng
điều khiển, watchdog và ưu tiên dừng. Bộ xử lý chuỗi trên host chưa được đánh giá cho realtime.

Xác minh sơ đồ chân, tài nguyên PWM, nguồn, model servo, khoảng góc, driver Z, cơ cấu truyền động,
khả năng giữ tải, cực tính và phát hiện lỗi Z_MIN/Z_MAX. Ghi thông số đã đo vào cấu hình phần cứng
có phiên bản. Chỉ kiểm tra với tải sau khi xác minh driver, limit, interlock và trạng thái boot/reset.
Cần xác minh phản hồi vị trí thực, tín hiệu xe đứng yên, thời gian ổn định và độ mới của ảnh trước khi
cho phép chụp tự động. Không dùng profile SIM làm bằng chứng xác nhận vị trí thật.
