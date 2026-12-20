# Kiểm thử firmware Uno

Vector giao thức dùng chung và chương trình C++ host ở `tests/contract/`. Lệnh `python scripts/check.py` chạy kiểm thử trên máy phát triển. Gate G1 và G6 trong kế hoạch kiểm thử dành cho bench.

## Thử linh kiện thật qua USB

Giữ Uno trên bàn, tách servo khỏi cơ cấu và tháo motor Z khỏi tải. Ngắt nguồn khi đấu hoặc đổi dây. Đóng Serial Monitor cũ và rút kết nối với Pi. Cấp nguồn riêng cho cơ cấu theo đúng thông số từng linh kiện, nối chung GND tín hiệu với Uno. Nối vào Uno các đường tín hiệu và GND của bộ nguồn; giữ đường cấp nguồn cơ cấu riêng với đường 5V USB.

| Thiết bị | Dây tín hiệu | Chuẩn bị |
|---|---|---|
| Limit dưới/trên | D2/D3 | Nối COM về GND và NC về chân tín hiệu của từng công tắc. Sketch bật pull-up nội. |
| Servo Pan/Tilt | D9/D10 | Thử từng servo đã tháo tải. Chừa khoảng trống vì xung đầu tiên có thể kéo trục về gần vị trí giữa. |
| Driver Z | D4–D7 → IN1–IN4 | Chỉ dùng lệnh Z sau khi xác nhận driver là ULN2003, mức điện áp phù hợp và đúng thứ tự IN. Gắn dấu lên trục hoặc quan sát LED driver nếu trục dịch chuyển ít. |

Từ thư mục gốc trong PowerShell, thay `COM5` bằng cổng Uno.

```powershell
pio device list
pio run -d firmware/arduino_ptz -e uno_bench -t upload --upload-port COM5
pio device monitor -d firmware/arduino_ptz -e uno_bench --port COM5 --baud 115200 --eol LF --filter send_on_enter
```

Màn hình báo `mode=bench state=idle` khi reset. Nếu đã qua dòng này, gõ `?` rồi Enter. Gửi từng lệnh một và chờ phản hồi.

| Lệnh | Kết quả cần quan sát |
|---|---|
| `l` | Cả hai `CLOSED` khi thả. Giữ nhấn từng công tắc rồi gửi lại `l`. Công tắc tương ứng phải báo `OPEN`. Thả và kiểm tra lại. |
| `p` rồi `P` | Chờ `state=done device=servo` sau mỗi lần. Pan nhận hai đích xung 1400 và 1600 µs. |
| `t` rồi `T` | Tương tự cho Tilt. |
| `f` rồi `r` | Chỉ chạy khi cả hai công tắc đều đóng. Driver kích lần lượt một cuộn, bốn bước mỗi lệnh. Kiểm tra hai chiều và cuộn về LOW khi xong. Thử gửi `f` khi đang giữ một công tắc mở, Uno phải in `state=rejected reason=limit_open_or_unwired`. |
| `!` | Dừng phần xuất xung và nhả các cuộn Z khi Uno nhận ký tự. Khi cần dừng ngay, ngắt nguồn cơ cấu. |

Thông báo `done` cho biết Uno đã phát xong tín hiệu. Xác nhận chuyển động bằng quan sát. Chế độ này phục vụ thử từng linh kiện, với một đầu ra chuyển động tại một thời điểm.

Kết thúc bench, ngắt nguồn tải, thoát monitor bằng **Ctrl+C** rồi nạp lại firmware mặc định.

```powershell
pio run -d firmware/arduino_ptz -e uno -t upload --upload-port COM5
```
