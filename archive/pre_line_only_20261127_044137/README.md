> BẢN GHÉP PI: đọc [docs/GHEP_VOI_PI.md](docs/GHEP_VOI_PI.md). PlatformIO mặc định bật Pi; lệnh A/F cũ không cấp quyền chạy. Tài liệu gốc dưới đây mô tả chế độ độc lập.

# PBL6 Autonomous Car

## Chẩn đoán reset độc lập

Env `esp32_diagnostic` chỉ build `src/diagnostics/main.cpp`: UART0, lý do
reset và uptime mỗi giây, không khởi tạo module xe/GPIO ngoại vi. Env mặc định
`esp32devkit_v1` loại file này khỏi build và vẫn chạy firmware xe.

Tắt nguồn, tháo toàn bộ ngoại vi/nguồn motor; chỉ nối ESP32 qua USB. Đóng
Monitor rồi nạp bản kiểm tra riêng (tạm thay chương trình đang chạy trên bo):

```powershell
& "$env:USERPROFILE\.platformio\penv\Scripts\python.exe" -m platformio run -e esp32_diagnostic -t upload --upload-port COM7
& "$env:USERPROFILE\.platformio\penv\Scripts\python.exe" -m platformio device monitor -e esp32_diagnostic -p COM7 -b 115200 --dtr 0 --rts 0 --echo
```

Chờ 60 giây không nhấn EN/BOOT, thử gõ D: phải có `[DIAG RX] byte=68`, và
`[DIAG ALIVE] uptime_ms=...` tăng đều. Nếu vẫn lặp DIAG BOOT/reset khi chỉ có
USB, kiểm tra cáp, cổng USB, nguồn bo và mạch reset; chưa thể kết luận chip hỏng.
Nếu chẩn đoán ổn nhưng firmware xe reset trong cùng điều kiện đấu nối, tiếp tục
khoanh vùng khởi tạo/interrupt/GPIO của xe. Không coi test Serial là kiểm chứng
toàn bộ chức năng phần cứng. Không tắt brownout/watchdog để che reset.

Sau khi kiểm tra, đóng Monitor và nạp lại firmware xe bằng env
`esp32devkit_v1` như hướng dẫn bên dưới. Env chẩn đoán không đọc line/sonar
và không nhận lệnh chạy xe/Pi.

## Dò line BFD-1000 5 kênh

Đã thay bộ đọc 3 mắt bằng 5 mắt: ngoài trái GPIO16, trong trái GPIO36 (VP),
giữa GPIO32, trong phải GPIO39 (VN), ngoài phải GPIO17. NEAR/CLP để hở, không dùng.
Xem [HARDWARE.md](docs/HARDWARE.md) để nối nguồn 3V3 và kiểm tra mức BLACK_LEVEL.

Lệnh D hiển thị `LINE L5=abcde` theo thứ tự trái sang phải; 1 nghĩa là thấy
line đen sau cấu hình mức kích hoạt. Line ở giữa là `00100`, nền trắng `00000`.
Mỗi mắt debounce độc lập. PD dùng trung bình trọng số -2, -1, 0, +1, +2;
các nhóm tách rời/all-black dùng hướng trước và giảm tốc thay vì coi là tâm line.
Mất line giữ recovery có giới hạn, không tự chọn nhánh giao lộ. Các pha tìm lại
line và encoder monitor dùng đủ 5 mắt. Hệ số PD giữ nguyên, cần hiệu chỉnh trên xe.
Sonar, encoder, motor và giao thức Pi không đổi; nhánh này vẫn bật Pi mặc định,
nên dùng lệnh RUN/HOLD của Pi theo tài liệu ghép Pi, không dùng A để bỏ qua khóa.

## Board và PlatformIO

**Cập nhật theo yêu cầu vận hành:** mọi đầu ra motor khác 0 có độ lớn PWM
ít nhất 90, gồm tiến/lùi, xoay, dò line, phục hồi line, né và bù encoder.
Lệnh dừng/bánh đứng yên vẫn là 0. Tốc độ Serial 1–89 được nâng lên 90;
0 vẫn giữ nguyên. Các mức giảm tốc/UNKNOWN cũng tối thiểu 90.
Khởi động bắt đầu tại 90 rồi ramp lên; đổi chiều có một chu kỳ PWM 0.
Khi giới hạn tốc độ chỉ 90 và hiệu chỉnh line không thể tạo chênh lệch PWM,
bánh trong dừng để xe vẫn rẽ được.

Người dùng xác nhận **ESP32 DevKit V1, 38 chân**. `platformio.ini` chọn
`esp32doit-devkit-v1` theo tên DevKit V1, monitor 115200 baud. Board ID được
đối chiếu với [tài liệu PlatformIO](https://docs.platformio.org/en/latest/boards/espressif32/esp32doit-devkit-v1.html).
Số chân header không được dùng để thay đổi bất kỳ GPIO nào của firmware.

Platform được ghim ở pioarduino **55.03.33**, cung cấp Arduino ESP32 **3.3.3**;
không dùng mặc định một platform có core 2.x. Tham khảo
[release gốc](https://github.com/pioarduino/platform-espressif32/releases/tag/55.03.33).
Build ESP32 đã SUCCESS ngày 2026-11-22 sau khi sửa package thư viện cài dở;
chi tiết nằm trong [VALIDATION.md](docs/VALIDATION.md).

1. Cài VS Code và PlatformIO IDE theo [hướng dẫn chính thức](https://docs.platformio.org/en/latest/integration/ide/vscode.html).
2. Mở **thư mục này** trong VS Code, không mở sketch cũ để nạp firmware mới.
3. Dùng terminal PlatformIO, tại thư mục chứa `platformio.ini`:

```text
pio run -e esp32devkit_v1
pio run -e esp32devkit_v1 -t upload
pio device monitor -b 115200
```

Đã chạy build và tạo firmware.bin. Chưa chạy upload hoặc kiểm thử trên bo.

## Cấu trúc

| Thư mục | Vai trò |
| --- | --- |
| `include/` | GPIO, tham số không đổi, enum/struct dùng chung |
| `src/drivers/` | L298N, line, sonar và ISR encoder |
| `src/control/` | PD line, chuyển động encoder, thuật toán né |
| `src/safety/` | Clearance, giới hạn cơ khí, ABORTED và encoder monitor |
| `src/app/` | Điều phối, chuyển trạng thái và thực thi lệnh |
| `src/communication/` | Parser không chặn, logger, snapshot/telemetry |
| `src/core/` | Một RobotContext dùng chung và chu kỳ điều khiển |
| `test/` | Test host, đối chiếu bản gốc và bản modular |
| `docs/` | Phần cứng, kiến trúc, FSM, giao thức, mapping và kết quả kiểm chứng |

`src/main.cpp` là entry point firmware duy nhất: setup/loop gọi RobotApp.
Mã snapshot gốc chỉ ở `test/fixtures`, không nằm trong cây `src`, không được
biên dịch vào firmware. Không còn phụ thuộc sketch cũ hay thư mục test ngoài dự án.

## AUTO / MANUAL và Serial

| Lệnh | Chức năng được giữ nguyên |
| --- | --- |
| `A` | AUTO; chặn nếu đang ABORTED, giữ các cảnh báo sonar chưa giải quyết |
| `S` / `M` | Dừng, về MANUAL |
| `F` / `B` | Tiến / lùi thủ công |
| `L` / `R` | Xoay trái / phải thủ công |
| `D` | Snapshot line, sonar, mode/action, encoder và quá trình né |
| `E` | Xung, quãng đường và giám sát encoder |
| `Z` | Xóa encoder khi MANUAL và PWM cả hai bằng 0 |
| `0`–`255` | Đặt baseSpeed; mặc định 90 |

Kết thúc lệnh bằng LF/CR, hoặc để parser nhận sau 20 ms không có byte mới.
Mỗi vòng chỉ xử lý tối đa 16 byte; giới hạn lệnh 31 ký tự và ký tự kết thúc.
Giữ giới hạn D một snapshot/250 ms. Mỗi nhóm log có separator 50 dấu `-`.

Kê bánh để kiểm tra F/B/L/R, E và Z; dùng D kiểm tra LCR khi đặt từng mắt trên
line và các số đo sonar. Sau ABORTED: đọc FAILED_STATE/REASON, kiểm tra tình
huống rồi gửi S, A; không tự động khởi động lại từ trạng thái này. Chế độ thủ
công giữ nguyên chính sách điều khiển trực tiếp, không bổ sung bộ bảo vệ AUTO.

## GPIO và hiệu chuẩn

Xem [HARDWARE.md](docs/HARDWARE.md). Encoder vẫn để PPR 20, bánh 6.5 cm như bản
gốc; không tự đổi thông số chưa đo. Khoảng cách tâm bánh 13 cm, thân 16 × 25 cm.
Refactor không xử lý thêm các hạn chế của encoder D0, phản xạ sonar hay hiệu
chuẩn PD. Những điểm chưa sửa được ghi trong tài liệu kiến trúc/kiểm chứng.

## Test host

Cần g++ trên PATH. Từ thư mục dự án, PowerShell cho phép chạy script:

```powershell
./test/run_host_tests.ps1
```

Nếu chính sách máy chặn file `.ps1`, không cần đổi chính sách hệ thống; có thể
đọc và chạy nội dung runner với đường dẫn dự án truyền rõ:

```powershell
$runner = [scriptblock]::Create([IO.File]::ReadAllText((Join-Path (Get-Location) 'test/run_host_tests.ps1')))
& $runner -ProjectDirectory (Get-Location).Path
```

Runner biên dịch từng `.cpp` độc lập, kiểm tra PWM tối thiểu, ramp/đổi chiều,
bù encoder, line/recovery, manual và dừng khẩn cấp, rồi liên kết `main.cpp`
production trên mock Arduino. Output nằm ở `%TEMP%/pbl6-host-tests`, kết quả
hiện tại ở `motor-pwm-results.json`.
Các test refactor cũ và trace gốc vẫn được giữ làm bằng chứng lịch sử;
`-LegacyRefactorChecks` chỉ phục vụ đối chiếu bản refactor cũ, không còn là
điều kiện PASS cho firmware đã chủ đích thay đổi PWM theo yêu cầu này.
Đây là test host; không thay cho cross-compile hoặc đo timing trên ESP32.

Xem [VALIDATION.md](docs/VALIDATION.md) để phân biệt các kiểm tra đã chạy với
các thao tác build/upload chưa thực hiện.

Tài liệu chi tiết: [kiến trúc](docs/ARCHITECTURE.md),
[ánh xạ hàm gốc](docs/FUNCTION_MAP.md), [FSM](docs/STATE_MACHINE.md),
[Serial](docs/SERIAL_PROTOCOL.md), [danh sách file thay đổi](docs/FILE_CHANGES.md).

## Lỗi cài môi trường build trên Windows

`uv installation via pip failed` xảy ra trước biên dịch C++. Dùng Python riêng
của PlatformIO, tránh kích hoạt `.venv` của dự án khác:

```powershell
$pioPython = "$env:USERPROFILE\.platformio\penv\Scripts\python.exe"
& $pioPython -m pip install uv
& $pioPython -m platformio run -e esp32devkit_v1
```

`MissingPackageManifestError` có thể do package cài dở. Khi kiểm tra ngày
2026-11-22, package `framework-arduinoespressif32-libs` trong `.platformio/packages`
thiếu `package.json`. Bản lỗi đã được chuyển nguyên vẹn vào
`.platformio/repair-backups/framework-arduinoespressif32-libs-20261122-033617`
để PlatformIO cài lại đúng bản 3.3.3 từ cấu hình hiện tại.
Không tạo manifest giả hoặc đổi phiên bản framework để bỏ qua lỗi.

Đợi cả bước cài đặt hoàn tất, không chỉ dòng `Unpacking 100%`: PlatformIO còn
chuyển thư viện từ cache sang packages. Không chạy nhiều build/cài package đồng
thời. Khi build báo SUCCESS mới dùng `-t upload`.
---------
Giữ nút BOOT trên bo để nạp code
```text
& "$env:USERPROFILE\.platformio\penv\Scripts\python.exe" -m platformio run -e esp32devkit_v1 -t upload --upload-port COM7
```
---------
Để điều khiển qua terminal
```text
& "$env:USERPROFILE\.platformio\penv\Scripts\python.exe" -m platformio device monitor -p COM7 -b 115200
```
