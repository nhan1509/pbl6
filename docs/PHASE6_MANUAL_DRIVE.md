# PBL6 · Bảng điều khiển thủ công và ghi dữ liệu

## Mục đích

`scripts/manual_drive.py` cung cấp camera IMX708 trực tiếp, telemetry Serial V1 và điều khiển hướng/tốc độ cho các lượt khảo sát ngắn. Nó chỉ phát lệnh PWM thủ công sau khi người vận hành nhấn ARM và firmware FIELD quảng bá `manual_pwm=1`. ESP32 vẫn thực thi giới hạn, interlock, heartbeat và lease; Pi không điều khiển GPIO.

Giao diện hỗ trợ tiến, lùi, rẽ trái/phải khi tiến hoặc lùi, slider tốc độ, STOP/DISARM, E-STOP, CLEAR_FAULT và lưu mẫu ảnh cùng encoder/telemetry/lệnh. Dữ liệu được ghi vào thư mục session riêng, `events.jsonl` giới hạn 20.000 bản ghi và ảnh PNG chỉ được lưu khi người vận hành nhấn nút.

Thông số PWM: tiến 0–255; lùi 0–180; lease MCU tối đa 200 ms, mỗi lệnh Pi dùng 150 ms. Giữ nút gửi lệnh mỗi 80 ms; mất cập nhật trong 300 ms dẫn đến STOP. Nhả nút dừng bánh nhưng giữ phiên ARM; STOP khóa phiên. Phiên manual tối đa 120 giây từ ARM khi MCU đã nhận SET_MANUAL_PWM; phiên autonomous FIELD vẫn tối đa 10 giây. Hết phiên manual báo MANUAL_LIMIT; CLEAR_FAULT và ARM lại thủ công. Firmware khóa loại lệnh PWM đầu tiên trong mỗi phiên, không cho đổi giữa manual và autonomous.

## Ghi chú về encoder và dữ liệu

Encoder trên firmware hiện chỉ báo số đếm unsigned. Log lưu nguyên count và quãng đường tích lũy (65 mm đường kính bánh, 20 xung/vòng theo cấu hình dự án) cùng PWM có dấu đã phát. Chiều đi trong bản ghi phản ánh lệnh PWM, không khẳng định chiều đo độc lập của encoder. Không dùng bản ghi để hardcode tuyến/điều khiển tự động trước khi đối chiếu ảnh và xác nhận chiều quay thực tế từng bánh.

Mỗi session lưu `events.jsonl` và thư mục `frames/`. `sample_saved` liên kết ảnh gốc với frame camera, lệnh PWM, encoder và telemetry gần nhất. Các dòng `drive_sample` được lấy tối đa 10 Hz trong lúc điều khiển.

## Chạy trên Raspberry Pi

Trước hết cần nạp thủ công firmware `n8r2_pwm_field` đã build từ source cập nhật, khi nguồn tải motor/L298N đã ngắt. Không dùng firmware cũ: ứng dụng không cho ARM nếu không nhận `manual_pwm=1` trong HELLO. Build trên laptop bằng:

```powershell
pio run -d firmware/esp32s3 -e n8r2_pwm_field
```

Nạp firmware theo quy trình phần cứng đã xác minh; không cấp nguồn tải motor cho thao tác nạp. Sau đó, trên Pi:

```bash
cd ~/pbl6-vision-phase5
py="$HOME/pbl6-vision-phase1/.venv-vision/bin/python"
port=/dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_10:BD:A3:62:57:9C-if00
out="$HOME/pbl6-manual-$(date +%Y%m%d-%H%M%S)"
"$py" -u scripts/manual_drive.py --serial-port "$port" --host 127.0.0.1 --port 8082 --output "$out" 2>&1 | tee "$out.log"
```

Giữ terminal Pi chạy. Trong PowerShell trên laptop mở SSH tunnel:

```powershell
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:18082:127.0.0.1:8082 pi@192.168.2.2
```

Mở `http://127.0.0.1:18082/`, dán token hiển thị ở terminal Pi. Token được tạo mới mỗi lần chạy, không ghi vào file log hoặc dữ liệu session. Dùng tunnel SSH; không expose cổng manual drive lên LAN. Dừng chương trình bằng Ctrl+C. Nút STOP/DISARM luôn khóa session. E-STOP giữ lỗi và cần thao tác CLEAR_FAULT riêng.

## Kiểm tra trước khi ARM

- Xe được kê chắc chắn để bánh không chạm đất cho lần kiểm tra giao diện đầu tiên; không để dây vướng bánh.
- Nguồn, L298N, motor và interlock đã được kiểm tra; emergency stop có thể chạm tới ngay.
- Status hiện camera streaming, Serial LOCKED, `manual_pwm=1`, hai encoder valid và telemetry/encoder mới.
- Thử từng bánh ở tốc độ thấp; kiểm chứng chiều vật lý của PWM dương/âm bằng mắt. Đừng suy ra chiều encoder từ count tăng.
- Lưu mẫu tại các mốc đường thẳng, đầu cua, giữa cua và cuối cua; ghi nhãn sau khi tải file về hoặc thêm nhãn vào API.
- Trước lượt chạy trên mặt đường, dọn tuyến trống và có người đứng sẵn tại STOP. Thử ngắn và thấp tốc độ; không dùng chế độ này như autonomous.

## Trạng thái nghiệm thu

Phần mềm giao diện và contract đã có host tests. Kết nối IMX708, firmware mới, hướng quay, dừng vật lý, deadman khi đóng tab/mất tunnel và thu thập dữ liệu trên Pi còn `HARDWARE_TEST_PENDING`. Bản build không tự nạp firmware hoặc ARM động cơ.
