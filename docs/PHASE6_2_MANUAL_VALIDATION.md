# Phase 6.2 — Giai đoạn A

## Audit

- Browser gửi bearer token, HTTP xử lý JSON trước khi kiểm tra quyền; lỗi 401/501 ở bản đầu đã được sửa.
- `ManualConsole.arm()` trước đây bật permit trước khi gửi ARM_PWM. Trong khoảng chờ ACK/DONE, publisher thấy Serial LOCKED và xóa permit. Đây là race có thể tái hiện trên host, chưa xác nhận là nguyên nhân duy nhất trên xe.
- Pi cần HELLO FIELD `ol=5,pwm_max=255,field=1,manual_pwm=1`, telemetry và encoder mới, không fault, PWM bằng 0. MCU còn kiểm tra token phiên, boot ID và interlock DriveController. ACK và DONE được phân biệt.
- Sau sửa, ARM chờ DONE hữu hạn, báo NACK của MCU hoặc ARM_TIMEOUT. Khi timeout hoặc mất kết nối, permit bị thu hồi. Mất cập nhật lệnh khi đang giữ nút dẫn đến STOP. Nhả nút bình thường đưa PWM về 0.
- MCU giữ lease, watchdog, giới hạn FIELD 10 giây, phân quyền recovery và MotorCommandArbiter. Giao thức V1 hiện không truyền chuỗi firmwareVersion, vì vậy UI hiển thị profile thực nhận và version unknown. Phiên bản trong source hiện là 6.1.3-straight-reapproach; không dùng giá trị này để giả định phiên bản MCU đang chạy.

## File cập nhật

- `scripts/manual_drive.py`: xử lý ARM chờ phản hồi, mã lỗi cụ thể, trạng thái firmware/encoder/owner và deadman.
- `edge/src/pbl6_edge/communication/serial_service.py`: capability PWM công khai, metadata HELLO, STOP khi SET_MANUAL_PWM bị NACK.
- `edge/tests/test_manual_drive.py`: kiểm tra race ARM với phản hồi MCU trì hoãn.

## Kết quả

| Hạng mục | Trạng thái |
|---|---|
| Manual Drive host tests (4) | PASS |
| SerialService tests (22, môi trường có OpenCV) | PASS |
| Build `n8r2_pwm_field` | PASS |
| SSH tới Pi 192.168.2.2 | HARDWARE_TEST_PENDING (timeout) |
| Xác nhận capability trên ESP32 thật | HARDWARE_TEST_PENDING |
| ARM, hướng quay và dừng thực tế trên giá kê | HARDWARE_TEST_PENDING |

## Xác minh phần cứng trước giai đoạn B

Dùng hướng dẫn `PHASE6_MANUAL_DRIVE.md` và gói `pbl6-phase6-2-stage-a.tar.gz`. Chỉ nạp FIELD sau khi xác nhận ngắt nguồn tải. SSH tunnel dùng strict host checking và alias tomato. Nếu host key thay đổi, kiểm tra trực tiếp trên Pi bằng `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`, đối chiếu fingerprint đã biết trước khi cập nhật known_hosts.

Mở UI, nhập token mới, kiểm tra REAL_HARDWARE, firmware profile PHASE5/ol=5, manual PWM có, encoder valid và ARM READY. Khi kê xe thử ARM, chờ ARM_CONFIRMED rồi giữ/nhả từng nút và xác minh PWM/encoder. Thử STOP, E-STOP và mất cập nhật browser. Giai đoạn B–E tiếp tục sau khi xác nhận điều khiển thực tế theo thứ tự trong yêu cầu Phase 6.2. Bộ capture 1787 frame đã có trong `data/corner-captures/pbl6-corner-manual-20261129-140941` và được giữ nguyên.
