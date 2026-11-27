# Modular layered architecture

Cập nhật 5 kênh BFD-1000: Sensors giữ 5 bit theo thứ tự l, li, c, ri, r,
có helper mask/position/ambiguous để controller, FSM và encoder monitor
dùng chung cách hiểu line. LineSensor debounce 5 đầu vào; RobotSnapshot
mang đủ 5 mắt. Log L5 thay cho LCR; frame PI không đổi. Constructor 3 bool
chỉ được giữ để các adapter/test lịch sử vẫn biên dịch, không dùng để bỏ
hai kênh mới trong luồng điều khiển production.

Đây là refactor bảo toàn hành vi, không sửa thuật toán. Bảng chi tiết mọi hàm
được tách nằm trong [FUNCTION_MAP.md](FUNCTION_MAP.md). Inventory máy đọc được:
`test/support/refactor-manifest.json`, gồm tham số, 69 tên biến trạng thái gốc,
chủ sở hữu hàm, đồ thị phụ thuộc và SHA-256 của source đối chứng.

```mermaid
flowchart TD
  main[main.cpp: setup / loop] --> app[RobotApp]
  app --> scheduler[Scheduler]
  app --> serial[SerialCommand]
  serial --> port[CommandActions port]
  port -. implemented by .-> app
  app --> fsm[RobotStateMachine]
  app --> control[LineController / ObstacleAvoidance]
  app --> safety[SafetyManager / EncoderMonitor]
  control --> motion[MotionController]
  control --> safety
  safety --> fsm
  fsm --> motion
  motion --> drivers[MotorDriver / EncoderDriver]
  app --> sensors[LineSensor / UltrasonicSensor]
  safety --> telemetry[Telemetry]
  telemetry --> logger[Logger]
  app --> ctx[RobotContext: single source of state]
```

CommandActions là interface nhỏ duy nhất để tách parser khỏi driver. Mũi tên
callback ứng dụng không là include/dependency vòng: SerialCommand chỉ biết
interface khai báo trong header của chính nó, không include RobotApp/MotorDriver.
Các phụ thuộc triển khai là DAG, được kiểm tra khi lập inventory; header chỉ
forward-declare các module tham chiếu. Không dùng registry/service locator hoặc
extern toàn cục. RobotApp khởi tạo các module đúng thứ tự phụ thuộc, truyền
RobotContext và các module qua reference. Không cấp phát động module.

## Trách nhiệm

| Module | Phần thực thi |
| --- | --- |
| MotorDriver | GPIO/LEDC, apply PWM, lệnh trực tiếp và dừng |
| LineSensor | GPIO line, readRaw, debounce |
| UltrasonicSensor | Trigger/pulseIn, lịch FRONT/LEFT/FRONT/RIGHT, median/EMA, health/clearance |
| EncoderDriver | ISR, khóa bộ đếm, đọc/xóa xung, cm/xung |
| MotionController | Ramp, sync, phase distance, encoderMove, góc và biên hình học |
| LineController | PD, các mẫu LCR, hồi phục mất line và giới hạn PWM |
| ObstacleAvoidance | CHECK_SIDES và switch các pha né nguyên bản |
| EncoderMonitor | Phân loại chuyển động bánh, timeout thích nghi và xác nhận stall |
| SafetyManager | Va chạm, timeout, clearance, ổn định motor, sai lệch góc và abort |
| RobotStateMachine | setMode, mốc thời gian, reset phase/line đúng thời điểm, log chuyển trạng thái |
| RobotApp | FOLLOW_LINE policy, điều phối control/monitor, thực thi command actions |
| Scheduler | Cửa sổ control 10 ms, cập nhật lastControl đúng vị trí cũ |
| Logger | Nhóm log, separator, tên trạng thái và mức DEBUG/INFO/WARN/ERROR |
| Telemetry | Snapshot có kiểu, D/E và các bản ghi quan sát; không thêm giao thức |
| SerialCommand | Parser không chặn và dispatch lệnh qua CommandActions |
| RobotContext | Một bản dữ liệu thực; classifier motion thuần dữ liệu dùng chung |

`encoderMotionContext` đặt trong RobotContext vì chỉ đọc mode/LCR/target; cả
monitor và telemetry dùng cùng phép phân loại mà không phụ thuộc vòng nhau.
Reset dữ liệu monitor tại ranh giới phase vẫn thuộc MotionController, như
resetWheelMonitoring trước đây: snapshot counter qua EncoderDriver rồi khởi
tạo các cấu trúc monitor, không thay đổi chính sách SafetyManager.

## Quyền sở hữu trạng thái

RobotApp giữ một RobotContext private. Driver/controller giữ reference private,
không giữ bản sao mode, sonar, PWM hay encoder. Các trường context được nhóm
bằng bố cục/tên gốc để dễ đối chiếu; quyền ghi được quy định như sau:

| Nhóm | Nơi cập nhật |
| --- | --- |
| xung/edge time/mux | EncoderDriver; module khác đọc qua API |
| current/target PWM | MotorDriver và MotionController ở cùng ranh giới xuất lệnh |
| stable/rawPrev/changedAt | LineSensor; RobotApp khởi tạo lại khi A như bản gốc |
| lineError/derivative/recovery | LineController; reset qua FSM |
| sonar/window/EMA/status | UltrasonicSensor; telemetry gọi API health như trước |
| phase/sync/mốc encoder | MotionController; motor stop vẫn reset sync như trước |
| monitor từng bánh/both motion | EncoderMonitor, reset phase theo cơ chế gốc |
| mode/stateSince | RobotStateMachine; SafetyManager cộng thời gian dừng chờ như trước |
| bộ đếm né/mép/tìm line | ObstacleAvoidance; khởi tạo quy trình bởi RobotApp/SafetyManager |
| lastControl | Scheduler |
| buffer Serial và timer log | Member private của SerialCommand/Logger/Telemetry |

Mọi chuyển mode đi qua RobotStateMachine. Mọi abort đi qua SafetyManager.
Không chèn kiểm tra mới vào manual drive vì làm vậy sẽ đổi hành vi gốc.
Không gọi GPIO trong lớp thuật toán. Ngoại lệ được giữ: telemetry health có
thể cập nhật stale qua API UltrasonicSensor, giống printSonar trước refactor.

## Luồng thời gian thực được giữ

`RobotApp::tick`: poll sonar → cập nhật line → parse Serial → kiểm tra chu kỳ
10 ms → updateControl → encoder watchdog → log monitor → log control.
Timestamp now được truyền từ RobotApp sang phần safety/avoid tách ra, không
chụp lại tại biên hàm để tránh đổi điều kiện timeout. Cách dùng millis/micros,
thứ tự xuất motor và ISR được giữ. Không thêm task FreeRTOS hoặc delay.

Một số hàm một khối được chia thành các hàm trách nhiệm nhỏ: collision prefix,
FOLLOW_LINE và nhánh avoidance của updateControl; các nhánh xử lý A/S/F/... trở
thành command actions. Phần tính toán/điều kiện vẫn nguyên thứ tự và toán tử.

## Giao tiếp tương lai

Transport Raspberry Pi có thể gọi lại CommandActions, còn xuất trạng thái qua
`Telemetry::snapshot()` với RobotSnapshot fixed-size. Không phải sửa PD/sonar/
watchdog để thêm transport. Hiện không có UART thứ hai, MQTT, Wi-Fi hay lệnh
camera. Logger có API phân mức, mặc định DEBUG để giữ nguyên toàn bộ Serial;
mức mới không xuất thêm prefix hoặc thay định dạng các bản ghi cũ.

Test-only LegacyAdapter và mutable module accessors được chặn bởi
PBL6_NATIVE_TEST, không dùng trong firmware. Bản đối chứng trong test/fixtures
không được include từ src. Chỉ main.cpp production định nghĩa setup/loop.

## Những vấn đề thuật toán giữ nguyên, không sửa trong refactor

- Encoder D0 chỉ đếm cạnh, không biết chiều thật hay trượt bánh; PPR/đường kính
  cần hiệu chuẩn, không tự thay thông số.
- UNKNOWN được phép dò line chậm nhưng không chứng minh an toàn tuyệt đối;
  sonar cố định có thể không xác nhận mép và quy trình né phải dừng theo giới hạn.
- Góc/biên né phụ thuộc mô hình kích thước và lượng tử encoder, chưa chứng minh
  bằng thử xe thật. Không thay các ngưỡng để làm test dễ qua.
- LCR=111/101 dùng quy tắc hiện tại, không giải bài toán chọn nhánh giao lộ.
- pulseIn vẫn chặn tới khoảng timeout; log có TX buffer/rate limit nhưng chưa
  đo latency phần cứng. Không đổi sang RMT/ngắt sonar khi refactor.
- Các lệnh manual giữ nguyên đặc tính điều khiển trực tiếp của bản cũ.
