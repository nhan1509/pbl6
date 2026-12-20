# Phase 4 · Xác minh trên giá kê

**HARDWARE_TEST_PENDING.** Các bài thử dưới đây do người vận hành thực hiện. Giữ xe trên giá kê cho đến khi tất cả bài thử cần thiết đạt.

## 1. Kiểm tra phần điện

1. Ngắt nguồn. Xử lý dứt điểm điện trở thấp giữa nguồn và GND trước khi cấp điện. Xác minh ESP32-S3-WROOM-1-N8R2, dây L298N và GPIO theo sơ đồ N8R2. Đối chiếu trực tiếp GPIO4–9 với ngõ motor vì firmware IR từng in các chân này làm cảm biến.
2. Kiểm tra nguồn logic, nguồn động cơ, GND chung và jumper trên đúng module L298N. Xác minh pull-down của ENA/ENB. Đo mức tín hiệu encoder ở phía ESP32. Nếu tín hiệu 5 V, dùng giao tiếp mức phù hợp trước GPIO.
3. Cố định khung xe, kê hai bánh rời mặt đất, giữ công tắc cắt nguồn tải trong tầm tay. Giữ tải PTZ và Z ngắt. Với nguồn tải ngắt, ghi mức ENA/ENB và log UART0 trong cả boot và reset.

## 2. Build và chọn image

```powershell
python scripts/check.py
python firmware/esp32s3/test/run_host.py
pio run -d firmware/esp32s3 -e n8r2 -e n8r2_bench
pio device list
```

Sau khi xác nhận pinout, cổng nạp và đã lưu image cũ hoặc có đường khôi phục, người vận hành mới nạp thủ công `n8r2_bench` với nguồn tải ngắt. Mở cổng USB-to-UART đúng thiết bị ở 115200. Ví dụ dùng COM9 sau khi đối chiếu lại.

```powershell
pio run -d firmware/esp32s3 -e n8r2_bench -t upload --upload-port COM9
pio device monitor -d firmware/esp32s3 -e n8r2_bench --port COM9 --baud 115200 --echo --eol LF
```

Kỳ vọng banner `4.0.4-motor-encoder-bench`, `IDLE_LOCKED`, `permit=0` và `task_watchdog=ARMED`. `CALIBRATION_STATUS` phải báo `CALIBRATION_PENDING`, `ppr=20.00,20.00`, `bench_start_pwm=120` và `bench_hold_pwm=100`. `STOP`, `DISARM` hoặc phím `!` qua UART0 dừng bằng phần mềm. Xác minh công tắc cắt nguồn tải riêng.

## 3. Encoder và motor vòng hở

1. Với tải ngắt, dùng `ENCODER_STATUS` và quay tay từng bánh đủ nhiều vòng đã đánh dấu. Ghi riêng chiều, mileage xung và kênh có thay đổi. `ENCODER_RESET STILL` đặt mốc khi bánh đứng yên.
2. Kiểm tra `MOTOR_TEST` khi chưa ARM bị từ chối. Sau khi bước phần điện đã đạt, chỉ cấp nguồn motor trên giá kê. Mỗi lần nhập `ARM LIFTED` rồi một lệnh `MOTOR_TEST LEFT|RIGHT FWD|REV DUTY MS [MV]`. Dùng mức thấp nhất phù hợp và thời gian ngắn. Mỗi lần tăng PWM là một xác nhận thủ công riêng. Cột `MV` là điện áp nguồn đo được theo mV.
3. Ghi từng bánh riêng mức bắt đầu quay, mức duy trì, chiều thật và giá trị ổn định. Log tự kết thúc từng burst và in `P4_CSV`. Khi PPR chưa đo, RPM và vận tốc để trống. Sau khi nhập PPR, RPM trong CSV là trung bình toàn burst, nên dùng xung/chu kỳ hoặc ghi chú phần ổn định để chọn điểm feedforward.

### Bài đo khởi động và duy trì PWM 120 → 100

Người vận hành báo hai bánh đã quay bằng sketch thử riêng. Firmware dự án thử PWM 60/255 ở 5 kHz chỉ thấy bánh trái rung nhẹ, 0 xung. Theo yêu cầu người vận hành, profile mới thử với **PWM 120/255 trong cửa sổ 200 ms đầu**, sau đó giữ **PWM 100/255 trong 600 ms còn lại** và tự dừng. Giữ 5 kHz để đối chiếu ảnh hưởng của duty.

Sau khi đã đạt phần kiểm tra điện, kê xe và sẵn sàng ngắt nguồn tải, thực hiện một bánh mỗi lần:

```text
ARM LIFTED
MOTOR_PROFILE LEFT FWD
```

Quan sát bánh trái có tự khởi động trong pha 120 và tiếp tục quay sau khi hạ xuống 100. Bánh phải phải đứng yên. Nếu bánh ù, nóng hoặc quay sai chiều, nhấn `!` và ngắt tải. Để bánh dừng hẳn, rồi ARM lại và thử `MOTOR_PROFILE RIGHT FWD`.

Lưu dòng `P4_PROFILE` ghi mức PWM khởi động, mức duy trì, số xung tổng, thời lượng và lý do kết thúc. Dòng này trộn hai mức PWM nên dùng để xác nhận chuyển pha, còn bảng feedforward dùng các mẫu ổn định. PWM 100 là mức duy trì thử trên giá kê. Vận tốc hành trình thực (m/s) và giới hạn thực địa cần đo sau khi xác nhận bench.

### Đối chiếu tần số 5 kHz và 20 kHz

Giữ cùng nguồn, cùng bánh, cùng chiều và cùng cách kê. Khi đã đạt bước phần điện, thử hai lượt sau, mỗi lượt ARM riêng. Giữa hai lượt, chờ `STOPPED` và đợi bánh dừng hẳn.

```text
ARM LIFTED
MOTOR_AB LEFT FWD 5000
```

```text
ARM LIFTED
MOTOR_AB LEFT FWD 20000
```

Mỗi lượt giữ PWM 120/255 ở 8 bit trong 1.000 ms. Firmware chỉ cấp PWM cho bánh được chỉ định, rồi tự dừng. `!` hoặc `STOP` kết thúc lượt thử sớm. `MOTOR_TEST` và `MOTOR_PROFILE` dùng lại tần số mặc định 5 kHz sau bài đối chiếu.

Ghi bánh có khởi động hay không và lưu `P4_AB timestamp_us,wheel,direction,hz,pwm,pulses,elapsed_us,result`. Nếu có thiết bị đo, kiểm tra dạng sóng tại ENA/ENB của L298N. Kết quả 0 xung ở cả hai tần số chưa loại trừ trường hợp PWM 120 thấp hơn ngưỡng khởi động thực tế.

### Đối chiếu PWM 120/255 và 200/255 ở 20 kHz

Với cùng nguồn, bánh và chiều, chạy lần lượt hai lượt dưới đây trên giá kê. Mỗi lượt dùng 20 kHz, 8 bit và tự dừng sau 1.000 ms. Đợi `STOPPED` và bánh đứng hẳn trước khi ARM lại. Chỉ lệnh `MOTOR_DUTY_AB` chấp nhận PWM 200.

```text
ARM LIFTED
MOTOR_DUTY_AB LEFT FWD 120
```

```text
ARM LIFTED
MOTOR_DUTY_AB LEFT FWD 200
```

Ghi hai dòng `P4_AB` cùng trạng thái bánh ở mỗi lượt. Đo ENA tại L298N nếu có oscilloscope hoặc logic analyzer. PWM 120 và 200 tương ứng khoảng 47% và 78% duty. Nếu chỉ mức 200 làm bánh quay, kết quả xác lập một khoảng chứa ngưỡng tự khởi động ở 20 kHz. Nếu cả hai đứng yên, kiểm tra dạng sóng và nguồn dưới tải trước khi thay đổi thêm firmware hoặc mức PWM.

```powershell
python scripts/export_motor_bench_csv.py phase4-uart0.log phase4-calibration.csv
```

## 4. Vòng kín và dừng

Sau khi có cấu hình đo được và nạp bản bench đã build lại, thử một bánh trước. `SET_WHEEL_SPEED SEQ LEFT_MMPS RIGHT_MMPS MS` và `SET_BODY_SPEED SEQ MMPS MRADPS MS` dùng số nguyên tại console. Seq bắt đầu từ 1 và tăng trong cùng lần boot. ARM có hiệu lực 5 giây, mỗi lệnh kín có lease tối đa 3 giây. `CLEAR_FAULT` đưa hệ thống về khóa, cần ARM lại.

| Bài thử trên giá kê | Quan sát để xác nhận |
| --- | --- |
| Hai bánh độc lập và một bánh đích 0 | Đúng dấu/kênh, bánh đích 0 không gây báo lỗi giả. |
| STOP trong khi chạy | Hai enable về vô hiệu. Lệnh cũ hoặc lệnh sau STOP khi chưa ARM bị từ chối. |
| Mất lệnh và lệnh trùng | Lệnh trùng không gia hạn. Hết lease báo `LEASE_EXPIRED`, hai enable thấp và cần ARM lại. |
| Xung encoder mất trên một kênh | Tạo điều kiện mất xung bằng bố trí thử đã chuẩn bị khi nguồn ngắt. Khi có đủ điều kiện, thấy `LEFT_STALL` hoặc `RIGHT_STALL` và cả hai enable thấp. |
| Reset / lỗi vòng điều khiển | Enable giữ vô hiệu khi reset. Quan sát trạng thái khóa trước lần ARM tiếp theo. |

Lưu log và thời điểm đo ENA/ENB. Chỉ sau khi có bằng chứng thực tế cho các bài trên mới xem xét thử trên mặt đất với tuyến trống ở tốc độ thấp.
