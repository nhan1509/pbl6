# Phase 8 – Mission Management

Ngày 21/12/2026. Trạng thái triển khai phần mềm: PASS trong phạm vi kiểm thử offline. HARDWARE_TEST_PENDING cho mission mới.

## Audit trước triển khai

- `scripts/phase6_autonomous.py` là entry point Phase 6/7. `AutonomousController` điều khiển Pure Pursuit; `ExperimentalCornerController` sử dụng phản hồi encoder, wheel map có tải, các giá trị hiệu chỉnh cua trái/phải và vision alignment. Lượt experimental `both` đọc tuyến SVG và kết thúc tại giới hạn segment; `--marker-stop` khóa và kết thúc process khi nhận STATION hoặc END. Phase 7 có live monitor và replay độc lập tại `scripts/marker_replay.py`.
- `LiveMarkerMonitor` ghép quan sát camera với mẫu encoder bằng timestamp, nội suy giữa hai mẫu thô, kiểm tra khoảng cách, xác nhận cụm 1/2/3 vạch và khóa sự kiện STATION/END cho caller. Phase 8 giữ nguyên logic quan sát, thêm ACK nội bộ để nhả sự kiện đã xử lý, giữ lịch sử gộp vạch. Timestamp frame được ghi cùng event.
- `SerialService` giữ một giao dịch V1 đang xử lý và một slot motion mới nhất. `ACK` xác nhận tiếp nhận, `DONE` xác nhận hoàn thành. ESP32 `MotionLink` giữ quyền ARM, STOP/E_STOP, PWM lease và watchdog. `DriveController` và `MotorCommandArbiter` sở hữu đầu ra phần cứng. Firmware experimental ol=6 giới hạn 60 giây/ARM. Station STOP vẫn có thể ARM lại trong cùng session với boot ID và arm token.
- `scripts/manual_drive.py` có server điều khiển thủ công riêng. `NativeUsbTransport` dùng exclusive access trên POSIX để tránh hai tiến trình dự án mở cùng cổng serial. Firmware vẫn từ chối trộn lệnh manual/autonomous trong một ARM.
- Baseline trước sửa: 165/165 edge unit test PASS. Camera Brio, 320×240, profile 130 mm, GPIO, wheel map, motor calibration, encoder và các profile Phase 1–7 giữ nguyên.

## Kiến trúc

`scripts/phase8_mission.py` là entry point riêng. USB camera và pipeline hiện tại phát VisionResult và PathTrackingResult. Marker monitor phát sự kiện có nguồn gốc encoder. Navigation tạo PWM dự kiến. MissionManager quyết định quyền publish qua MotorPort vào SerialService. ESP32 xác thực lease và thực thi qua arbiter.

Runtime làm tươi local motion permit trong mỗi vòng ARMING/MOVING; nếu vòng điều khiển treo, lease 180 ms vẫn hết hạn. Sau ARM DONE, runtime bỏ frame đã dùng để xác nhận ARM và chờ frame camera kế tiếp trước khi publish PWM đầu tiên. Các PWM tiếp theo chỉ publish khi frame còn hạn với biên 20 ms dưới giới hạn `SerialService.motion_age_s=180 ms`; frame quá sát hạn được bỏ qua để không làm MissionManager fault ngay ở lệnh đầu tiên. ESP32 lease/watchdog và giới hạn 180 ms không đổi.

Navigation dùng `ExperimentalCornerController(dynamic=True)`. Đoạn thẳng có horizon điều khiển tự mở rộng theo encoder, không kết thúc theo mốc 600 mm. Khi ba frame khác nhau có ground curvature, heading và bằng chứng line đen nhất quán, controller xác định chiều cua từ ảnh và tạo cung hình học 250 mm của sân thử nghiệm. Dùng nguyên tham số điều khiển/pwm/encoder đã hiệu chỉnh; sau cung trở lại đoạn thẳng và tiếp tục tìm cue mới. Không đọc SVG trong mode mission. Độ chính xác xác nhận điểm bắt đầu cua bằng camera và ổn định toàn tuyến cần thực nghiệm. Các cue logic được kiểm thử mô phỏng, chưa nghiệm thu chạy động.

## State machine

```mermaid
stateDiagram-v2
    [*] --> IDLE
    IDLE --> PRECHECK: START
    PRECHECK --> ARMING: fresh camera/encoder, serial LOCKED, capability
    ARMING --> NAVIGATING: ARM DONE
    NAVIGATING --> STATION_STOPPING: STATION
    STATION_STOPPING --> STATION_TASK: STOP DONE, zero PWM, encoder stable
    STATION_TASK --> PRECHECK: task completed
    ARMING --> STATION_EXIT: station rearm DONE
    STATION_EXIT --> NAVIGATING: clearance and clear line
    NAVIGATING --> END_STOPPING: END
    STATION_EXIT --> END_STOPPING: END
    END_STOPPING --> COMPLETED: confirmed stop
    NAVIGATING --> PAUSED: PAUSE
    PAUSED --> PRECHECK: confirmed stop and RESUME
    PAUSED --> STATION_TASK: resume interrupted task
    NAVIGATING --> FAULT_STOP: fault
    STATION_TASK --> FAULT_STOP: task/serial failure
    NAVIGATING --> ABORTED: ABORT/E_STOP
```

START ghi nhận marker và tiếp tục NAVIGATING. STATION nhận STOP đúng một lần từ sự kiện cụm mới. Chờ DONE của STOP hiện tại, serial LOCKED, hai PWM 0, encoder mới và số đếm ổn định ít nhất 0,5 s. Sai số dừng ước lượng phải nằm trong 25 mm. Task chỉ bắt đầu sau các điều kiện này. Sau task hoàn thành, PRECHECK rồi ARM_PWM lại bằng quyền mission đã được cấp từ START. PAUSE/ABORT/E_STOP và fault ngăn tự động ARM. Tại END xác nhận dừng và kết thúc process, không tự động tạo mission mới.

Marker dedup dùng tâm cụm theo encoder tuyệt đối, số đếm tại frame, vị trí vạch cuối, lịch sử MarkerSequence và trạng thái station. Giữ monitor hoạt động trong STATION_TASK và STATION_EXIT. Khi cua không có vùng quan sát marker hợp lệ, reset ứng viên quan sát, giữ baseline và lịch sử vạch đã commit. Station ID S01, S02… tạo theo thứ tự thực tế. Không khai báo số trạm trước.

## Task Executor và cấu hình

`StationTaskExecutor` trong `edge/src/pbl6_edge/mission/ports.py` cung cấp `start_task`, `poll_status` (RUNNING/COMPLETED/FAILED), `cancel_task`. `MockStationTaskExecutor` giả lập 3 giây bằng monotonic deadline, không sleep trong vòng lặp. Phase 9 có thể cài adapter PTZ tại interface này. Không điều khiển PTZ thật trong Phase 8.

`edge/config/phase8_mission.json` version 1 chứa task 3 s, stop stable 0,5 s, stop timeout 3 s, arm timeout 5 s, marker clearance 50 mm, dedup 30 mm, vùng độ cong quan sát 2,5–7 m⁻¹, hướng tối thiểu 0,25 rad, xác nhận 3 frame và bán kính 0,25 m. `--task-seconds` cho phép thay thời gian mock. Marker stop tolerance dùng cấu hình Phase 7 25 mm. Trong lúc task LOCKED, serial worker tiếp tục đọc telemetry và gửi probe khi cần. Heartbeat motion theo V1 chỉ được phát khi ARM.

## Rà soát ràng buộc

| Ràng buộc | Loại | Quyết định |
|---|---|---|
| RIGHT_STALL, LEFT_STALL | A | Giữ phát hiện stall của firmware và controller, không tự clear fault |
| local_interlock, heartbeat, lease, mất serial | A | Giữ nguyên, mission fault stop |
| STOP ACK/DONE, PWM zero, encoder freshness | A | Thêm xác nhận ổn định encoder trước task và rearm |
| arc_yaw_correction_distance_limit | B | Giữ ngưỡng hiệu chỉnh Phase 6, đánh giá trên xe |
| Vision DEGRADED, lookahead loss | B | Dùng bounded curve fallback/vision reacquire hiện có; frame stale và camera fault dừng |
| experimental_route_complete | C | Mission sinh đoạn từ quan sát; không đọc SVG và không có đích route thử nghiệm |
| marker_not_found tại 600 mm | C | Chỉ giữ trong entry point thử Phase 7 |
| timeout 60 s | C | Mission không có timeout process 60 s. Profile riêng ol=7 bỏ FIELD_LIMIT 60 s cho autonomous; ol=6 giữ nguyên. Firmware manual vẫn có timeout 120 s |

Không sửa cấu hình PWM, wheel map, camera hoặc tham số cua cũ. Người dùng đã duyệt capability ol=7 và build offline; chưa nạp firmware. Cơ chế giao dịch và lệnh Serial V1 giữ nguyên. Vector `mission_hello` được thêm vào shared test.

## Test và giới hạn xác minh

| ID | Kết quả software | Bằng chứng |
|---|---|---|
| P8-01, 02, 03, 04, 05 | PASS | Mission manager và runtime mock, START, STOP một lần, chờ DONE/zero/stable, tự ARM sau mock task |
| P8-06, 07, 10 | PASS | Phục vụ hai marker riêng, bỏ lặp cụm, 20 trạm liên tiếp |
| P8-08, 14 | PASS mô phỏng | Cua động trái/phải, rolling straight, xác nhận ba frame, fallback và regression giới hạn |
| P8-09, 11, 12, 13 | PASS | END, task failure, mất serial, E_STOP khi thoát trạm |
| P8-15, 16, 17, 18 | PASS offline | PAUSE/RESUME, ABORT, khóa publish, capability gate, restart IDLE, POSIX exclusive chưa kiểm tra trên Pi |
| P8-19 | PASS | 176/176 edge tests, gồm 165 baseline |
| P8-20 | PASS mô phỏng | Runtime Serial mock START – hai STATION – END; scenario MissionManager + dynamic controller gồm hai STATION, hai cua phát hiện và END; toàn tuyến vật lý chưa kiểm chứng |

Host firmware tests, build `n8r2_pwm_mission`, 38 shared Serial vectors và `scripts/check.py` (47 integration tests) PASS. Dry-run runtime mock chỉ gửi HELLO/STOP, không gửi ARM_PWM hoặc SET_WHEEL_PWM. Pi không phản hồi ping/SSH ở 192.168.2.2 trong lần triển khai, chưa thể đồng bộ hoặc chạy dry-run hardware. Dùng gói cập nhật trong `releases/` khi Pi online.

## Triển khai và kiểm thử Pi

Từ PowerShell trong repository:

```powershell
scp -4 -o HostKeyAlias=tomato releases/pbl6-phase8-mission.tar.gz pi@192.168.2.2:/home/pi/
```

Trên Pi:

```bash
cd ~/pbl6-vision-phase5
tar -xzf ~/pbl6-phase8-mission.tar.gz -C .
py="$HOME/pbl6-vision-phase1/.venv-vision/bin/python"
"$py" -m py_compile scripts/phase8_mission.py edge/src/pbl6_edge/mission/manager.py
"$py" scripts/phase8_mission.py --help
port=/dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_10:BD:A3:62:57:9C-if00
run="$HOME/pbl6-mission-dry-$(date +%Y%m%d-%H%M%S)"
"$py" -u scripts/phase8_mission.py --mode AUTONOMOUS_DRY_RUN \
  --serial-port "$port" --experimental-wheel-map "$HOME/experimental-wheel-map.json" \
  --usb-profile edge/config/usb_webcam_measured_130mm.json --output "$run"
```

Dry-run giữ PWM thực tế 0/0, có ARM/STOP ảo để thử state machine bằng thao tác đẩy tay. Ngắt nguồn tải động cơ. Nhập START sau khi preview và serial sẵn sàng. Khi gặp STATION, ngừng đẩy cho encoder ổn định, đợi 3 s và chỉ đẩy tiếp sau STATION_EXIT. Nhập ABORT để kết thúc lượt. Preview dùng tunnel hiện có cổng 18081 tới 8081; các nút Start/Pause/Resume/Abort/E-STOP yêu cầu session token in tại terminal Pi. Có thể dùng các lệnh tương ứng trực tiếp từ console.

Firmware mission đã build offline. Sau khi người vận hành xác nhận nguồn tải motor đã ngắt và sẵn sàng nạp, dùng COM8 phù hợp:

```powershell
pio run -d firmware/esp32s3 -e n8r2_pwm_mission -t upload --upload-port COM8
```

Chỉ sau khi dry-run hardware đạt, kiểm tra đúng ol=7, công tắc dừng, vùng chạy trống và người vận hành sẵn sàng, chạy FIELD bằng lệnh sau:

```bash
cd ~/pbl6-vision-phase5
py="$HOME/pbl6-vision-phase1/.venv-vision/bin/python"
port=/dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_10:BD:A3:62:57:9C-if00
run="$HOME/pbl6-mission-field-$(date +%Y%m%d-%H%M%S)"
"$py" -u scripts/phase8_mission.py --mode AUTONOMOUS_FIELD \
  --serial-port "$port" --experimental-wheel-map "$HOME/experimental-wheel-map.json" \
  --usb-profile edge/config/usb_webcam_measured_130mm.json --output "$run"
```

Ở FIELD, khoảng không có xung ngắn dùng để kích hoạt `straight_stall_assist` chỉ tăng PWM hỗ trợ cho bánh tương ứng; không dùng riêng độ lệch thời điểm xung để dừng chuyến. Với encoder khoảng 10,2 mm/xung, ở tốc độ 0,028 m/s một xung có thể cách nhau khoảng 0,36 giây, nên ngưỡng hỗ trợ 0,30 giây không đủ để kết luận bánh đã kẹt. Hard-stop `stall_s` độc lập vẫn dừng xe nếu bánh thật sự không có tiến độ trong thời gian giới hạn. Dry-run giữ hành vi mô phỏng hiện có.

Lượt FIELD đầu đặt xe trên đoạn thẳng trước START, thử START – STATION – task – STATION_EXIT; sau đó thử cua và toàn tuyến. Nhập START một lần để cấp quyền mission. Kiểm tra:

```bash
grep -E '"event": "(mission_transition|mission_marker|marker_stop_confirmed|station_task_start|station_task_end|mission_recovery|mission_terminal_stop|mission_summary)"' "$run/mission.jsonl"
cat "$run/summary.json"
```

Checklist hardware: [ ] dry-run PWM 0/0; [ ] START; [ ] STATION STOP và đo sai số thước; [ ] task locked; [ ] tự tiếp tục; [ ] không đếm trùng; [ ] PAUSE/RESUME; [ ] E_STOP và mất serial; [ ] hai cua; [ ] nhiều trạm; [ ] END và đo sai số; [ ] toàn tuyến lặp lại. Tất cả HARDWARE_TEST_PENDING.

## File thay đổi

- Mission manager, task protocol, JSON config, entry point và web POST optional.
- Experimental corner dynamic navigation, marker ACK và timestamp.
- SerialService, MotionMock, NativeUsbTransport, capability ol=7 và firmware profile.
- Tests mission, dynamic corner, V1 capability, firmware host và runtime integration, shared Serial vector.

## FIELD – dừng trước STATION S01 (21/12/2026)

- Mission `3afa0f5ef51c43348595ca6d5db992e1`: `vision_reacquire_unavailable` sau 3,559 s, 367,6 mm, 0 trạm. Mission `c78ba9660f2f447d8e591d21bbd0bab8`: `motion_rejected` sau 3,389 s, 331,8 mm, 0 trạm. Cả hai STOP được xác nhận, PWM 0/0. FIELD toàn tuyến: FAIL ở các lượt này.
- Log cũ chỉ có lý do từ chối tổng quát, chưa đủ phân biệt frame quá tuổi, deadline, PWM không hợp lệ hoặc serial đã STOP. Không xác định nguyên nhân gốc là một lỗi cụ thể khi chưa có dữ liệu. Pi không phản hồi SSH trong lần phân tích.
- Giảm preview từ mỗi frame xuống 5 FPS như Phase 6; bỏ phép tính line/lookahead precheck lặp lại trong trạng thái di chuyển và bỏ xác minh ảnh cua khi hình học chưa đạt ngưỡng kích hoạt. Khi guard nghi ngờ marker, dùng tốc độ tiếp cận 0,08 m/s của Phase 7 ngay từ lúc chưa thấy vạch đầy đủ.
- Thêm `mission_motion_rejected` với tuổi frame/PWM/lý do thực tế; log trạng thái tại frame lỗi, 24 sự kiện serial gần nhất và lưu ảnh nguyên gốc/mask/scanlines/path quanh lần STOP trong `$run/diagnostics/`. Giữ nguyên hạn tuổi command 180 ms, lease, watchdog, interlock và giới hạn recovery.
- Thử lại trước START 200–250 mm tính từ trục bánh đến vạch đầu, dùng `--no-web` trong lượt kiểm thử chẩn đoán để loại tải JPEG. Field toàn tuyến vẫn cần xác nhận bằng lượt thử mới.

### Cập nhật sau khi truy cập Pi qua 192.168.137.117

- Đã đọc trực tiếp log `pbl6-mission-full-20261221-003354/mission.jsonl`, frame 397 và 418: `confirmed_bar_count=2`, `pending=true`, khoảng cách 239,9 và 316,5 mm; vẫn chưa có sự kiện marker. Hai lượt trước có mẫu tương tự. Đã phát hiện đủ hai vạch S01 nhưng chưa xác nhận hết cụm trước khi dừng. Lý do cấp serial tại lượt `motion_rejected` còn thiếu vì bản cũ chưa ghi chi tiết.
- Bổ sung cửa sổ đi qua marker quan sát thật, chỉ kích hoạt khi đã xác nhận ít nhất một vạch, vẫn còn cụm pending. Giới hạn tối đa 300 mm và 5 s từ lúc xác nhận, giữ tốc độ marker 0,08 m/s. Nếu vượt giới hạn thì STOP với `observed_marker_passage_limit`. Không dựa tọa độ SVG, không giảm giới hạn freshness hoặc lease.
- 178/178 edge tests, hai runtime integration tests PASS. Đã đồng bộ source lên Pi, kiểm tra hash, compile và entry point. Backup `pbl6-phase8-marker-passage-backup-20261221-004046`. Dry-run smoke `pbl6-mission-smoke-20261221-004132` đã nhận frame camera, Serial LOCKED, PWM 0/0, fault NONE. Vision LOST ở vị trí đặt xe lúc smoke, vì vậy cần đặt xe lại trên line để thực hiện lượt FIELD có người vận hành. Không nạp firmware.

### FIELD – đối chiếu hai lượt hoàn thành và cập nhật ngày 21/12/2026

Hai lượt `pbl6-mission-full-20261221-020316` và `020534` đều phục vụ sáu trạm rồi kết thúc với `end_confirmed`. Các số đếm dưới đây tính từ đầu cung, theo thứ tự trái/phải.

| Cung | Mục tiêu | Thực tế 020316 | Thực tế 020534 | Tiến sau xác nhận |
|---|---|---|---|---|
| Trái sau S02 | 58/97 | 60/99 | 61/100 | 56,2 và 51,1 mm |
| Phải sau S04 | 99/54 | 101/56 | 104/59 | 51,1 và 66,4 mm |

Giữ bán kính đường tâm 250 mm, khoảng cách hiệu dụng hai bánh 143/156 mm, bù góc 20°/10° và quãng tiến đặt trước 50 mm cho hai hướng. Encoder 20 xung/vòng với bánh 65 mm cho khoảng 10,21 mm/xung. Số đo thực tế có thể vượt mốc do thời điểm lấy mẫu.

- Lượt app `104749` và `105919` tiến 86,8 mm sau xác nhận phụ tại S02. Nhánh này nay lấy quãng tiến nhỏ hơn giữa 50 mm và phần còn lại đến 28 xung trung bình từ khi rời S02. Nhánh nhận theo hình học giữ cách tính Phase 8.
- Lượt `104749` ghi 58/98 xung ở frame 2595. Bộ điều khiển cũ vẫn đòi đúng 39 xung chênh lệch. Sau đó số đếm đứng ở 64/104 khi một mình bánh trái còn nhận PWM và ESP32 báo `LEFT_STALL`. Với `curve_s02_exit_overshoot_pulses=1`, chỉ cua trái đầu tiên sau S02 trong FIELD được chuyển sang căn hướng ra cua khi cả hai bánh đã đủ đích và bánh ngoài dư đúng một xung chênh lệch. Đặt 0 để yêu cầu khớp tuyệt đối. Khi encoder xác nhận bánh phải vẫn lăn, giữ cùng pha điều khiển với bánh trái để tránh xung khởi động lại. Log lưu `completed_segments[].s02_exit_overshoot_used`.
- Lượt `105744` sau S04 liên tục báo `marker_suspected` với 0 vạch, có hướng lái phải từ các hàng NORMAL nhưng vẫn ở đoạn thẳng rồi dừng do `vision_reacquire_unavailable`. Nhánh `S04_SUPPORTED_RIGHT` xét từ 20 đến 26 xung trung bình, chỉ khi có nghi ngờ marker nhưng bộ đếm vạch trống. Cần ba frame liên tiếp có line đen được kiểm chứng ở ít nhất ba hàng, lệch phải, hướng ≤ −0,25 rad và độ cong lái phải có độ lớn 2,5–7 m⁻¹. Mốc bàn giao muộn nhất đặt ở 27 xung, theo hai lượt đạt 25 và 27 xung. Log `s04_normal_observation` ghi lần lượt độ cong, độ lệch ngang và hướng. Hai nhánh phụ đều hủy khi marker xuất hiện hoặc frame hết hạn.

Kết quả mô phỏng dựa trên số đếm đã ghi, chưa đo sai số ngang thực tế. Giữ khóa chuyển động, bảo vệ kẹt bánh, giới hạn tìm lại line và cơ chế dừng hiện có. Cần kiểm thử FIELD sau cập nhật.

### FIELD – hiệu chỉnh điểm vào cua trái

| Lượt chạy | Sai số encoder S01 / S02 (mm) | Từ STOP S02 đến kích hoạt cua (mm) | Kết quả |
|---|---:|---:|---|
| `004309` | +10,7 / +3,1 | 275,7 | Dừng do mất line sau cua |
| `004417` | +2,9 / -0,7 | 224,6 | Dừng do mất line sau cua |
| `004517` | +3,9 / +1,4 | 260,4 | Dừng do mất line sau cua |

Người vận hành quan sát xe vào cua trái sớm khoảng 50 mm và lệch trái khi thoát cua. Log xác nhận phục vụ S01, S02 thành công, mục tiêu cung trái [55, 99] xung, cả ba dừng với `vision_reacquire_unavailable`. Khoảng cách encoder trong bảng tính từ trục bánh dừng S02 tới lúc bắt đầu ARC, chưa phải đo vị trí tiếp tuyến trên mặt đường. Các log này chưa ghi nhận sự kiện START riêng dù người vận hành đặt xe tại START.

Thêm `curve_entry_advance_left_m=0.05`, `curve_entry_advance_right_m=0.0`, timeout 1,5 s trong config Phase 8. Khi xác nhận hướng cua trái từ ba frame hợp lệ, tiến thêm khoảng năm xung trung bình hai bánh (51 mm với encoder hiện tại) ở tốc độ alignment đã có, giữ hướng bằng encoder. Sau đó mới kích hoạt ARC và đặt lại baseline tại vị trí bàn giao. Sai lệch yaw trong đoạn tiến được đưa vào phép tính góc còn lại. Ngừng nếu timeout hoặc phát hiện hướng cua đối nghịch. Không chỉnh tham số bám cung, PWM, khoảng dừng marker hay cấu hình cua phải. Event `mission_curve_entry` lưu frame xác nhận, số đếm trước/sau và quãng tiến thực tế. 180/180 edge tests và hai runtime integration tests PASS. Hiệu quả hiệu chỉnh vật lý chờ lượt FIELD mới.

### FIELD – xác nhận cua trái và hiệu chỉnh cua phải

Log `pbl6-mission-full-20261221-005131/mission.jsonl`: người vận hành xác nhận cua 1 hoạt động tốt. Event `mission_curve_entry` ghi frame xác nhận 823, bàn giao frame 844, encoder [828, 961] → [833, 966], tiến 51,1 mm trong 0,797 s. Encoder kết thúc cung trái 180°, Vision TRACKING và xe đi tiếp đến S03, S04. Sai số dừng ước lượng S01 −6,7 mm, S02 +5,7 mm, S03 +14,0 mm, S04 +8,4 mm, đều trong dung sai 25 mm. Cua phải hoàn thành −180° theo encoder nhưng Vision DEGRADED rồi `vision_reacquire_unavailable`, người vận hành quan sát vào cua sớm 40–50 mm.

Chốt `curve_entry_advance_right_m=0.05` tương tự cua trái, sử dụng chung logic giữ hướng và timeout 1,5 s hiện có. Cả hai hướng được hiệu chỉnh theo hình học và hướng quan sát, không theo thứ tự cua. 181/181 edge tests PASS. Hiệu quả cua phải và toàn tuyến chờ thử FIELD tiếp theo.

### FIELD – giảm sai số lượng tử hóa khi tiến vào cua

| Lượt | Encoder tiến thêm (trái/phải) | Quãng tiến (mm) | Mục tiêu cua trái | Kết thúc cua |
|---|---:|---:|---|---|
| `005131` | 5/5 | 51,1 | 55/99 xung | 180° encoder, TRACKING, qua S03/S04 |
| `005438` | 6/7 | 66,4 | 54/97 xung | 175,9° riêng cung, DEGRADED/LOST |
| `005548` | 5/6 | 56,2 | 54/97 xung | 175,9° riêng cung, DEGRADED/LOST |

Hai lượt mới nhất người vận hành thấy lệch trái sau cua 1, cả hai `vision_reacquire_unavailable` sau khi phục vụ S01 và S02. Encoder 20 xung/vòng có độ phân giải khoảng 10,2 mm/xung; chênh một xung trong một đoạn tiến 50 mm không đủ để kết luận góc quay thực tế 4,5°. Logic cũ trừ ngay một xung yaw khỏi góc cung, thay mục tiêu đã hiệu chuẩn từ 55/99 xuống 54/97. Đây là khác biệt quan sát được giữa hai lượt lỗi và lượt thành công, chưa chứng minh duy nhất nguyên nhân lệch vật lý.

Thêm `curve_entry_yaw_deadband_pulses=1`: lệch tối đa một xung trong đoạn tiến được coi là vùng chết encoder, giữ nguyên mục tiêu cung danh định; sai lệch từ hai xung vẫn được hiệu chỉnh theo logic cũ. Thêm `curve_entry_slow_remaining_m=0.02`: dùng tốc độ reacquire đã hiệu chỉnh 0,06 m/s cho 20 mm cuối đoạn tiến, giảm bước vượt ngưỡng do chu kỳ telemetry encoder. Giữ mức tiến 50 mm cả hai hướng, timeout, mẫu xác nhận curve, thông số cung và PWM. Event `mission_curve_entry` thêm `raw_entry_yaw_pulses` và `effective_entry_yaw_pulses`. 182/182 edge tests, hai runtime integration tests PASS. Kiểm thử thực địa lặp lại vẫn pending.

### FIELD – ba lượt sau vùng chết encoder

| Log | Kết quả | Quan sát thực địa |
|---|---|---|
| `005949` | S01, S02; cung trái [55,99] mục tiêu, [61,105] thực tế, 180°; cụm tiếp theo dừng lệch +35,3 mm, `marker_stop_error` | Bỏ S03 vật lý, dừng ở S04 |
| `010107` | S01, S02; cung trái [55,99] mục tiêu, [58,102] thực tế, 180°; `vision_reacquire_unavailable` | Lệch sau cua 1 |
| `010157` | S01, S02; cua trái 180°, tiếp tục đến cụm được đánh ID S03; dừng −5,5 mm; cua phải [101,53] mục tiêu, [107,59] thực tế, −180°; mất line sau cua | Bỏ S03 vật lý, dừng S04, lệch sau cua 2 |

Mission đặt ID theo thứ tự cụm nhận diện, nên S03 trong log có thể là S04 vật lý khi bỏ qua một cụm. Không sử dụng SVG để bù số trạm.

Ảnh lỗi `010107` không còn line đen đủ bằng chứng, còn `010157` thấy phần đen của marker/line bị cắt ở mép trái. Metadata cho thấy `straight_entry_offset_m` −58,4 mm và −82,5 mm. Cơ chế reacquire dùng khoảng cách đã hiệu chỉnh theo tham chiếu cung nhưng baseline phục hồi bằng 0; do đó lượt sau cua chỉ được đi thực tế khoảng 62 mm và 38 mm trước khi hết giới hạn giả định 120 mm. Góc odometry tương đối tham chiếu cũng còn sai khác tại điểm dừng. Đây là lỗi tính quãng đường phục hồi và thiếu chỉnh hướng hậu cua; không phải bằng chứng góc cung đã xác nhận sai. Log bỏ trạm có một vạch nhìn thấy ngay khi chuyển ARC sang STRAIGHT, `confirmed_bar_count=0`, rồi hết cụm không phát sự kiện.

Thay đổi:

- Mở quan sát marker ở 25% cuối cung (progress ≥0,75) vì camera phía trước trục bánh 150 mm. Cho phép line đen thẳng đã xác minh ở frame trước cụm tạo điều kiện sẵn sàng gộp vạch; không thay điều kiện xác nhận đủ số vạch, khoảng cách hay trailing clear. Log sequence ready/rejected, marker_rejected; cụm nghi ngờ có từ hai vạch nhưng bị loại sẽ dừng thay vì đi tiếp và đánh nhầm ID trạm sau.
- Tính giới hạn reacquire theo quãng đường encoder thực tế tính từ điểm thoát cua trong mission (120 mm như cũ). Khi chưa có đường tâm hiện tại, giữ tốc độ reacquire 0,06 m/s và chỉnh heading theo tiếp tuyến cung đã hoàn thành, với giới hạn curvature 2,5 m⁻¹ hiện có. Vision hợp lệ ưu tiên khi phục hồi. Không giữ lệnh cũ, không tăng phạm vi phục hồi, không dùng tọa độ SVG.
- Khi có ít nhất hai vạch được xác nhận thì giảm tốc tiếp cận cuối cụm từ 0,08 xuống 0,06 m/s để giảm quãng trôi STOP; giữ dung sai 25 mm và logic tác vụ/rearm.
- 184/184 edge tests và hai runtime integration tests PASS. Các kết quả thực địa mới chờ xác nhận, không đánh dấu toàn tuyến PASS.

### FIELD – hiệu chỉnh góc thoát cua trái theo quan sát thực tế

Hai lượt `010955` và `011101` tiến thêm lần lượt 56,2 và 51,1 mm, mục tiêu cung trái đều [55,99], thực tế [56,100] và [55,99], góc encoder 180°. Cả hai mất line sau cua; ảnh lỗi chỉ thấy nền trắng. Một vạch của S03 đã được xác nhận ở cuối cua nhưng sau đó không còn trong ảnh, cụm vẫn pending và xe đi tiếp tới giới hạn `observed_marker_passage_limit`. Người vận hành xác nhận xe chếch trái khoảng 20° so với line, trục bánh vượt S03. Đây là số đo góc quan sát vật lý, chưa phải số đo bằng thiết bị độc lập.

Hiệu chỉnh thử nghiệm `curve_left_exit_yaw_trim_deg=20` riêng cua trái trong mission: giảm mục tiêu góc encoder 180° xuống khoảng 160° (55/99 → 58/97 xung khi không có hiệu chỉnh entry yaw), giữ tổng quãng đường tâm cung gần như cũ (154 → 155 xung tổng). Giảm curvature tham chiếu tương ứng; giữ khả năng điều chỉnh bằng vision và các giới hạn hiện có. Hướng encoder tham chiếu phục hồi sau cua cũng bù cùng mức 20° để tránh tự quay lại phần vừa giảm. Nếu cuối cua có normal line đủ hỗ trợ, cho phép dùng các hàng NORMAL đã xác minh ngay cả khi guard nghi ngờ marker. Cua phải và các profile cua thử độc lập giữ nguyên.

Khi chỉ còn cụm pending lịch sử và không có bằng chứng line/marker hiện tại, không áp dụng cửa sổ marker 300 mm; trở lại quãng phục hồi thông thường 120 mm. Không vô hiệu hóa LOST, không giữ tâm ảnh cũ. 186/186 edge tests PASS; cần xác minh độ lệch góc thực tế, điểm thoát cua và dừng ở S03 trong lượt FIELD mới.

### FIELD – xác nhận hiệu chỉnh cua trái và bổ sung bù góc cua phải

Log `pbl6-mission-full-20261221-011925/mission.jsonl`: cua trái mục tiêu [58,97], thực tế [60,99], góc encoder 159,5°; Vision TRACKING sau cua, dừng ở cả S03 và S04. Sai số dừng S01 −6,5 mm, S02 −3,8 mm, S03 +1,2 mm, S04 −4,6 mm, đều trong dung sai 25 mm. Cua phải: mục tiêu [101,53], thực tế [113,65] (đi thêm 12 xung mỗi bánh, khoảng 122,5 mm tâm), encoder báo −180°, sau đó Vision LOST và `vision_reacquire_unavailable`. Người vận hành quan sát bánh trái nằm trên line, thân xe lệch khoảng 10° sau cua phải và camera ra khỏi vùng line.

Thêm `curve_right_exit_yaw_trim_deg=10`, giả định cua phải quay quá góc vật lý theo mô tả tương tự cua trái. Điều chỉnh mục tiêu encoder từ [101,53] xuống [99,54] khi entry yaw bằng 0 (khoảng −168,75° do lượng tử hóa encoder, mục tiêu hình học −170°), tổng xung 154 → 153. Hướng tham chiếu phục hồi cũng đặt −170° để giữ bù góc. Giữ `curve_left_exit_yaw_trim_deg=20`, các mức tiến 50 mm, PWM và cấu hình marker. 187/187 edge tests PASS; thử nghiệm vật lý cua phải và toàn tuyến vẫn pending.

### FIELD – tới S05 nhưng cụm chưa được xác nhận đầy đủ

Log `pbl6-mission-full-20261221-014124/mission.jsonl` xác nhận xe qua hai cua, phục hồi TRACKING sau cua phải và thực hiện S01–S04. Sai số dừng −6,3/−4,5/−5,6/−1,1 mm. Tại S05, hai tâm vạch 3,916758 m và 3,991776 m (cách 75,0 mm trong dung sai 65 ± 18 mm), nhưng thiếu hỗ trợ frame cho một vạch; `marker_rejected` rồi `marker_cluster_unconfirmed`, `FAULT_STOP`, STOP xác nhận và PWM 0/0. Mission kết thúc theo điều kiện lỗi, chưa phục vụ S05. Không phải timeout 60 s: mission chạy 64,78 s.

Đưa tốc độ tiếp cận cuối 0,06 m/s vào thời điểm xác nhận vạch đầu (trước đây cần hai vạch) để tăng số ảnh quan sát vạch còn lại. Giữ yêu cầu hai frame mỗi vạch và dung sai khoảng cách. Bổ sung `bar_support_frames`, `support_confirmed`, `spacing_valid` và `bar_spacing_m` trong sự kiện từ chối. 188/188 edge tests, hai runtime integration tests PASS. Đã cập nhật và kiểm tra compile trên Pi qua IP mới `192.168.137.144`, backup `pbl6-phase8-marker-support-backup-20261221-014542`. Lượt FIELD tiếp theo chờ xác nhận.

### FIELD – chính sách hoàn thành hành trình cho tất cả các trạm

Lượt `pbl6-mission-full-20261221-014655`: S01–S03 đã hoàn thành; S04 có hai vạch xác nhận từ frame 1624 đến frame 1715, Vision TRACKING và MCU fault NONE. Từ lúc bắt đầu xác nhận ở khoảng 2,4 m đến vị trí dừng 2,639 m, tốc độ tiếp cận thấp làm hết thời gian marker 5 s khi chưa commit cụm. Mission kết thúc `observed_marker_passage_limit`, STOP xác nhận PWM 0/0. Đây là giới hạn thử nghiệm, khác lỗi MCU.

Theo yêu cầu ưu tiên hoàn thành toàn tuyến:

- Marker passage: 300 → 350 mm, 5 → 9 s. Khi còn hỗ trợ line/marker hiện tại, không dùng thời gian làm lý do dừng độc lập. Giới hạn encoder, stall và freshness giữ nguyên; khi mất hỗ trợ hiện tại không kéo dài vùng phục hồi 120 mm.
- Cho phép cụm STATION/END có vạch thứ cấp chỉ xuất hiện một frame nếu tất cả vạch đều là quan sát đầy đủ hợp lệ, ít nhất một vạch được xác nhận nhiều frame, đúng khoảng cách và có leading/trailing clearance. Log `RELAXED_SECONDARY_SUPPORT`; giữ tiêu chí nghiêm ngặt ở Phase 7 và đối với START. Không tự thêm vạch thiếu hoặc tự đoán số trạm.
- Giữ dung sai nghiệm thu 25 mm trong mỗi event. Mission thử nghiệm tiếp tục task nếu sai số encoder đến 75 mm, STOP đã nhận DONE, PWM 0/0 và encoder ổn định. Ghi `mission_station_warning` và `station_warnings` trong summary khi vượt 25 mm. Sai số lớn hơn 75 mm vẫn fault. Summary ghi số marker được chấp nhận với hỗ trợ thứ cấp giảm.
- 191/191 edge tests và hai runtime integration tests PASS. Cấu hình cua, PWM, wheel map, camera, GPIO, Serial V1, watchdog, emergency STOP và interlock giữ nguyên. Chưa nghiệm thu vật lý toàn tuyến với chính sách mới.

### FIELD ? t?ch c?m marker khi ti?p c?n S06

L??t `pbl6-mission-full-20261221-015501` ho?n th?nh S01?S05. Kho?ng frame 2401 c? hai v?ch x?c nh?n v? ?nh line r?; frame 2431 c? ba v?ch x?c nh?n; frame 2461 b? g?p ?? reset v?i sequence_rejected=1. Frame 2496 d?ng ? 4,39548 m v? `observed_marker_passage_limit`. ?nh g?c cu?i v?n th?y hai v?ch ngang. Chu?i s? ki?n ph? h?p l?i g?p hai c?m li?n k?; ch?a c? t?a ?? t?ng v?ch trong log c? ?? x?c nh?n t?ng v?ch thu?c c?m n?o.

B? MarkerSequence gi? b?ng ch?ng hai frame clearance c?a c?m tr??c. Khi v?ch m?i c?ch xa h?n spacing+tolerance v? x?c nh?n v?ng v?ch tr??c tr?ng, gi? ri?ng c?m tr??c v? gi? v?ch m?i cho c?m sau. V?ch m?i n?m trong kho?ng c?ch c?ng c?m s? h?y closure. V?n ki?m tra kho?ng c?ch, support, ng??ng encoder tr??c khi ph?t s? ki?n. Log th?m t?a ?? t?ng v?ch pending, support frames, closed_bar_count v? clear_frames. Test m? ph?ng STATION n?i END v?i c? kho?ng tr?ng to?n ?nh v? clearance c?c b? tr?n v?ch ??n sau.

192/192 edge tests, 2/2 runtime integration tests PASS. ?? c?p nh?t file Python tr?n Pi v? x?c minh c? ph?p, SHA-256; backup `pbl6-phase8-cluster-split-backup-20261221-020142`. L??t FIELD to?n tuy?n ti?p theo ch? x?c nh?n.
