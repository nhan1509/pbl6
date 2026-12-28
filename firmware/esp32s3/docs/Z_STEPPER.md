# Cơ chế điều khiển stepper trục Z

Tài liệu mô tả firmware ESP32-S3 N8R2 hiện tại cho động cơ 28BYJ-48 và driver ULN2003. Bản thử đã nạp qua COM10 là `n8r2_ptz`. Trục Z chạy vòng hở. Sau HOME, phần mềm ước tính vị trí bằng số bước đã phát kể từ công tắc MIN. Nếu mất bước hoặc cơ cấu trượt, vị trí báo về có thể lệch so với vị trí thật.

## 1. Phần cứng và thông số

| Tín hiệu | Chân ESP32-S3 | Cách firmware sử dụng |
| --- | --- | --- |
| ULN2003 IN1, IN2, IN3, IN4 | GPIO35, GPIO36, GPIO37, GPIO47 | Bốn bit của mặt nạ pha theo đúng thứ tự này |
| Công tắc MIN | GPIO41 | Mốc Z = 0, phía chiều âm |
| Công tắc MAX | GPIO42 | Chặn phía chiều dương |

MIN và MAX dùng tiếp điểm COM–NC với pull-up. Khi nhả, tín hiệu xuống LOW. Khi nhấn hoặc dây NC bị hở, tín hiệu lên HIGH. Firmware xử lý cả hai trường hợp HIGH như công tắc tác động. Thứ tự GPIO là thứ tự chân IN vật lý trên ULN2003. Cách sắp xếp tham số `IN1, IN3, IN2, IN4` trong ví dụ thư viện Arduino Stepper thuộc về API của thư viện đó.

| Thông số | Giá trị hiện tại |
| --- | --- |
| Tọa độ và quãng đường nội bộ | Số nguyên tính theo nửa bước |
| Hệ số quy đổi | 72 nửa bước/mm, tương đương 36 bước toàn phần/mm |
| Vùng làm việc sau HOME | 0–150 mm, tương ứng 0–10.800 nửa bước |
| Tốc độ đi và tìm MIN lần đầu | Tối đa 682 nửa bước/giây, khoảng 9,47 mm/s hoặc 10 RPM danh định |
| Tốc độ dò MIN lần cuối | Tối đa 120 nửa bước/giây, khoảng 1,67 mm/s |
| Gia tốc đặt | 1.800 nửa bước/giây² |
| Khoảng tối thiểu theo đơn vị nửa bước | 1.465 µs, mỗi nhịp toàn bước áp dụng gấp đôi |
| Khoảng lùi HOME | 2 mm = 144 nửa bước |
| Ngân sách tìm MIN | 15.200 nửa bước cộng dồn cho các lượt đi về MIN, khoảng 211,1 mm danh định |
| Ngân sách rời công tắc trong STEPS/CYCLE | 256 nửa bước, khoảng 3,56 mm |
| Chống dội và chờ ổn định | 50 ms cho MIN/MAX và 300 ms ở trạng thái SETTLING |
| Thời hạn HOME, chuyển động, liên lạc | 40 giây, 50 giây, 1 giây |

Ngân sách tìm MIN cho phép lấy mốc từ phần cơ khí nằm ngoài vùng làm việc 150 mm. Firmware loại các bước lùi khỏi bộ đếm ngân sách này. Điều kiện cấu hình kiểm tra `speed × minStepUs ≤ 1.000.000`. Với 682 và 1.465, tích bằng 999.130.

Nguồn mã về phần cứng và thông số gồm [BoardPins.h](../include/config/BoardPins.h), [PTZConfig.h](../include/config/PTZConfig.h) và [PtzOutputs.cpp](../src/ptz/PtzOutputs.cpp).

## 2. Luồng xử lý từ lệnh đến GPIO

```text
Terminal hoặc Pi gửi JSONL qua USB Native
    → LineRouter tách bản tin PTZ
    → PTZCommandHandler kiểm tra JSON, mã lệnh và thứ tự lệnh
    → PTZController kiểm tra trạng thái, quyền chạy, công tắc và đích đến
    → HomingManager, StepTravel hoặc PTZController::move
    → ZAxisController::advance tính pha và thời điểm phát bước
    → StepperDriver ghi IN1–IN4 qua lớp GPIO
    → Bộ điều khiển trả trạng thái về terminal hoặc Pi
```

Khi khởi động, firmware kiểm tra cấu hình và điều kiện phần cứng, đặt bốn đầu IN về LOW và bắt đầu ở `UNHOMED` nếu hợp lệ. Vòng lặp lấy mẫu MIN/MAX trước khi xử lý bản tin, rồi lấy mẫu lại trước khi cập nhật chuyển động. Mỗi lần cập nhật chỉ có thể phát một nhịp đổi pha nếu đủ thời gian. USB, công tắc và dừng khẩn vẫn được xử lý giữa các nhịp.

Bản không tải cần `arm` trước khi nhận lệnh chuyển động. Lệnh này cấp quyền thử, còn cuộn dây chỉ được kích khi lệnh chuyển động thực sự phát bước. Quyền phát bước PTZ loại trừ quyền chạy bánh xe. Bản mission còn kiểm tra trạng thái xe trước khi chấp nhận lệnh PTZ liên quan đến chuyển động.

Các trạng thái chính gồm `UNHOMED → HOMING → READY` khi lấy mốc, và `READY → MOVING → SETTLING → POSITION_REACHED` khi di chuyển có mốc. Bản không tải có thể đi từ `UNHOMED` sang `MOVING` để thử bước. Lỗi trong khi chạy có thể đưa bộ điều khiển vào `FAULT` hoặc `ESTOP`.

Nguồn mã gồm [Firmware.cpp](../src/core/Firmware.cpp), [PTZProtocol.h](../src/ptz/PTZProtocol.h), [PTZController.h](../src/ptz/PTZController.h) và [PTZStateMachine.h](../src/ptz/PTZStateMachine.h).

## 3. Phát bước toàn phần hai cuộn

Driver dùng bảng tám pha. Bit thấp nhất ứng với IN1, bit kế tiếp ứng với IN2 và tiếp tục đến IN4.

| Pha | Mặt nạ thập phân | Ngõ IN được kích |
| ---: | ---: | --- |
| 0 | 1 | IN1 |
| 1 | 3 | IN1, IN2 |
| 2 | 2 | IN2 |
| 3 | 6 | IN2, IN3 |
| 4 | 4 | IN3 |
| 5 | 12 | IN3, IN4 |
| 6 | 8 | IN4 |
| 7 | 9 | IN4, IN1 |

Từ pha lẻ, khi còn ít nhất hai nửa bước, thuật toán nhảy hai đơn vị. Chiều thuận đi qua các pha `1 → 3 → 5 → 7 → 1`. Chiều nghịch đi ngược chuỗi này. Từ pha chẵn, thuật toán đi một đơn vị để vào pha lẻ. Khi chỉ còn một nửa bước, nó cũng đi một đơn vị để dừng đúng đích. Cờ `reversed` đảo chiều đi trong bảng pha, còn dấu tọa độ vẫn theo quy ước MIN/MAX.

Với `stride` là số nửa bước của nhịp kế tiếp, firmware tính khoảng chờ như sau.

```text
ramp = sqrt(2 × acceleration × min(count_ + stride, remaining))
speedEffective = min(speedLimit, ramp)
intervalUs = max(minStepUs × stride, ceil(1.000.000 × stride / speedEffective))
```

`count_` đếm số nửa bước đã đi kể từ lần đặt lại ramp. `remaining` là quãng được phép đi tiếp do luồng gọi truyền vào. Nhờ giới hạn nhỏ hơn giữa hai giá trị, tốc độ tăng khi bắt đầu và hạ khi gần đích hoặc sát giới hạn quãng được phép. Ở trần 682 nửa bước/giây, một nhịp hai nửa bước có khoảng chờ tối thiểu khoảng 2.933 µs. Vòng lặp có thể phát nhịp muộn hơn nếu xử lý USB hoặc tác vụ khác, nên tốc độ cơ khí cần đo thực tế.

`advance()` trả 0 nếu chưa đến thời điểm phát hoặc hết quãng, 1 hoặc 2 nếu đã ghi GPIO, và -1 nếu ghi đầu ra thất bại. Chỉ khi ghi thành công, thuật toán mới cập nhật pha, thời điểm, bộ đếm và `position` nếu đã HOME. Khi công tắc đổi trạng thái, bộ lọc đặt `stable=0`. HOME, STEPS/CYCLE và đường đi theo tọa độ đều ngừng đổi pha và đặt lại ramp trong thời gian chờ tín hiệu ổn định. Cuộn dây giữ pha gần nhất trong khoảng chờ này.

Nguồn mã gồm [Axes.h](../src/ptz/Axes.h) và [StepTravel.h](../src/ptz/StepTravel.h).

## 4. Chu trình HOME

1. `PTZ_HOME` vào `HOMING`, bỏ mốc cũ và đặt lại bộ đếm. Nếu MAX đang tác động, bộ điều khiển từ chối lệnh. Nếu MAX tác động trong lúc HOME, chu trình dừng lỗi.
2. Nếu MIN đã nhả, `HOMING_APPROACH` đi theo chiều âm với giới hạn 682 nửa bước/giây. Nếu MIN đã tác động khi bắt đầu, firmware thực hiện một lượt lùi ban đầu để nhả công tắc rồi mới tìm MIN theo chiều âm.
3. Khi MIN tác động và ổn định, pha `Z_MIN_DETECTED` chuyển sang `BACKOFF`. Trục đi dương 144 nửa bước. Bản không tải giới hạn lượt lùi ở 682 nửa bước/giây. Bản mission giới hạn lượt lùi ở 120.
4. Nếu hết 144 nửa bước mà MIN vẫn tác động, firmware báo `MIN_STUCK_OR_OPEN`. Sau lượt lùi của lần chạm MIN đầu tiên, trục sang `SLOW_REAPPROACH` và dò về MIN ở tối đa 120 nửa bước/giây.
5. Khi MIN tác động ổn định trong lần dò chậm, firmware đặt `position = target = 0` và `homed = true`. Trạng thái HOME là `HOMED`, trạng thái bộ điều khiển là `READY`. Lệnh HOME hoàn tất ở READY và cuộn dây giữ pha cuối.

Quá 40 giây báo `HOME_TIMEOUT`. Dùng hết 15.200 nửa bước tìm MIN mà chưa hoàn tất báo `HOME_STEP_LIMIT`. Bộ đếm nội bộ `home.steps` gồm cả bước lùi, còn `home.searchSteps` chỉ đếm bước tìm MIN.

## 5. Các cách di chuyển Z

| Lệnh terminal | JSONL | Hành vi |
| --- | --- | --- |
| `z N` | `PTZ_STEPS`, `steps=N` | Đi tương đối theo dấu. Nhận từ 1 đến 10.800 nửa bước mỗi lệnh ở bản không tải |
| `full N` | `PTZ_STEPS`, `steps=2N` | Cú pháp tiện dụng theo bước toàn phần, cùng thuật toán với `z` |
| `cycle N` | `PTZ_CYCLE`, `steps=N` | Chạy qua lại ở bản không tải. Dấu xác định chiều đầu, trị tuyệt đối xác định tổng số bước, tối đa 21.600 nửa bước |
| `mm X` | `PTZ_Z`, `z_mm=X` | Đi tới tọa độ X mm tính từ MIN sau HOME |
| `rel X` | `PTZ_Z`, `delta_mm=X` | Cộng X mm vào tọa độ hiện tại sau HOME |
| `preset P X` | `PTZ_PRESET` với `pan=P`, `tilt=90`, `z_mm=X` | Đi Z tới X mm và đặt Pan tới P độ. Trường Tilt được giữ để tương thích định dạng |

**Theo tọa độ.** Firmware kiểm tra đích mm nằm trong 0–150, làm tròn `mm × 72` tới nửa bước gần nhất và kiểm tra lại miền 0–10.800. Đích vượt miền bị từ chối với `RANGE` trước khi cấp bước. Nếu công tắc phía trước đang tác động, lệnh bị từ chối với `LIMIT`. Trong khi chạy, việc rời một công tắc đang tác động phải bắt đầu ở tọa độ đầu mút phù hợp và công tắc phải nhả trong tối đa 144 nửa bước. PRESET vào `SETTLING` khi Z và Pan cùng đến đích.

**STEPS.** Sau HOME, firmware cộng số bước có dấu vào vị trí hiện tại, kiểm tra đích trước khi chạy và giữ mốc sau khi hoàn tất. Trước HOME, chỉ có số bước tương đối. Giới hạn 10.800 của từng lệnh không bảo đảm vị trí tuyệt đối, kể cả khi gửi nhiều lệnh liên tiếp.

**CYCLE.** Trước HOME, công tắc phía trước ổn định làm trục đổi chiều. Nếu đã đi đủ 10.800 nửa bước trong một chặng và còn lệnh chạy tiếp mà chưa thấy công tắc, firmware báo `NO_LIMIT`. Sau HOME, CYCLE giữ tọa độ và đảo ở hai biên phần mềm. Công tắc phía trước tác động trước biên dự kiến gây `LIMIT_OR_OPEN`. Đến tọa độ 0 để đảo chiều mà MIN vẫn nhả gây `REFERENCE_LOST`. Mỗi lần đổi chiều đều đặt lại ramp. Trong STEPS/CYCLE, nếu công tắc phía sau chưa nhả sau 256 nửa bước khi lệnh còn cần đi tiếp, firmware báo `STUCK_OR_OPEN`.

**Hoàn tất.** Z chờ 300 ms ở `SETTLING` với tín hiệu công tắc ổn định. Sau lệnh có mốc, firmware báo `POSITION_REACHED`, giữ mốc và giữ pha cuộn dây. Sau STEPS/CYCLE chưa có mốc, firmware nhả cuộn dây và trở về `UNHOMED`. STOP, ESTOP, lỗi hoặc khởi động lại làm mất mốc, nên cần HOME lại trước khi đặt vị trí theo mm.

## 6. Liên lạc, dừng và đọc log

Với lệnh chuyển động, `ACCEPTED` báo bộ điều khiển đã nhận và bắt đầu xử lý. `EXECUTED` báo quy trình firmware đã hoàn tất. `REJECTED` là từ chối lệnh lúc kiểm tra đầu vào hoặc trạng thái. `FAILED` là lệnh đã nhận nhưng kết thúc vì lỗi hoặc bị hủy. Khi USB đứt, máy tính có thể mất cả phản hồi cuối.

| Tình huống | Kết quả |
| --- | --- |
| `stop` hoặc `quit` từ terminal | Terminal gửi `PTZ_STOP`. Bộ điều khiển thu hồi quyền, tắt PWM Pan, đưa IN1–IN4 xuống LOW và bỏ mốc. STOP không xóa lỗi đã chốt |
| `!` hoặc Ctrl+C từ terminal | Terminal gửi `PTZ_ESTOP`. Firmware nhả đầu ra và chốt `ESTOP` |
| `clear` | Chỉ xóa lỗi khi khởi tạo hợp lệ và cả hai công tắc đã nhả ổn định. Bản không tải cần `arm` lại |
| Cả hai công tắc tác động | `CONTRADICTORY`, dừng và chốt lỗi |
| Chạm giới hạn ngoài dự kiến hoặc MIN không khớp mốc | `LIMIT_OR_OPEN` hoặc `REFERENCE_LOST` |
| Ghi tín hiệu ra thất bại | `Z_IO` hoặc `OUTPUT_IO` nếu không đưa được đầu ra về trạng thái an toàn |
| Quá thời gian chuyển động | `MOVE_TIMEOUT` sau 50 giây, tính cả thời gian chờ công tắc và ổn định |
| Mất liên lạc | Phiên đang được cấp quyền có hạn 1 giây. Khi đang chạy hoặc đã arm, mất tín hiệu USB liên tục từ 30 ms cũng có thể kích hoạt dừng `LINK_LOST` |

Trong phiên thử đã arm, terminal tự gửi `PTZ_STATUS` khoảng mỗi 250 ms. Các trường cần xem gồm `ptz_state`, `home`, `error`, `armed`, `z_min`, `z_max` và `stable`. `z_estimated_mm` và `z_target_mm` là `null` trước HOME. `steps`, `dir` và `reversals` thuộc lượt STEPS/CYCLE gần nhất, không phải bộ đếm HOME. Telemetry luôn đặt `verified_physical=false`.

Ví dụ khi thấy `STUCK_OR_OPEN`, `MIN=1` và `steps=256` sau một lệnh rời MIN, firmware đã ghi các pha tương ứng 256 nửa bước mà vẫn đọc thấy MIN tác động. Có thể đối chiếu trạng thái với con trượt và tiếp điểm NC để phân biệt trục không di chuyển với công tắc hoặc dây chưa đổi mức.

## 7. Cấu hình triển khai và kiểm tra

| Profile | Cách sử dụng Z |
| --- | --- |
| `n8r2_ptz` | Bản không tải dùng terminal. Cần arm và có STEPS/CYCLE |
| `n8r2_z_compare` | Tên build phục vụ so sánh. Hiện dùng cùng thuật toán full-step có tăng giảm tốc với bản không tải |
| `n8r2_mission_ptz` | Pi điều phối HOME và PRESET theo nhiệm vụ. STEPS/CYCLE chỉ có trên bản không tải |
| `n8r2_mission_ptz_hold` | Bổ sung `PTZ_HOLD` để giữ tĩnh pha Z và PWM Pan ở vị trí đã đạt, thu hồi quyền phát bước PTZ khi giữ. Pi kiểm tra trạng thái giữ trước khi cho xe chạy |

Pi dùng các giai đoạn HOME, đặt tư thế Pan–Z, kiểm tra vị trí ước tính rồi giữ hoặc chụp tùy cấu hình. Khi kết thúc nhiệm vụ, logic hiện tại tìm HOME, đưa đầu camera về tư thế đỗ rồi STOP. Xem [station_task.py](../../../edge/src/pbl6_edge/ptz/station_task.py) và [platformio.ini](../platformio.ini).

Từ thư mục gốc `PBL6-v2`, mở terminal điều khiển bản không tải qua COM10 bằng lệnh sau.

```powershell
& "$HOME/.platformio/penv/Scripts/python.exe" scripts/ptz_control.py --port COM10
```

Thử với trục không tải và cách xa hai đầu. Kiểm tra `status`, rồi gửi lần lượt `arm`, `full 36`, `full -36` và chờ `EXECUTED` sau từng lệnh. Mỗi lệnh tương ứng khoảng 1 mm. Khi đã thấy trục đi cả hai chiều và xác nhận chiều âm hướng về MIN, có thể thử `home`. Nếu trục rung, kẹt hoặc không nhả công tắc, dừng bằng `!`. Thoát bằng `quit`.

Các kiểm thử trên máy tính bao phủ chuỗi pha hai chiều, quãng lẻ, chống dội, giới hạn sau HOME và lấy mốc từ nhiều vị trí. Các cấu hình trong bảng đã biên dịch thành công. Việc nạp và đọc trạng thái COM10 đã được xác nhận. Tốc độ thực, mô-men khi nâng và độ lặp lại của HOME cần đo trên cơ cấu thật. Xem [phase92_test.cpp](../test/phase92_test.cpp), [PTZ_MANUAL.md](PTZ_MANUAL.md) và [hợp đồng JSONL](../../../contracts/ptz_jsonl_v1.md).
