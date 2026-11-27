# ESP32 — dò line 4 mắt còn tốt và L298N

Bản firmware mới độc lập chỉ có đọc 4 mắt, debounce, PD bám line, motor và
Serial. Không có sonar, né vật cản, encoder, Pi/UART protocol, watchdog encoder
hoặc state machine né. Không cần kết nối các phần cứng đó để chạy.
Bỏ mắt giữa bị hỏng: GPIO32 không được khởi tạo hoặc đọc. Rút dây tín hiệu
mắt giữa khỏi ESP32. Bốn đầu vào còn lại có thể là S1, S2, S4, S5 của BFD-1000
hoặc D0 của bốn module line riêng, miễn mức điện áp và mức nhận đen phù hợp.

Source cũ, kể cả thay đổi chưa commit, đã chuyển nguyên vẹn ra ngoài dự án:
`../archive/pre_line_only_20261127_044137/`. Nó không được biên dịch vào firmware.
Sketch tên cũ `../esp32_line_3sensor_ultrasonic_avoid/*.ino` nay chỉ include
trực tiếp source mới này, không giữ thuật toán cũ. Source của sketch cũ đã
lưu tại `../archive/legacy_sketch_20261127_075123/`. PlatformIO vẫn là luồng
build ESP32 đã kiểm chứng; entry .ino được kiểm tra compile/link trên host.

## Tăng lực đơn giản — 2026-11-27

BASE mặc định 135. Cua nhẹ ổn định theo mắt trong khoảng 109/186 PWM;
cua gấp cho bánh trong lùi PWM135, bánh ngoài tiến 210–220. Cua phải đảo hai bánh.
Đổi chiều đi qua PWM0 trong một chu kỳ điều khiển trước khi cấp chiều mới.
Bánh vừa bắt đầu chạy dùng PWM190 trong 70ms, sau đó trở về PWM danh định.
Xung không lặp lại khi bánh vẫn chạy hoặc chỉ đổi mẫu line. Khi cua, tăng lực
bánh trong được giới hạn theo tỷ lệ PWM để không lấn át bánh ngoài.

Ramp dùng PWM danh định riêng. Xung không chặn vòng lặp; hết hạn ở lần tick
kế tiếp. Tìm lại line không dùng tăng lực: pivot tối đa PWM120/250ms;
khoảng mù giữa PWM90 tối đa 120ms. S và các điều kiện dừng vẫn ngắt motor.
F/B/L/R vẫn chạy 700ms: 70ms đầu tăng lực, phần còn lại ở BASE.

Tham số trong include/Config.h: DEFAULT_BASE_PWM, TURN_BOOST_PWM,
HARD_TURN_PWM, HARD_TURN_REVERSE_PWM, START_BOOST_PWM và START_BOOST_MS.
Đây là PWM không có phản hồi tốc độ; không tự nhận biết tải hoặc giữ vận tốc
thực tế trên đường gồ ghề. Sau khi nạp, thử F/B/L/R khi kê bánh rồi đặt xe lên
line và gửi A. Nếu quá nhanh, gửi S, 120 rồi A để thử BASE thấp hơn.

## Đấu dây

ESP32 DevKit V1 38 chân, ESP32-WROOM; số GPIO không phải số thứ tự chân header.
Trái/phải tính theo hướng xe tiến.

| Tín hiệu | GPIO | Vị trí ngang so với tâm xe |
| --- | --- | --- |
| Line ngoài trái | 16 | -3 cm |
| Line trong trái | 36 / VP | -1 cm |
| Line trong phải | 39 / VN | +1 cm |
| Line ngoài phải | 17 | +3 cm |
| L298N ENA / IN1 / IN2 | 25 / 26 / 27 | Motor trái |
| L298N ENB / IN3 / IN4 | 33 / 18 / 19 | Motor phải |

GPIO36/39 chỉ dùng INPUT, không có điện trở kéo nội. Đầu ra cảm biến cần mức
điện áp 3,3V phù hợp, không để thả nổi. GND cảm biến, ESP32 và L298N dùng chung.
Không nối đầu ra 5V trực tiếp vào GPIO ESP32. Không nối NEAR/CLP.
Nếu dùng BFD-1000, cấp 3V3 theo module hỗ trợ và xác định đúng S1–S5 theo cách
lắp thực tế; không mặc định S1 ở bên trái. Thứ tự 4 bit log là ngoài trái,
trong trái, trong phải, ngoài phải, không còn bit của mắt giữa.

Motor dùng nguồn riêng phù hợp motor; bỏ jumper ENA/ENB trên L298N để ESP32
điều khiển PWM. Không lấy nguồn motor từ chân 3V3. Khi đổi dây cần ngắt nguồn.
Nếu thử F mà một bánh quay ngược, kiểm tra cực motor hoặc chỉnh
INVERT_LEFT_MOTOR / INVERT_RIGHT_MOTOR trong include/Config.h.

## Build và nạp

Mở terminal tại thư mục chứa platformio.ini:

```powershell
$pioPython = "$env:USERPROFILE\.platformio\penv\Scripts\python.exe"
& $pioPython -m platformio run -e esp32devkit_v1
& $pioPython -m platformio run -e esp32devkit_v1 -t upload --upload-port COM7
& $pioPython -m platformio device monitor -p COM7 -b 115200 --dtr 0 --rts 0 --echo --filter send_on_enter --eol LF
```

Ctrl+C đóng Monitor trước khi nạp. Tốc độ nạp 115200. Platform được ghim
pioarduino 55.03.33 / Arduino ESP32 3.3.3 như cấu hình trước.
Không còn env Pi hoặc env esp32_diagnostic; mặc định build bản line-only.

## Lệnh Serial

Nhập từng lệnh rồi Enter; cũng chấp nhận lệnh sau 20ms không có byte mới.

| Lệnh | Hành động |
| --- | --- |
| A | Bắt đầu bám line nếu có một nhóm mắt nhận line hợp lệ |
| S hoặc M | Dừng ngay khi lệnh được xử lý; chốt trạng thái dừng |
| D | Xem RAW, LINE, mức đen, vị trí line, tốc độ và PWM |
| Q | Bật/tắt in D tự động mỗi 500ms; mặc định bật |
| P0 | Dừng, chọn LOW là màu đen |
| P1 | Dừng, chọn HIGH là màu đen; mặc định khi khởi động |
| 1–180 | Đặt tốc độ cơ sở; 1–89 được nâng thành 90, mặc định 135 |
| 0 | Dừng xe |
| F / B / L / R | Thử tiến/lùi/xoay trái/phải ở tốc độ BASE trong 700ms rồi tự dừng |

Lệnh tốc độ >180 bị từ chối. P0/P1 và tốc độ chỉ lưu RAM, reset sẽ trở lại
mặc định trong Config.h. Thay tốc độ không tự bật chạy. Sau mất line phải
đặt lại xe lên line rồi A; không tự khởi động lại khi cảm biến thấy line.

## Quy trình test trước khi chạy

1. Giữ bánh khỏi mặt đất, gửi S. Thử F/B/L/R, xác nhận đúng hướng và tự dừng.
2. Đưa 4 mắt còn tốt qua nền trắng/đen, dùng Q hoặc D. RAW là mức điện thô, LINE là
   kết quả đã quy đổi: bit 1 nghĩa là đen. Thứ tự luôn từ trái sang phải.
3. Nếu nền trắng LINE=1111, gửi P1 hoặc P0 phù hợp để nền trắng là 0000.
   Kiểm tra mỗi mắt đổi đúng bit. Hai mắt trong cùng trên đen phải là 0110,
   có vị trí 0 và xe đi thẳng; chỉ mắt trong trái là 0100, trong phải là 0010.
4. Nếu cả trắng/đen đều ra cùng RAW, không thể sửa bằng đảo mức: kiểm tra nguồn,
   dây, mặt cảm biến và độ cao. Nếu nhấc cảm biến làm ESP32 reset, cần xử lý lỗi
   nguồn/đường reset/phần cứng trước. Firmware này không tự restart khi mất line.
5. Đặt xe xuống để một/hai mắt còn tốt thấy line, thử tốc độ 135 mặc định,
   gửi A. Không khởi chạy từ 0000; dùng S để dừng.

Ví dụ với mặc định P1, hai mắt trong cùng thấy đen:

```text
RAW=0110 LINE=0110 BLACK=HIGH POS_CM=0.00 BASE=135 PWM=0,0 MODE=STOP ACTION=READY_STOPPED
```

## Điều khiển

4 mắt có vị trí -3, -1, +1, +3 cm: hai mắt trong cách tâm 1cm, mắt ngoài
cách mắt trong cùng bên 2cm. POS_CM là trung bình vị trí các mắt thấy đen,
không phải phép đo chính xác liên tục giữa các mắt;
PD có EMA sai số/đạo hàm, chu kỳ 10ms. GPIO debounce riêng 5ms. Lệch trái làm
bánh trái chậm hơn bánh phải, và ngược lại. Tốc độ cơ sở tối đa 180, PWM
bánh ngoài khi cua tối đa 220; PWM chạy luôn ≥90.
Mắt trong dùng PD và boost bánh ngoài; mắt ngoài hoặc cặp mắt cùng bên
(1000/1100 hoặc 0001/0011, |POS_CM|>=2) cho bánh trong lùi, bánh ngoài tiến
chạy để pivot ôm cua. Khi base135, ổn định là khoảng 109/186 theo mắt trong,
và -135/210 khi cua gấp (đảo hai bánh khi cua phải). Base cao có thể nâng bánh
ngoài tới 220. Về giữa 0110 thì xóa ngay lỗi lái cũ, đặt mục tiêu hai bánh
bằng BASE; khi đổi phía line thì bỏ độ trễ lỗi khác dấu. Ramp tăng 12 PWM/10ms;
PWM danh định từ 90 tăng dần, có xung khởi động như mô tả trên. Bánh cần dừng giữ 0. Ở giới hạn tối thiểu,
bánh trong có thể dừng để tạo chênh lệch rẽ.

Chỉ chấp nhận một nhóm bit 1 liên tục trong 4 mắt còn tốt, gồm cả 0110.
Toàn đen 1111 hoặc nhóm rời như 1001/0101 dừng và chốt.
Không có mắt giữa nên 0000 có thể là mất line hoặc line hẹp lọt khoảng mù.
Nếu mất line sau lệch trái/phải, xe pivot chậm về phía line vừa thấy tối đa
250ms ở PWM120, ACTION=RECOVER_LEFT/RIGHT; không tiếp tục đi thẳng lúc vừa mất line ở cua.
Nếu vừa thấy giữa 0110 thì chỉ đi thẳng chậm tối đa 120ms (CENTER_GAP_MS).
Hết hạn vẫn 0000 thì chốt STOP_LINE_LOST. Mới bật không được bắt đầu bằng 0000.
Không tự chọn nhánh giao lộ. F/B/L/R là test motor 700ms, không đọc line để dừng test.
Không có phát hiện vật cản hoặc phát hiện kẹt motor trong bản này.

Nếu line quá hẹp để hai mắt trong nhận được khi xe nằm giữa, phần mềm không
thể phân biệt chắc chắn line ở khoảng mù với nền trắng. Cần chỉnh khoảng cách
mắt/bề rộng line hoặc thay mắt hỏng; không tăng thời gian chạy mù tùy tiện.
Hệ số PD là giá trị khởi đầu, cần chỉnh trên xe; không thể bảo đảm xe chạy
được nếu cảm biến không đổi trạng thái hoặc ESP32 đang reset do phần cứng.

## Cấu trúc và kiểm thử

- include/PinConfig.h: chỉ chân line và motor.
- include/Config.h: PWM, PD, debounce và đảo hướng motor.
- src/LineFollower.h/.cpp: đọc line, điều khiển, Serial và dừng.
- src/main.cpp: duy nhất setup/loop.
- test/: Arduino mock, 16 pattern/PD/debounce/khoảng mù/polarity/PWM/Serial và liên kết main thật.

Chạy test host với g++:

```powershell
$runner = [scriptblock]::Create([IO.File]::ReadAllText((Join-Path (Get-Location) 'test/run_host_tests.ps1')))
& $runner -ProjectDirectory (Get-Location).Path
```

Xem [docs/VALIDATION.md](docs/VALIDATION.md) để biết kết quả thực tế. Test host
không thay cho kiểm thử motor/cảm biến/nguồn trên xe.
