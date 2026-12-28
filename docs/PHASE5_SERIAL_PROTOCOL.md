# Phase 5 · Profile chuyển động trên Serial V1

Profile `PHASE5` dùng codec [Serial V1](serial_protocol.md), USB CDC native của ESP32-S3 ở 115200 8N1, ASCII + LF, CRC-16/CCITT-FALSE và giới hạn 192 byte. UART0 tiếp tục đọc log. Các command dưới đây áp dụng cho profile N8R2 và giữ nguyên lệnh legacy trong hợp đồng dùng chung với Uno.

| CMD | Payload | Ý nghĩa |
| --- | --- | --- |
| `HELLO` | Rỗng | Mở phiên khi hệ thống đang dừng. `DONE` có `boot_id`, `arm_token`, `profile=PHASE5`, `bench`, `cal`. HELLO mới đổi token và xóa quyền ARM. |
| `ARM` | `confirm=LIFTED,boot_id,arm_token` | Kiểm tra token của phiên, build được phép bench, hiệu chuẩn, liên động và trạng thái cục bộ. |
| `HEARTBEAT` | `motion_permit=0` hoặc `1` | Gia hạn heartbeat khi ARM còn hợp lệ. Giá trị 0 thu hồi quyền. |
| `SET_WHEEL_SPEED` | `left_mm_s,right_mm_s,lease_ms,valid=1` | Hai số nguyên có dấu, giới hạn ±120 mm/s, lease 1–300 ms. Vận tốc âm biểu diễn lùi. Cấu hình hiện tại khóa chạy lùi và quay tại chỗ. |
| `STOP`, `DISARM` | Rỗng | Vô hiệu đầu ra, xóa target và thu hồi ARM, ưu tiên trước lệnh tốc độ chờ trên Pi. |
| `E_STOP`, `CLEAR_FAULT` | Rỗng | E_STOP giữ lỗi. CLEAR_FAULT chỉ xử lý khi hệ thống đã dừng và điều kiện an toàn thỏa, rồi về khóa. |
| `STATUS_REQUEST` | Rỗng | Yêu cầu snapshot telemetry và encoder. |

ESP32 trả `ACK` khi chấp nhận lệnh, `DONE` khi xử lý xong và `ERR` làm NACK nếu từ chối. Cả ba dùng SESSION, ID, NAME của lệnh cùng `command_id`. Với setpoint, DONE xác nhận đã cập nhật đích trên MCU. Với STOP, DONE xác nhận HAL đã vô hiệu đầu ra. Hai trường hợp cần đọc telemetry riêng để biết tốc độ bánh thực tế.

- Pi dùng ID tăng dần trong một phiên, không wrap. ESP32 giữ kết quả tám lệnh gần nhất. Frame trùng trả lại phản hồi đã lưu. Cùng ID nhưng khác dữ liệu báo `ID_CONFLICT`. ID cũ đã rời cache báo `STALE`. Frame lỗi CRC hoặc cấu trúc bị bỏ.
- Độ mới trên dây dựa vào SESSION, token ARM gắn với boot/phiên và ID tăng. Lease đếm bằng đồng hồ ESP32 từ lần chấp nhận đầu tiên. Pi gửi heartbeat mỗi 100 ms khi ARM, watchdog MCU hết hạn sau 350 ms. Lease Pi dùng 200 ms. Lệnh trùng giữ nguyên thời hạn. Pi kiểm tra tuổi `MotionCommand` tối đa 180 ms trên cùng đồng hồ đơn điệu và gửi mỗi frame Vision tối đa một lần.
- Worker giữ tối đa một giao dịch đang chờ và một frame chuyển động mới nhất. STOP thay thế giao dịch chờ. Mốc chờ ACK/DONE là 300 ms mỗi lần gửi. HELLO và lệnh dừng được retry tối đa hai lần với cùng frame nếu chưa ACK. Lệnh chuyển động hết hạn giao dịch dẫn đến STOP và kết nối lại có khóa.

| EVENT | Trường |
| --- | --- |
| `BOOT_STATUS` | `boot_id,profile`, dùng SESSION 0 khi chưa handshake |
| `ARM_STATUS` | `armed` |
| `TELEMETRY` | `st,ar,tl,tr,ml,mr,pl,pr,hb,ms,fault`. Target và độ lớn vận tốc đo ở mm/s. PWM có dấu phần mềm và chỉ xuất trong telemetry. Tuổi heartbeat và lease còn lại ở ms. |
| `ENCODER_STATUS` | `nl,nr,dl,dr,vl,vr`. Số xung, quãng đường tích lũy mm và cờ hiệu lực. Encoder một kênh đo độ lớn. |
| `FAULT` | `reason` |

EVENT có ID tăng độc lập với CMD. Telemetry định kỳ 200 ms. Pi chuyển giá trị mm/s về m/s và mm về m. Phase 5 giữ nguyên đơn vị m/s và rad/s trong `MotionCommand`. Pi chỉ truyền hai vận tốc bánh, còn ESP32 đặt PWM qua `MotorCommandArbiter`.

## Phase 6.1 FIELD Active Recovery

Profile FIELD `HELLO DONE` báo `ol=5,pwm_max=255,field=1`. Firmware được bật giao diện PWM thủ công còn báo thêm `manual_pwm=1`; nếu capability này thiếu, Pi từ chối ARM ở chế độ manual. Profile LIFTED (`ol=2`) và các profile Phase 5 giữ nguyên. Pi mới chỉ ARM FIELD khi capability khớp. Recovery mặc định tắt, cần ARM FIELD thủ công và bật rõ ràng trên Pi. Không mở phiên mới trong khi ARM.

| CMD | Payload | Hành vi |
| --- | --- | --- |
| `RECOVERY_REQUEST` | `rid,dir,frame,age` | `rid` số nguyên dương duy nhất trong ARM, `dir=1` trái, `-1` phải, `frame` ID Vision tăng, `age` tuổi dữ liệu ms ≤180. Chỉ chấp nhận FIELD đang Running và encoder hợp lệ; MCU dừng motor, chiếm quyền recovery. ACK/DONE xác nhận nhận và khởi tạo, kết quả cuối qua EVENT. |
| `RECOVERY_VISION_UPDATE` | `rid,frame,age,vis,steer` | `vis=0` khung mới chưa có line đủ điều kiện, `1` TRACKING hợp lệ, `2` TRACKING đủ điều kiện tiếp tục bám đường (căn chỉnh hoặc điều kiện handover cua trong Phase 6.1), `3` nghi ngờ marker (dừng). `steer=-1/0/1` phải/thẳng/trái. ID frame phải lớn hơn trước, session và rid phải đúng, tuổi ≤180 ms. Không gia hạn nếu trùng hoặc cũ. |
| `RECOVERY_CANCEL` | `rid` | Thu hồi recovery, dừng và khóa chuyển động. |
| `SET_MANUAL_PWM` | `left_pwm,right_pwm,lease_ms` | Chỉ FIELD có `manual_pwm=1`; duty có dấu, tiến 0..255, lùi -180..0, lease 1..200 ms. Lệnh 0,0 dừng cầu H nhưng giữ phiên ARM; `STOP`/`E_STOP` mới thu hồi ARM hoặc khóa lỗi. Mọi lệnh mới phải có sequence ID mới. |

Từ bản sửa giữ nút Phase 6.2, phiên FIELD nhận `SET_MANUAL_PWM` đầu tiên được giới hạn 120 giây kể từ ARM (`MANUAL_LIMIT`); phiên autonomous vẫn 10 giây (`FIELD_LIMIT`). MCU từ chối trộn SET_MANUAL_PWM với SET_WHEEL_PWM hoặc recovery trong cùng phiên. Heartbeat, lease và STOP giữ nguyên. Cấu trúc frame và payload V1 giữ nguyên.

Phase 8 bổ sung môi trường `n8r2_pwm_mission`, capability `HELLO DONE ol=7,pwm_max=255,field=1,manual_pwm=1` được người vận hành duyệt ngày 21/12/2026. Pi chỉ chấp nhận profile này khi chạy chế độ mission. Giới hạn 60 giây của ol=6 vẫn áp dụng cho firmware thử nghiệm cũ. ol=7 bỏ giới hạn tổng thời gian ARM cho PWM autonomous, giữ lease hữu hạn, heartbeat, watchdog, interlock, bảo vệ stall và giới hạn manual 120 giây. Không bổ sung command hoặc thay cấu trúc V1. Mission phát STOP, đợi ACK/DONE và xác nhận telemetry/encoder trước khi sử dụng lại ARM_PWM trong cùng session. Hai phía có kiểm thử capability riêng và vector CRC `mission_hello`.

`RECOVERY_REQUEST`, `RECOVERY_VISION_UPDATE` và `RECOVERY_CANCEL` dùng cùng quy tắc ACK/DONE/ERR và cache V1. Các lỗi `RECOVERY_REJECTED`, `RECOVERY_OWNS_DRIVE` báo từ chối. SET_WHEEL_PWM bị từ chối trong khi MCU sở hữu recovery. STOP/E_STOP/DISARM và các lỗi độc lập có ưu tiên cao hơn. Cùng ID chỉ trả ACK/DONE cũ, không lặp chuyển động. HEARTBEAT vẫn cần trong recovery, Vision phải mới trong 250 ms và toàn bộ phiên recovery không quá 15000 ms. Ngân sách FIELD tracking 10 s tạm dừng trong recovery và tiếp tục sau khi hoàn tất.

`SET_MANUAL_PWM` dành riêng cho bảng điều khiển người vận hành. Firmware từ chối khi không phải FIELD, thiếu capability, chưa ARM PWM FIELD, có lỗi, recovery đang sở hữu motor, duty ngoài giới hạn hoặc lease quá 200 ms. Bộ điều khiển Pi phải refresh lệnh; khi mất refresh, lease MCU hết hạn và khóa theo fault hiện có. Khi nhả nút, duty `0,0` dừng cầu H và trả DriveController về `ARMED` để có thể tiếp tục lệnh tay; nút STOP phía Pi gửi lệnh `STOP` để thu hồi phiên. Duty encoder trong giao thức hiện tại là unsigned count; chiều trong bản ghi manual được gắn theo PWM đã ra lệnh, không phải chiều encoder đo độc lập.

`RECOVERY_STATUS`, `RECOVERY_COMPLETE`, `RECOVERY_FAILED` có payload `rid,st,dir,at,ms,rev,rot,fwd,why`; `at` là số lần thử, `ms` thời gian phiên, `rev/fwd` là max số xung tích lũy của hai bánh, `rot` là tổng số xung hai bánh khi xoay, `why` lý do. Telemetry và encoder hiện hữu tiếp tục báo PWM có dấu và số xung. Status định kỳ 100 ms hoặc khi đổi trạng thái. Khi COMPLETE, MCU vô hiệu đầu ra và trở về ARM, Pi gửi một frame TRACKING mới; không tự ARM nếu STOP đã thu hồi quyền.

Trong firmware 6.1.0, chế độ legacy PWM pivot chỉ cho phép một bánh logic -180 và bánh kia 180–190 với lease tối đa 100 ms. Active Recovery là bộ điều khiển nội bộ riêng, dùng duty logic 0 hoặc độ lớn 180–200; polarity điện vẫn do `MotorDriver` áp dụng theo `DriveCalibration`.
