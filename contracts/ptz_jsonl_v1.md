# PTZ JSONL v1.1 cho ESP32-S3

Chỉ profile `n8r2_ptz` sử dụng giao thức này. V1 của bánh xe, PTZ_SIM v1 và schema NVS v1 giữ nguyên.
Dùng một cổng USB Serial/JTAG và một chủ cổng SerialService. Mỗi dòng bắt đầu bằng V đi tới MotionLink,
dòng JSON tới PTZCommandHandler. V1 giữ CRC cũ. JSONL không có CRC ứng dụng, không tự retry.
Không ghép byte giữa hai dòng. TX PTZ có 6 slot riêng, ưu tiên V1 tại ranh giới dòng.
Queue đầy khi đang cấp quyền PTZ làm mất quyền và chốt LINK_LOST.

## Bản tin đến

Mỗi lệnh là một object ASCII kết thúc LF, tối đa 256 byte trước LF. Chỉ nhận đúng bốn trường sau,
thứ tự tùy ý, không lặp key. Chuỗi dùng ký tự ASCII trực tiếp. Số thập phân tối đa 3 chữ số sau dấu chấm,
không dùng exponent. Không chấp nhận boolean thay cho số. Version 1 gắn với profile này.

```json
{"command_id":"PTZ_001","sequence":1,"type":"PTZ_PRESET","payload":{"pan":90,"tilt":80,"z_mm":100}}
```

- command_id gồm PTZ_ và 1–10 chữ số. Phần số và sequence đều là uint32 dương, tăng nghiêm ngặt,
  không wrap. PTZ_1 và PTZ_001 cùng số. Không dùng lại ID khi bị từ chối nghiệp vụ.
- MCU giữ hai mốc trong RAM suốt lần boot, kể cả khi cắm lại USB. Pi phải duy trì bộ đếm, không
  phát lại chuyển động sau reconnect. Boot mới mất mốc vật lý, cần home lại. Chưa có session nonce
  cho JSONL, không sử dụng đường truyền không tin cậy.
- Dòng sai schema trả REJECTED/JSON với ID rỗng. Dòng quá dài bị bỏ đến LF. Giới hạn báo lỗi
  đối với các dòng ngắn sai liên tiếp để tránh làm nghẽn TX.

| type | payload | Hành vi |
| --- | --- | --- |
| PTZ_HOME | {} | Lấy mốc Z, DONE ở READY |
| PTZ_PAN | {"pan":90} | Góc tuyệt đối, độ |
| PTZ_TILT | {"tilt":80} | Góc tuyệt đối, độ |
| PTZ_Z | {"z_mm":20} hoặc {"delta_mm":-1.25} | Từ mốc hoặc tương đối theo vị trí ước tính |
| PTZ_PRESET | {"pan":90,"tilt":80,"z_mm":100} | Kiểm tra cả ba trước khi thay đổi bất kỳ trục nào |
| PTZ_STATUS | {} | Trả snapshot và gia hạn liên lạc |
| PTZ_STOP | {} | Hủy PTZ, bỏ mốc, giữ lỗi nếu có |
| PTZ_ESTOP | {} | Ưu tiên ngắt PTZ và chốt ESTOP |
| PTZ_CLEAR_FAULT | {} | Sau kiểm tra, cả hai limit ổn định và nhả, cấu hình hợp lệ |
| PTZ_ARM_UNLOADED | {} | Mở phiên không tải sau kiểm tra liên động, chưa cấp xung |
| PTZ_PAIR | {"pan":60,"tilt":120} | Kiểm tra và đặt đồng thời hai góc |
| PTZ_STEPS | {"steps":-512} | Số half-step nguyên có dấu, trị tuyệt đối 1–12960 |
| PTZ_CYCLE | {"steps":25920} | Dấu chọn chiều đầu, trị tuyệt đối 1–25920 là tổng số half-step |

Trong cấu hình không tải, Pi phải gửi ARM rõ ràng trước mọi chuyển động, kể cả HOME.
Client v1 vẫn đọc được STATUS và có thể dừng. Thiếu ARM bị từ chối với NOT_ARMED.
Pan và Tilt chạy được khi UNHOMED. Z theo mm và PRESET cần HOME. STEPS và CYCLE
chỉ có trong cấu hình không tải, xóa mốc Z, chạy xong nhả cuộn dây.
CYCLE đổi chiều khi công tắc phía trước ổn định, báo NO_LIMIT nếu cần đi tiếp
sau 12960 half-step cùng chiều mà chưa thấy công tắc. STOP, ESTOP, mất liên lạc hoặc lỗi thu hồi ARM.

Các con số trong bảng chỉ minh họa cú pháp. Không dùng preset SIM cho thiết bị thật.
E_STOP V1 hợp lệ ngắt cả xe và PTZ. PTZ_ESTOP dành riêng cho đầu chụp.
Mọi lệnh kể cả dừng phải có ID và sequence mới. Không dùng serial thay cho ngắt khẩn cấp phần cứng.

## Phản hồi và thời gian

Mỗi dòng trả về dưới 640 byte, có v=1, command_id, status, ptz_state, error, home,
pan_target, tilt_target, pan_commanded, tilt_commanded, pan_estimated, tilt_estimated,
z_target_mm, z_estimated_mm, z_min, z_max, stable, capture_ready và verified_physical.
V1.1 thêm minor=1, armed, unloaded, high (max của ID số và sequence đã tiêu thụ),
steps, dir và reversals (tổng half-step, chiều hiện tại và số lần đảo của lượt STEPS/CYCLE gần nhất).
Client mới dùng STATUS để đồng bộ high kể cả khi bị từ chối vì ID cũ, rồi tăng cả hai bộ đếm.
Không tự phát lại chuyển động. Chế độ không tải luôn trả capture_ready=0.

| status | Ý nghĩa |
| --- | --- |
| ACCEPTED | Đã nhận lệnh, chưa chứng minh hoàn thành |
| REJECTED | Không tiếp nhận. Không có sự kiện hoàn tất tiếp theo |
| EXECUTED | Hoàn thành logic. STATUS hoặc ESTOP có thể trả lỗi chốt hiện tại |
| FAILED | Một thao tác đã nhận bị hủy hoặc lỗi, dùng ID thao tác ban đầu |

Giá trị chưa biết là null. Góc ước tính bám theo lệnh PWM gần nhất. Z là số half-step đã gửi
chia cho stepsPerMm. verified_physical luôn false. capture_ready=1 chỉ khi đủ trục đã có lệnh,
đã home, limit ổn định và qua SETTLING. Thu ảnh không thuộc tập lệnh MCU. Pi phải kiểm tra
thêm xe đã dừng, đúng ID, EXECUTED và POSITION_REACHED. Không suy ra vị trí đo được.

Các lỗi giao thức gồm JSON, DUPLICATE_OR_STALE, SEQUENCE. Lỗi từ chối gồm LOCKED, UNSAFE, BUSY,
UNSTABLE, STATE, UNHOMED, RANGE, LIMIT, MAX_OR_OPEN. Lỗi chạy gồm HOME_TIMEOUT, HOME_STEP_LIMIT,
MOVE_TIMEOUT, CONTRADICTORY, MIN_STUCK_OR_OPEN, LIMIT_OR_OPEN, STUCK_OR_OPEN, REFERENCE_LOST,
SERVO_IO, Z_IO, OUTPUT_IO, LINK_LOST, ESTOP và STOPPED.

Dùng [PTZChannel](../edge/src/pbl6_edge/ptz/jsonl.py) làm đối số ptz_channel tùy chọn của SerialService.
Ứng dụng submit với thời gian monotonic tính bằng giây, poll để lấy phản hồi. Một slot gửi và tối đa
32 phản hồi. Lệnh thường quá 300 ms trong slot bị loại. Chỉ gửi lệnh thường khi V1 LOCKED, không có
giao dịch xe chờ. Chế độ SERIAL_CONNECTED_SAFE chỉ cho STATUS và lệnh dừng. Khi hoạt động, caller phải
gửi STATUS đều đặn trước linkTimeoutUs, kể cả sau khi đến đích nếu cần giữ vị trí. Timeout theo
đồng hồ MCU, mất USB hoặc lỗi watchdog thu hồi quyền. CLI PTZ_MANUAL giữ xe khóa,
gửi STATUS mỗi 250 ms trong phiên đã arm với hạn liên lạc 1 s trên S3.
Pi chưa tự chạy mission hoặc phiên chụp thật. Mẫu codec dùng chung nằm tại
[ptz_jsonl_v1.jsonl](../tests/contract/ptz_jsonl_v1.jsonl).
