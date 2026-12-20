# Phase 5 · Kết quả hồi quy

Lượt kiểm tra 09/12/2026 thực hiện trên Windows với test host, Serial mock và build ESP32-S3.

| Hạng mục | Trạng thái | Kết quả |
| --- | --- | --- |
| Phase 1–4 và Serial V1 | PASS | `scripts/check.py` chạy 47 test edge, 5 contract và 4 integration. Codec C++ và Python kiểm tra 18 vector dùng chung, gồm bốn frame profile Phase 5. Boot mock và interlock Arduino bench đạt. `firmware/esp32s3/test/run_host.py` đạt partition, boot và các bộ test ESP32-S3 Phase 1, 2A và Phase 4. |
| Native N8R2 · profile Phase 5 | PASS | Mock HAL xác nhận safe mode từ chối ARM, khóa vì thiếu hiệu chuẩn, tách ACK/DONE, trùng lệnh giữ lease cũ, hết lease ngắt PWM, token cũ bị từ chối, reconnect và STOP khóa đầu ra. |
| Pi SerialService và Vision → STOP | PASS | 11 test Phase 5 bao phủ kết nối lại, reboot, Pi restart, ưu tiên STOP, mock lỗi encoder, heartbeat/lease, dữ liệu lỗi hoặc stale, IMAGE_SPACE và camera fault. |
| Replay CLI Vision → Serial mock | PASS | Cua tổng hợp tạo `SET_WHEEL_SPEED`, mock phát xung encoder. Khi mất line, Pi gửi STOP, nhận ACK/DONE và telemetry về target 0. |
| Build cho ESP32-S3 | PASS | `n8r2`, `n8r2_serial_bench` và `n8r2_bench` build thành công. |
| USB CDC Pi–ESP32-S3 ở chế độ khóa | PASS | Sau khi nối Pi vào cổng USB native đúng thiết bị, log có ACK/DONE cho HELLO và 13 bản telemetry đầy đủ. Tất cả báo LOCKED/STOPPED, armed=false, target=0, PWM=0 và fault=NONE. |
| Rút và cắm lại USB trong `SERIAL_CONNECTED_SAFE` | PASS | Log 30 giây ghi disconnect và mất đường dẫn by-id khi rút, sau đó HELLO/ACK/DONE mới khi cắm lại. Cả 96 bản telemetry trong lượt đều báo armed=false, target/PWM hai bánh bằng 0. Lượt kết thúc bằng `reason=closed`. |
| Encoder truyền qua USB khi quay tay | PASS theo xác nhận người vận hành | Mẫu gửi kèm báo `LOCKED`, cả hai kênh hợp lệ. Giá trị tích lũy 21/22 xung tương ứng 0,214/0,224 m. Hai chênh lệch theo từng vòng được người vận hành xác nhận, ảnh chụp log chỉ có mẫu cuối. |
| Camera thật cùng Serial ở chế độ khóa | PASS cho nhận diện, mất line, phục hồi và khóa đầu ra | Lượt thử lại: `TRACKING` từ frame 1, `LOST` tại frame 236, trở lại `TRACKING` ở frame 455. Cả 130 bản telemetry đều có `armed=false` và PWM hai bánh bằng 0. |
| Độ ổn định telemetry sau sửa, chỉ Serial và có camera | PASS theo xác nhận người vận hành | Hai lượt 60 giây với driver ESP-IDF bản 5.0.2 được xác nhận đạt. Lượt có camera áp dụng tiêu chí một handshake, không timeout giữa lượt và đóng cổng bình thường. Trước bản sửa, lượt 30 giây có hai timeout, lượt 60 giây có bốn timeout; motor vẫn khóa qua các lần nối lại. |
| Khôi phục USB sau khi reset ESP32 với cáp đang cắm | PASS với 5.0.3 | Pi tự nhận HELLO DONE với boot ID mới sau 0,822 giây kể từ lúc báo mất kết nối. Telemetry cuối xác nhận xe vẫn khóa. Lượt cũ từng lỗi ENOENT khi mở lại đường dẫn by-id. |
| ARM và vòng kín trên giá kê | HARDWARE_TEST_PENDING | Thiếu bảng feedforward và PI đã xác minh. Cấu hình bàn giao giữ khóa hiệu chuẩn. |

Kết quả tốc độ và encoder của lượt mock chỉ mô tả mô phỏng. [Lệnh chạy](PHASE5_SERIAL_INTEGRATION.md) · [Quy trình xác minh trên Pi](PHASE5_HARDWARE_VALIDATION.md).

## Chẩn đoán handshake trên Pi

Người vận hành báo `/dev/ttyACM0` mở được nhưng HELLO nhiều lần hết hạn ACK/DONE. Chưa có banner và log UART0 tương ứng để xác định nguyên nhân. Bản `5.0.1-phase5-serial` xếp hàng phản hồi V1 và gửi từng đoạn theo dung lượng bộ đệm USB. UART0 ghi `phase5_usb rx=… valid=… tx=… dropped=… queued=…`. `tx` đếm frame đã chuyển hết vào bộ đệm USB, còn log Pi ghi `rx_bytes` và `rx_frames` khi mất kết nối. Lượt kết nối lại trên phần cứng đang chờ xác minh.

Lượt thử tiếp theo xác nhận gói Pi đã in bộ đếm mới. Tất cả các phiên hết hạn đều ghi `rx_bytes=0, rx_frames=0`. Pi chưa nhận byte phản hồi nào, nên chưa có dữ liệu để quy lỗi cho CRC hoặc parser. Cần đối chiếu danh tính `/dev/ttyACM0`, banner firmware và bộ đếm UART0 trong cùng lượt thử.

Trong lần điều tra reset, kernel Pi từng tạo `ttyACM0` cho cả cầu UART `1a86:55d3` và USB native Espressif `303a:1001` ở các thời điểm khác nhau. Lần USB native cuối cùng xuất hiện lúc 1772,116 s, kernel ghi ngắt ở 1943,753 s, và không có sự kiện enumerate tiếp theo trong log đã gửi. Kiểm tra sau đó không thấy `303a:1001` hoặc cổng ACM. Chưa có banner UART0 sau reset để xác nhận ESP32 đã boot lại.

Người vận hành xác nhận cổng USB màu đen trên Pi 4 hoạt động với cáp USB native của ESP32-S3. Lượt 30 giây với đường dẫn by-id ghi ba HELLO có ACK/DONE, gồm một lần nối lại sau khi thiết bị USB biến mất và một lần sau `Telemetry timeout`. Cả 126 bản telemetry đều báo `armed=false` và PWM hai bánh bằng 0. Log ứng dụng không chứa boot ID để xác định riêng sự kiện reset MCU. Kết quả khôi phục kết nối ở cổng đã chọn đạt theo log; bài reset có xác nhận boot riêng vẫn chờ bằng chứng nếu cần nghiệm thu riêng.

Trong lượt điều tra telemetry 60 giây, người vận hành không thấy thiết bị USB mới trong kernel log. Các mốc disconnect/enumerate của device number 10/11 được xác nhận là log cũ, chưa thể ghép với timeout của lượt hiện tại. Cần đối chiếu log ứng dụng với log kernel mới và bộ đếm UART0 `phase5_usb` trong cùng lượt để xác định phía ngừng truyền.

Lượt chỉ Serial trong 60 giây tiếp theo vẫn có hai `Telemetry timeout`, cả hai lần handshake lại thành công. `dmesg --follow-new` không báo USB detach/enumerate trong phép đối chiếu người vận hành gửi. Log UART0 cho thấy `tx` tiếp tục tăng, `queued=0` và `dropped=640` không tăng trong đoạn ghi. Bộ đếm `tx` chỉ xác nhận firmware đã chuyển frame vào bộ đệm USB, nên kết quả không xác nhận đã giao tới Pi.

Firmware `5.0.2-phase5-serial` chuyển riêng đường USB native Phase 5 từ Arduino HWCDC sang driver USB Serial/JTAG của ESP-IDF, với I/O không chờ và bộ đệm TX/RX cố định. UART0 báo `phase5_usb_driver=IDF_JTAG ready=1` khi driver khởi tạo thành công. Thử đối chứng 60 giây chỉ Serial, sau đó 60 giây với camera trên cùng cổng. Kết quả phần cứng bản sửa vẫn là `HARDWARE_TEST_PENDING`.

Người vận hành xác nhận lượt thử chỉ Serial sau bản 5.0.2 không còn timeout và xác nhận PASS cho lượt 60 giây có camera sau khi lọc các mốc HELLO/đóng cổng. Kết quả áp dụng cho chế độ `SERIAL_CONNECTED_SAFE` với cổng USB màu đen của Pi đang thử. ARM thực, vòng kín có tải, waveform ENA/ENB và watchdog khi motor được cấp quyền vẫn chờ kiểm tra phần cứng.

Trong lượt `BENCH_INTEGRATION` kế tiếp, firmware từ chối `ARM` với `SESSION`, sau đó xuất hiện timeout và các lần nối lại. Tất cả 139 bản telemetry đầy đủ trong log vẫn báo `armed=false`, PWM hai bánh bằng 0. Chưa xác nhận được lỗi `CALIBRATION_PENDING` trên phần cứng từ lượt này. SerialService được cập nhật để kết nối lại ngay khi MCU báo mất phiên, hủy ARM cũ và ghi `boot_id`, `bench`, `calibrated` trong HELLO DONE. Test mock xác nhận cần gửi ARM mới sau reconnect.

Lượt `BENCH_INTEGRATION` sau cập nhật xác nhận HELLO DONE với `bench=true`, `calibrated=false` và boot ID `2DC35CEA`. Lệnh ARM seq 2 bị từ chối với `CALIBRATION_PENDING`: PASS cho khóa ARM trước hiệu chuẩn trên phần cứng. Sau đó log còn một `Telemetry timeout` và một HELLO DONE mới với cùng boot ID trước khi đóng bình thường. Độ ổn định của lượt bench này chưa đạt.

Lượt bench 60 giây tiếp theo có bốn timeout và năm HELLO DONE, cùng boot ID `2DC35CEA`. Tất cả dòng đã lọc hiện cùng dấu giờ, nên không dùng mẫu đó để xác định khoảng cách giữa các lần timeout. Bản Pi bổ sung giờ và `elapsed_s` trên từng bản ghi. Khi đang khóa và thiếu telemetry 450 ms, dịch vụ gửi một `STATUS_REQUEST` chỉ đọc để chẩn đoán. Sau mốc 800 ms mà vẫn thiếu telemetry, dịch vụ xử lý timeout như cũ. Kiểm thử mock xác nhận bản tin telemetry trong cửa sổ probe được ghi riêng và ACK/DONE của probe không thay thế telemetry. Chờ lượt kiểm thử trên Pi.

Sau khi đổi hai cáp USB-C, Pi nhận đúng `usb-Espressif_USB_JTAG_serial_debug_unit_10:BD:A3:62:57:9C-if00` trỏ tới `/dev/ttyACM0`. Log `SERIAL_CONNECTED_SAFE` xác nhận handshake và telemetry. Bản dán bị cắt ở cuối nên không xác nhận từ log này rằng lượt chạy đủ 10 giây hoặc đóng cổng bình thường.

Lượt `BENCH_INTEGRATION` 60 giây với probe ghi ba lần mất phiên ở giây 16,59, 34,78 và 46,77. ESP32 trả NACK `SESSION` cho từng `STATUS_REQUEST` sau khoảng 11 ms. Cả bốn HELLO DONE đều có boot ID `2DC35CEA`. Lượt kết thúc bằng `reason=closed` ở giây 60,11. Kết quả ổn định của lượt này là **FAIL**.

Bản `5.0.3-phase5-serial` lọc tín hiệu báo mất USB khi chưa ARM, với cửa sổ tối đa 600 ms cho mỗi lần tín hiệu mất liên tục. Khi đã ARM, tín hiệu báo mất USB vẫn làm firmware ngắt phiên ngay. UART0 thêm bộ đếm `recovered` và `disconnects` để đối chiếu. Kiểm thử host đạt cho giữ phiên qua gián đoạn ngắn, ngắt ngay khi đã ARM và đủ 600 ms qua mốc tràn bộ đếm thời gian.

`scripts/check.py` đạt 49 test edge, 5 test contract, 4 test tích hợp và 18 vector Serial dùng chung.

**PASS — Độ ổn định Serial 60 giây khi khóa.** Kết quả trên Pi với `n8r2_serial_bench` bản 5.0.3, từ log `/home/pi/pbl6-phase5-503-20261129-005254.log`. Log lọc có một HELLO DONE ở giây 0,386, boot ID `14B65EC2`, `bench=true` và `calibrated=false`. Lượt nhận 600 frame Serial (59.502 byte), không có probe, timeout hay nối lại. Cổng đóng bình thường ở giây 60,095. Telemetry gần nhất cách thời điểm đóng 109 ms.

**PASS — Reset ESP32 khi giữ nguyên cáp USB.** Log `/home/pi/pbl6-phase5-reset-20261129-005746.log` ghi mất kết nối ở giây 5,742 và HELLO DONE mới ở giây 6,564. Boot ID đổi từ `14B65EC2` sang `2EFDE3DC`. Pi trở lại `LOCKED`. Telemetry cuối báo `STOPPED`, `armed=false`, `fault=NONE`, target và PWM hai bánh bằng 0. Cổng đóng bình thường ở giây 45,110. Symlink theo by-id trỏ tới `ttyACM0` sau phép thử.

Lượt camera cùng Serial với firmware 5.0.3 trong `/home/pi/pbl6-phase5-503-camera-20261129-011038.log` đạt phần Vision. Log chuyển từ `TRACKING` qua `LOST` khi che line rồi trở về `TRACKING`. Phần ổn định Serial của lượt này **FAIL**: timeout ngay sau HELLO DONE đầu tiên, rồi nối lại với cùng boot ID `2EFDE3DC`. Telemetry cuối vẫn báo `STOPPED`, `armed=false`, target và PWM hai bánh bằng 0.

CLI Phase 5 được đổi thứ tự khởi động để nạp OpenCV và mở camera trước khi bắt đầu worker Serial và tính thời lượng bài thử. Các thời hạn telemetry, heartbeat và lease giữ nguyên. Kiểm thử host và CLI ở chế độ mock đạt.

**PASS — Thử lại Camera + Serial trên Pi ở chế độ khóa.** Một HELLO DONE ở giây 2,821 với boot ID `2EFDE3DC`. Vision chuyển `TRACKING → LOST → TRACKING`. Log lọc không ghi timeout, probe hay nối lại. Lượt nhận 606 frame Serial và đóng cổng bình thường ở giây 63,059 tính từ lúc mở chương trình, gồm thời gian khởi tạo camera trước bài thử 60 giây.

**PASS — `E_STOP` và `CLEAR_FAULT` qua USB Serial khi xe đang khóa.** Log ghi ACK/DONE cho `E_STOP` seq 2, `STOP` tự động seq 3 và `CLEAR_FAULT` seq 4. Telemetry ở giây 34,219 báo `FAULT` với lỗi `E_STOP`. Telemetry cuối ở giây 60,016 báo `LOCKED` với lỗi `NONE`. Cả hai mẫu đều ghi `STOPPED`, `armed=false`, target và PWM hai bánh bằng 0. Cổng đóng bình thường ở giây 60,094 sau khi nhận 609 frame Serial.

**PASS theo xác nhận người vận hành — ENA/ENB trong lúc boot và reset.** Người vận hành báo hệ thống hoạt động bình thường và chốt đạt bài kiểm tra. Hồ sơ hiện chưa kèm capture ENA/ENB để đối chiếu xung ngắn.

Người vận hành kết thúc bài dò ngưỡng PWM và chốt PWM 170/255 ở 20 kHz, đảo chiều điện cả hai bánh cho hướng tiến logic. Profile Serial hiện có `maxDuty=170` và `inverted={true, true}`. Hai mẫu đo ở PWM 120/255 đều trả `COMPLETE` với 0 xung: trái 1.000.005 µs và phải 1.000.004 µs. PWM 170/255 là mức đã chốt cho cấu hình, còn tốc độ thực và vòng kín ở mức này chưa được xác minh. `calibrated=false` tiếp tục khóa ARM cho đến khi có hiệu chuẩn hợp lệ.

**PASS — Kiểm tra khóa liên động và khởi tạo watchdog bằng console `n8r2_bench`.** Firmware báo `task_watchdog=ARMED` và boot ở `IDLE_LOCKED`. Lệnh tốc độ khi chưa ARM trả `NOT_ARMED`, sau `ARM LIFTED` trả `CALIBRATION_PENDING`. `CLEAR_FAULT` trả `CLEAR_REJECTED` khi `fault=NONE`. Sau `STOP` và `!`, console báo `STOPPED`, `permit=0` và PWM hai bánh bằng 0. Lượt thử chưa có bánh quay hoặc sự kiện watchdog hết hạn.
